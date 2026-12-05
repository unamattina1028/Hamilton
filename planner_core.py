"""Plan generation and time compilation.

The module is deliberately Streamlit-free: it consumes request/data and returns
structured plans or typed errors. UI state stays in app.py.
"""

from __future__ import annotations

import math
import uuid
from copy import deepcopy
from datetime import date, datetime, time, timedelta
from typing import Any

from AI import DeepSeekError, propose_itinerary
from validator import (
    RequestValidationError,
    TravelData,
    estimate_minimum_budget,
    estimate_transit,
    evaluate_plan,
    find_unmet_conditions,
    opening_for,
    prepare_request,
)


class PlanCompileError(RuntimeError):
    def __init__(self, message: str, day_index: int = 1,
                 stop_index: int | None = None, issues: list[str] | None = None):
        self.day_index = day_index
        self.stop_index = stop_index
        self.issues = issues or [message]
        super().__init__(message)


class PlanQualityError(RuntimeError):
    def __init__(self, message: str, issues: list[dict] | None = None):
        self.issues = issues or []
        super().__init__(message)


def candidates_for(request: dict, data: TravelData) -> list[dict]:
    ctx = prepare_request(request, data)
    avoided = set(ctx.avoid) | set(ctx.closed_poi_ids)
    result = []
    for poi in data.attractions.values():
        if poi["id"] in avoided:
            continue
        if not any(opening_for(poi, d)["is_open"] for d in ctx.dates):
            continue
        result.append(poi)
    return result


def _selection_from_ai(payload: dict) -> dict:
    days = []
    for day in payload.get("days") or []:
        days.append({
            "date": day.get("date"),
            "theme": str(day.get("theme") or "当日安排")[:60],
            "reason": str(day.get("reason") or "")[:300],
            "stops": [
                {"poi_id": stop.get("poi_id"), "duration_min": stop.get("duration_min")}
                for stop in (day.get("stops") or [])
            ],
        })
    return {"days": days}


def _distance(data: TravelData, a: str, b: str) -> float:
    na, nb = data.nodes.get(a), data.nodes.get(b)
    if not na or not nb:
        return 0.0
    from validator import _haversine_km  # 复用同一套距离公式

    return _haversine_km(float(na["lat"]), float(na["lon"]),
                         float(nb["lat"]), float(nb["lon"])) * 1.3


def _local_selection(request: dict, data: TravelData,
                     candidates: list[dict]) -> dict:
    ctx = prepare_request(request, data)
    by_id = {p["id"]: p for p in candidates}
    must = [p for p in ctx.must_visit if p in by_id]
    pref = set(request.get("preferences") or [])
    max_stops = int(ctx.pace.get("max_attractions_per_day", 3))
    days = []
    for idx, d in enumerate(ctx.dates, start=1):
        target = max_stops
        if idx == 1 and ctx.arrival >= 13 * 60:
            target = max(1, target - 1)
        if idx == len(ctx.dates) and ctx.departure <= 15 * 60 + 30:
            target = max(1, target - 1)
        days.append({
            "date": d.isoformat(),
            "theme": "",
            "reason": "",
            "stops": [],
            "target": target,
        })

    # 先分配必去：优先安排到“可安排且目前景点最少”的一天。
    for poi_id in must:
        available = [i for i, day in enumerate(days)
                     if opening_for(by_id[poi_id], ctx.dates[i])["is_open"]]
        if not available:
            continue
        day_index = min(available, key=lambda i: (len(days[i]["stops"]), i))
        days[day_index]["stops"].append({"poi_id": poi_id, "duration_min": None})

    used = {s["poi_id"] for day in days for s in day["stops"]}
    for idx, day in enumerate(days):
        while len(day["stops"]) < day["target"]:
            current = (day["stops"][-1]["poi_id"] if day["stops"]
                       else (ctx.origin.get("gateway_node") if idx == 0
                             and not ctx.origin.get("is_local") else ctx.hotel.get("node_id")))
            options = []
            for poi in candidates:
                if poi["id"] in used:
                    continue
                if not opening_for(poi, ctx.dates[idx])["is_open"]:
                    continue
                score = 10 * len(pref & set(poi.get("tags") or []))
                score -= 0.8 * _distance(data, str(current), poi["id"])
                options.append((score, poi))
            if not options:
                break
            options.sort(key=lambda item: item[0], reverse=True)
            best = options[0][1]
            day["stops"].append({"poi_id": best["id"], "duration_min": None})
            used.add(best["id"])

    # 候选景点少于“天数 × 每日目标”时，优先保证每天至少有一个安排，
    # 从景点较多的日期移一个仍开放的景点到空白天，而不是让最后一天空白。
    must_ids = set(must)
    for empty_index, empty_day in enumerate(days):
        if empty_day["stops"]:
            continue
        moved = False
        for donor in days:
            if len(donor["stops"]) <= 1:
                continue
            order = sorted(
                range(len(donor["stops"])),
                key=lambda i: donor["stops"][i]["poi_id"] in must_ids,
            )
            for stop_index in order:
                stop = donor["stops"][stop_index]
                poi = by_id.get(stop["poi_id"])
                if poi and opening_for(poi, ctx.dates[empty_index])["is_open"]:
                    empty_day["stops"].append(donor["stops"].pop(stop_index))
                    moved = True
                    break
            if moved:
                break

    for idx, day in enumerate(days, start=1):
        labels = []
        for stop in day["stops"]:
            poi = by_id.get(stop["poi_id"])
            if poi:
                labels.extend(t for t in poi.get("tags") or [] if t in pref)
        if "sea" in labels:
            day["theme"] = "看海与城市漫步"
        elif "nature" in labels:
            day["theme"] = "自然与亲子时光"
        elif "culture" in labels:
            day["theme"] = "城市人文半日"
        else:
            day["theme"] = "轻松城市漫游"
        day["reason"] = "按偏好、开放日期和景点间距离排序；具体时刻与预算由 Python 再核对。"
        day.pop("target", None)
    return {"days": days}


def compile_days(request: dict, data: TravelData, selection: dict) -> list[dict]:
    """把 AI/本地选择的景点顺序编译成带具体时刻的行程。"""
    ctx = prepare_request(request, data)
    buffer = int(data.transport.get("planning", {}).get("arrival_luggage_buffer_minutes", 20))
    departure_buffer = int(
        data.transport.get("planning", {}).get("departure_station_buffer_minutes", 90)
    )
    max_wait = int(data.catalog.get("planning", {}).get("max_wait_for_opening_minutes", 60))

    compiled: list[dict] = []
    selection_days = selection.get("days") or []
    if len(selection_days) != len(ctx.dates):
        raise PlanCompileError("选择结果的天数与请求日期不一致。", issues=["天数不一致"])

    for day_index, (d, selected_day) in enumerate(zip(ctx.dates, selection_days), start=1):
        stops = selected_day.get("stops") or []
        if not stops:
            raise PlanCompileError(f"第 {day_index} 天没有安排景点。",
                                   day_index=day_index, issues=["当天为空"])

        items: list[dict] = []
        cursor = ctx.hotel.get("node_id") if ctx.hotel else "hotel_comfort"
        if day_index == 1:
            cursor = ctx.origin.get("gateway_node") or ctx.hotel.get("node_id")
            t = ctx.arrival
            day_start = t
            if not ctx.origin.get("is_local"):
                opt = estimate_transit(str(cursor), str(ctx.hotel.get("node_id")),
                                       ctx.travelers, str(request.get("transport_mode") or "mixed"), data)
                items.append(_transit_item(opt, t, "arrival"))
                t += int(opt["minutes"])
                t += buffer
                cursor = ctx.hotel.get("node_id")
            if ctx.day_start_times.get(1):
                t = max(t, ctx.day_start_times[1])
        else:
            t = ctx.start_for_day(day_index)
            day_start = t
            cursor = ctx.hotel.get("node_id")

        for stop_index, stop in enumerate(stops):
            poi_id = stop.get("poi_id")
            poi = data.attraction(str(poi_id))
            if poi is None:
                raise PlanCompileError(
                    f"第 {day_index} 天包含未知景点：{poi_id}。",
                    day_index=day_index, stop_index=stop_index,
                    issues=[f"未知景点 {poi_id}"],
                )
            try:
                opt = estimate_transit(str(cursor), str(poi_id), ctx.travelers,
                                       str(request.get("transport_mode") or "mixed"), data)
            except ValueError as exc:
                raise PlanCompileError(str(exc), day_index=day_index,
                                       stop_index=stop_index, issues=[str(exc)]) from exc
            if int(opt["minutes"]) > 0:
                items.append(_transit_item(opt, t, "between"))
                t += int(opt["minutes"])
            cursor = poi_id

            opening = opening_for(poi, d)
            if not opening.get("is_open"):
                raise PlanCompileError(
                    f"第 {day_index} 天「{poi['name']}」不可安排：{opening.get('reason')}。",
                    day_index=day_index, stop_index=stop_index,
                    issues=[f"{poi['name']}闭馆/不可用"],
                )
            open_minutes = int(opening["open_minutes"])
            close_minutes = int(opening["close_minutes"])
            last_entry = opening.get("last_entry_minutes")
            wait = max(0, open_minutes - t)
            if wait > max_wait:
                raise PlanCompileError(
                    f"「{poi['name']}」需要等待 {wait} 分钟才开门，超过可接受等待 "
                    f"{max_wait} 分钟。",
                    day_index=day_index, stop_index=stop_index,
                    issues=[f"{poi['name']}等待过久"],
                )
            visit_start = max(t, open_minutes)
            if last_entry is not None and visit_start > int(last_entry):
                raise PlanCompileError(
                    f"「{poi['name']}」预计 {_hhmm(visit_start)} 到达，晚于最后入场时间 "
                    f"{opening.get('last_entry')}。",
                    day_index=day_index, stop_index=stop_index,
                    issues=[f"{poi['name']}超过最后入场"],
                )
            visit = poi.get("visit") or {}
            duration = _to_int_safe(stop.get("duration_min"), None) or int(
                visit.get("recommended_minutes", 60)
            )
            duration = max(int(visit.get("min_minutes", 30)),
                           min(int(visit.get("max_minutes", 240)), duration))
            if visit_start + duration > close_minutes:
                available = close_minutes - visit_start
                if available >= int(visit.get("min_minutes", 30)):
                    duration = available
                else:
                    raise PlanCompileError(
                        f"「{poi['name']}」剩余开放时间不足，无法完成最短 "
                        f"{visit.get('min_minutes', 30)} 分钟游览。",
                        day_index=day_index, stop_index=stop_index,
                        issues=[f"{poi['name']}开放时间不足"],
                    )
            visit_end = visit_start + duration
            item = {
                "type": "attraction",
                "poi_id": poi_id,
                "name": poi["name"],
                "start": _hhmm(visit_start),
                "end": _hhmm(visit_end),
                "minutes": duration,
                "status": poi.get("verification", "estimated"),
                "source_id": poi.get("source_id"),
                "ticket": poi.get("ticket"),
                "opening": {
                    "open": opening.get("open"),
                    "close": opening.get("close"),
                    "last_entry": opening.get("last_entry"),
                },
            }
            if wait:
                item["note"] = f"开门前等待约 {wait} 分钟"
            items.append(item)
            t = visit_end

        # 结束：最后一天去车站/机场，其余天回酒店
        if day_index == len(ctx.dates):
            if not ctx.origin.get("is_local"):
                gateway = ctx.origin.get("gateway_node")
                opt = estimate_transit(str(cursor), str(gateway), ctx.travelers,
                                       str(request.get("transport_mode") or "mixed"), data)
                items.append(_transit_item(opt, t, "departure"))
                t += int(opt["minutes"])
                available_until = ctx.departure - departure_buffer
                if t > available_until:
                    raise PlanCompileError(
                        f"最后一天 {_hhmm(t)} 才到{ctx.origin.get('gateway_name')}，"
                        f"距离 {_hhmm(ctx.departure)} 离开不足 {departure_buffer} 分钟进站缓冲。",
                        day_index=day_index, stop_index=len(stops) - 1,
                        issues=["最后一天返程时间不足"],
                    )
        else:
            if cursor != ctx.hotel.get("node_id"):
                opt = estimate_transit(str(cursor), str(ctx.hotel.get("node_id")),
                                       ctx.travelers, str(request.get("transport_mode") or "mixed"), data)
                items.append(_transit_item(opt, t, "return"))
                t += int(opt["minutes"])

        compiled.append({
            "date": d.isoformat(),
            "day_index": day_index,
            "theme": selected_day.get("theme") or "当日安排",
            "reason": selected_day.get("reason") or "",
            "start": _hhmm(day_start),
            "end": _hhmm(t),
            "items": items,
            "hotel_id": ctx.hotel.get("id"),
        })
    return compiled


def _transit_item(opt: dict, start: int, purpose: str) -> dict:
    return {
        "type": "transit",
        "from": opt["from"],
        "to": opt["to"],
        "from_name": opt.get("from_name"),
        "to_name": opt.get("to_name"),
        "mode": opt["mode"],
        "start": _hhmm(start),
        "end": _hhmm(start + int(opt["minutes"])),
        "minutes": int(opt["minutes"]),
        "distance_km": opt.get("distance_km"),
        "fare": opt.get("fare"),
        "purpose": purpose,
        "status": "estimated",
    }


def compile_with_repair(request: dict, data: TravelData, selection: dict
                        ) -> tuple[list[dict], dict, list[str]]:
    """时间放不下时，优先删可选景点；必去景点不静默删除。"""
    working = deepcopy(selection)
    notes: list[str] = []
    must = set(request.get("must_visit") or [])
    for _ in range(12):
        try:
            days = compile_days(request, data, working)
            return days, working, notes
        except PlanCompileError as exc:
            day = working["days"][exc.day_index - 1] if 0 <= exc.day_index - 1 < len(working["days"]) else None
            if day is None:
                raise
            stops = day.get("stops") or []
            index = exc.stop_index
            candidates_idx = []
            if index is not None and 0 <= index < len(stops) and stops[index].get("poi_id") not in must:
                candidates_idx = [index]
            candidates_idx += [i for i in range(len(stops) - 1, -1, -1)
                               if stops[i].get("poi_id") not in must and i not in candidates_idx]
            if not candidates_idx:
                raise
            drop_index = candidates_idx[0]
            dropped = stops.pop(drop_index)
            name = data.attractions.get(dropped.get("poi_id"), {}).get("name", dropped.get("poi_id"))
            notes.append(f"为保证时间可行，Python 移除了可选景点「{name}」。")
            if not stops:
                raise
    raise PlanCompileError("多次重排后仍无法满足时间与交通约束。",
                           issues=["时间/交通约束无法满足"])


def _to_int_safe(value: Any, default: int | None) -> int | None:
    try:
        return int(value)
    except (TypeError, ValueError):
        return default


def _hhmm(minutes: int | float) -> str:
    total = int(round(float(minutes)))
    if total >= 1440:
        return "24:00"
    return f"{total // 60:02d}:{total % 60:02d}"


def _finalise_plan(request: dict, data: TravelData, days: list[dict],
                   meta: dict, evaluation: dict, repair_notes: list[str],
                   adjustment: dict | None = None) -> dict:
    costs = evaluation.get("costs") or {}
    validation = evaluation.get("report") or {}
    visited = [item.get("poi_id") for day in days for item in day.get("items", [])
               if item.get("type") == "attraction"]
    pending = list(dict.fromkeys([str(x) for x in (meta.get("pending") or [])]))
    for poi_id in dict.fromkeys(visited):
        poi = data.attraction(str(poi_id))
        if poi:
            for msg in poi.get("pending") or []:
                pending.append(f"{poi['name']}：{msg}")
    ctx = prepare_request(request, data)
    for msg in ctx.hotel.get("pending") or []:
        pending.append(f"{ctx.hotel['name']}：{msg}")
    if ctx.origin.get("pending"):
        for msg in ctx.origin["pending"]:
            pending.append(f"{ctx.origin['name']}：{msg}")
    pending.append("所有价格、开放时间、交通耗时与房态均为教学样例，不是实时数据。")
    assumptions = list(dict.fromkeys(
        [str(x) for x in (meta.get("assumptions") or [])]
        + ["AI 只提议景点顺序；门票、住宿、餐饮、交通费用和具体时刻由 Python 根据本地数据计算。",
           "餐饮按每日午餐/晚餐估算，不锁定具体餐厅；早餐默认由酒店包含。"]
    ))
    plan = {
        "plan_id": uuid.uuid4().hex[:12],
        "title": meta.get("title") or "大连出行方案",
        "summary": meta.get("summary") or "",
        "source": meta.get("source") or "local",
        "source_label": (
            "DeepSeek AI 提议 + Python 编译校验"
            if meta.get("source") == "ai"
            else "本地示例规划（未调用 AI）+ Python 校验"
        ),
        "model": meta.get("model"),
        "request": deepcopy(request),
        "days": days,
        "costs": costs,
        "validation": validation,
        "ok": bool(validation.get("ok")),
        "status": "draft" if validation.get("ok") else "infeasible",
        "assumptions": assumptions,
        "pending": list(dict.fromkeys(pending)),
        "change_summary": meta.get("change_summary") or "",
        "adjustment_notice": meta.get("adjustment_notice") or "",
        "change_log": (adjustment or {}).get("change_log") or [],
        "repair_notes": repair_notes,
        "created_at": datetime.now().astimezone().isoformat(timespec="seconds"),
        "data_as_of": data.catalog.get("as_of"),
    }
    if adjustment:
        plan["adjustment"] = {
            "summary": adjustment.get("summary", ""),
            "changes": adjustment.get("changes", {}),
            "source": adjustment.get("source", ""),
        }
    return plan


def _ai_try_plan(request: dict, data: TravelData, candidates: list[dict],
                 api_key: str, base_url: str, model: str,
                 previous_plan: dict | None, change_summary: str) -> tuple[str, Any]:
    feedback: list[str] = []
    last_error = "AI 方案未通过校验。"
    for attempt in range(2):
        payload = propose_itinerary(
            request, candidates, data, api_key, base_url=base_url, model=model,
            previous_plan=previous_plan, change_summary=change_summary,
            feedback=feedback,
        )
        if payload.get("feasible") is False:
            return "infeasible", {
                "reason": str(payload.get("reason") or "依据当前条件无法组织可行行程。"),
                "unmet": [str(x) for x in (payload.get("unmet") or [])],
                "suggestions": [str(x) for x in (payload.get("suggestions") or [])],
            }
        selection = _selection_from_ai(payload)
        selected_ids = {s["poi_id"] for day in selection["days"] for s in day["stops"]}
        missing = set(request.get("must_visit") or []) - selected_ids
        if missing:
            names = "、".join(data.attractions[p]["name"] for p in missing if p in data.attractions)
            feedback = [f"上一版遗漏必去景点：{names}。请重新安排并保留所有必去景点。"]
            last_error = f"AI 方案遗漏必去景点：{names}。"
            continue
        try:
            days, _working, repair_notes = compile_with_repair(request, data, selection)
        except PlanCompileError as exc:
            feedback = exc.issues[:8]
            last_error = str(exc)
            continue
        evaluation = evaluate_plan(
            _draft_plan(request, data, days, payload, "ai", model), data
        )
        blocking = [i for i in evaluation["report"].get("issues", [])
                    if i.get("level") == "error" and i.get("code") != "budget_over"]
        if blocking:
            feedback = [i["message"] for i in blocking[:8]]
            last_error = blocking[0]["message"]
            continue
        meta = {
            "title": payload.get("title") or "大连出行方案",
            "summary": payload.get("summary") or "",
            "source": "ai",
            "model": model,
            "assumptions": payload.get("assumptions") or [],
            "pending": payload.get("pending") or [],
            "change_summary": change_summary,
        }
        plan = _finalise_plan(request, data, days, meta, evaluation, repair_notes)
        return "plan", plan
    raise PlanQualityError(last_error, [])


def _draft_plan(request: dict, data: TravelData, days: list[dict],
                payload: dict | None, source: str, model: str | None) -> dict:
    """用于校验前的临时 plan（evaluate_plan 需要 request/days）。"""
    return {
        "request": deepcopy(request),
        "days": days,
        "source": source,
        "model": model,
        "title": (payload or {}).get("title", ""),
        "summary": (payload or {}).get("summary", ""),
        "pending": (payload or {}).get("pending", []),
    }


def generate_plan(request: dict, data: TravelData, api_key: str,
                  base_url: str, model: str, force_local: bool = False,
                  previous_plan: dict | None = None,
                  change_summary: str = "",
                  adjustment: dict | None = None) -> dict:
    try:
        unmet = find_unmet_conditions(request, data)
    except RequestValidationError as exc:
        return {"ok": False, "kind": "invalid", "reason": "出行需求未通过校验。",
                "unmet": [i.to_dict() for i in exc.report.errors], "suggestions": []}
    if unmet:
        minimum = estimate_minimum_budget(request, data)
        return {
            "ok": False,
            "kind": "infeasible",
            "reason": "依据当前数据与条件，未找到满足全部要求的方案。",
            "unmet": unmet,
            "minimum": minimum,
            "suggestions": [u.get("suggestion") for u in unmet if u.get("suggestion")],
            "source": "local" if force_local or not api_key else "ai",
        }

    try:
        candidates = candidates_for(request, data)
    except RequestValidationError as exc:
        return {"ok": False, "kind": "invalid", "reason": "出行需求未通过校验。",
                "unmet": [i.to_dict() for i in exc.report.errors], "suggestions": []}
    if not candidates:
        return {
            "ok": False, "kind": "infeasible",
            "reason": "没有在所选日期内可安排的候选景点。",
            "unmet": [{"code": "no_candidates", "message": "候选景点为空。",
                       "suggestion": "请更换日期或减少避开的景点。"}],
            "suggestions": ["更换日期或减少避开的景点。"],
        }

    use_ai = bool(api_key) and not force_local
    if use_ai:
        try:
            status, payload = _ai_try_plan(
                request, data, candidates, api_key, base_url, model,
                previous_plan, change_summary,
            )
        except DeepSeekError:
            raise
        if status == "infeasible":
            return {
                "ok": False,
                "kind": "infeasible",
                "reason": payload.get("reason", "AI 判断当前条件无法满足。"),
                "unmet": [{"code": "ai_infeasible", "message": m}
                          for m in payload.get("unmet", [])],
                "suggestions": payload.get("suggestions", []),
                "minimum": estimate_minimum_budget(request, data),
                "source": "ai",
            }
        plan = payload
        if adjustment:
            plan["change_log"] = adjustment.get("change_log") or []
            plan["adjustment_notice"] = adjustment.get("summary", "")
        return {"ok": bool(plan.get("ok")), "kind": "plan", "plan": plan, "source": "ai"}

    # 本地示例模式：不冒充 AI
    selection = _local_selection(request, data, candidates)
    try:
        days, working, notes = compile_with_repair(request, data, selection)
    except PlanCompileError as exc:
        return {
            "ok": False,
            "kind": "infeasible",
            "reason": "本地示例规划无法在时间与交通约束内安排这些景点。",
            "unmet": [{"code": "compile", "message": m, "suggestion": "减少景点或提前出发。"}
                      for m in exc.issues],
            "suggestions": ["减少景点、提前出发或选择更近的住宿。"],
            "source": "local",
        }
    day_count = len(prepare_request(request, data).dates)
    payload = {
        "title": f"大连慢行 · 看海与城市{day_count}日",
        "summary": "本地规则从教学数据中挑选顺路景点，交给 Python 编译时刻并复算费用。",
        "assumptions": ["当前未调用 AI；这是本地示例规划，仅用于演示完整流程。"],
        "pending": ["本地示例不等于 AI 实时规划；可在配置 Key 后重新生成。"],
    }
    evaluation = evaluate_plan(_draft_plan(request, data, days, payload, "local", None), data)
    meta = {
        "title": payload["title"],
        "summary": payload["summary"],
        "source": "local",
        "model": None,
        "assumptions": payload["assumptions"],
        "pending": payload["pending"],
        "change_summary": change_summary,
    }
    plan = _finalise_plan(request, data, days, meta, evaluation, notes)
    if adjustment:
        plan["change_log"] = adjustment.get("change_log") or []
        plan["adjustment_notice"] = adjustment.get("summary", "")
    return {"ok": bool(plan.get("ok")), "kind": "plan", "plan": plan, "source": "local"}


# ---------------------------------------------------------------------------
# 调整差异与取舍
# ---------------------------------------------------------------------------
