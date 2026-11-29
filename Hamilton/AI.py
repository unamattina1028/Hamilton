"""DeepSeek 调用与自然语言调整解析。

职责边界：
- AI 只负责“选哪些景点、怎么分天、每天主题与理由”；
- AI 不计算价格，不决定最终时间表，也不宣布预算是否通过；
- 具体时刻、费用、开放时间与交通衔接全部交给 Python（validator.py / app.py）。

设计目标：
- 不在代码中保存 API Key；
- 对超时、网络错误、鉴权失败、限流、返回非 JSON、字段不合法分别给出可读错误；
- 任何失败都不修改已有方案，由界面提供重试或改用本地规划。
"""

from __future__ import annotations

import json
import os
import re
from copy import deepcopy
from typing import Any

import requests

DEFAULT_BASE_URL = "https://api.deepseek.com"
DEFAULT_MODEL = "deepseek-chat"
DEFAULT_TIMEOUT = 60


class DeepSeekError(RuntimeError):
    """可直接展示给用户的 AI 调用错误。"""

    def __init__(self, kind: str, message: str, detail: str = "",
                 retryable: bool = True):
        self.kind = kind
        self.message = message
        self.detail = detail
        self.retryable = retryable
        super().__init__(message)

    def to_dict(self) -> dict[str, Any]:
        return {
            "kind": self.kind,
            "message": self.message,
            "detail": self.detail,
            "retryable": self.retryable,
        }


def resolve_api_key(explicit: str | None = None) -> str:
    """显式传入优先；否则读取环境变量。Streamlit secrets 由 app.py 负责读取。"""
    key = (explicit or "").strip()
    if key:
        return key
    return (os.getenv("DEEPSEEK_API_KEY") or "").strip()


def _normalise_content(content: Any) -> str:
    if isinstance(content, str):
        return content.strip()
    if isinstance(content, list):
        parts = []
        for item in content:
            if isinstance(item, dict) and isinstance(item.get("text"), str):
                parts.append(item["text"])
        return "\n".join(parts).strip()
    return ""


def _extract_json(content: str) -> dict[str, Any]:
    """从可能包含 ```json 围栏或前后说明的文本中提取第一个 JSON 对象。"""
    text = (content or "").strip()
    if not text:
        raise DeepSeekError("empty", "AI 返回了空内容，请稍后重试。", retryable=True)
    text = re.sub(r"^```(?:json)?\s*", "", text, flags=re.IGNORECASE)
    text = re.sub(r"\s*```$", "", text).strip()
    start = text.find("{")
    if start < 0:
        raise DeepSeekError("not_json", "AI 没有返回可解析的 JSON。", text[:500])
    try:
        obj, _ = json.JSONDecoder().raw_decode(text[start:])
    except json.JSONDecodeError as exc:
        raise DeepSeekError("bad_json", "AI 返回的 JSON 格式不完整。",
                            f"{exc.msg}（位置 {exc.pos}）") from exc
    if not isinstance(obj, dict):
        raise DeepSeekError("bad_json", "AI 返回的 JSON 顶层不是对象。", text[:500])
    return obj


class DeepSeekClient:
    """最小的 OpenAI-compatible DeepSeek 客户端。"""

    def __init__(self, api_key: str, base_url: str = DEFAULT_BASE_URL,
                 model: str = DEFAULT_MODEL, timeout: int = DEFAULT_TIMEOUT):
        self.api_key = (api_key or "").strip()
        self.base_url = (base_url or DEFAULT_BASE_URL).rstrip("/")
        self.model = model or DEFAULT_MODEL
        self.timeout = timeout
        self.session = requests.Session()

    @property
    def configured(self) -> bool:
        return bool(self.api_key)

    def chat(self, messages: list[dict[str, str]], temperature: float = 0.3,
             max_tokens: int = 2500, json_mode: bool = True) -> str:
        if not self.api_key:
            raise DeepSeekError(
                "missing_key",
                "尚未配置 DeepSeek API Key，无法调用 AI。",
                "可在侧边栏临时输入，或设置 DEEPSEEK_API_KEY / Streamlit secrets。",
                retryable=False,
            )
        payload: dict[str, Any] = {
            "model": self.model,
            "messages": messages,
            "temperature": temperature,
            "max_tokens": max_tokens,
            "stream": False,
        }
        if json_mode:
            payload["response_format"] = {"type": "json_object"}
        try:
            response = self.session.post(
                f"{self.base_url}/chat/completions",
                headers={
                    "Authorization": f"Bearer {self.api_key}",
                    "Content-Type": "application/json",
                    "Accept": "application/json",
                },
                json=payload,
                timeout=self.timeout,
            )
        except requests.exceptions.Timeout as exc:
            raise DeepSeekError(
                "timeout",
                "DeepSeek 调用超时，已保留当前输入和方案。",
                "可以稍后重试；若网络较慢，可在侧边栏检查连接。",
            ) from exc
        except requests.exceptions.ConnectionError as exc:
            raise DeepSeekError(
                "connection",
                "无法连接 DeepSeek 服务，已保留当前输入和方案。",
                "请检查网络、代理或 API 地址后重试。",
            ) from exc
        except requests.exceptions.RequestException as exc:
            raise DeepSeekError("request", "调用 DeepSeek 时发生网络错误。", str(exc)) from exc

        if response.status_code in (401, 403):
            raise DeepSeekError(
                "auth",
                "DeepSeek API Key 无效或没有权限。",
                f"HTTP {response.status_code}；请检查密钥是否填写正确、是否已过期。",
                retryable=False,
            )
        if response.status_code == 429:
            raise DeepSeekError(
                "rate_limit",
                "DeepSeek 请求过于频繁或额度不足，请稍后重试。",
                f"HTTP 429；{response.text[:300]}",
            )
        if response.status_code >= 500:
            raise DeepSeekError(
                "server",
                "DeepSeek 服务暂时不可用，请稍后重试。",
                f"HTTP {response.status_code}；{response.text[:300]}",
            )
        if response.status_code >= 400:
            raise DeepSeekError(
                "bad_request",
                "DeepSeek 拒绝了本次请求。",
                f"HTTP {response.status_code}；{response.text[:500]}",
                retryable=False,
            )

        try:
            body = response.json()
        except ValueError as exc:
            raise DeepSeekError("bad_response", "DeepSeek 返回的内容不是 JSON。",
                                response.text[:500]) from exc
        if isinstance(body, dict) and body.get("error"):
            error = body["error"]
            detail = error.get("message") if isinstance(error, dict) else str(error)
            raise DeepSeekError("api_error", "DeepSeek 返回了错误。", str(detail)[:500])
        try:
            content = _normalise_content(body["choices"][0]["message"]["content"])
        except (KeyError, IndexError, TypeError) as exc:
            raise DeepSeekError("bad_response", "DeepSeek 返回内容缺少 choices/message。",
                                json.dumps(body, ensure_ascii=False)[:500]) from exc
        if not content:
            raise DeepSeekError("empty", "DeepSeek 返回了空内容，请重试。")
        return content


def test_connection(api_key: str, base_url: str = DEFAULT_BASE_URL,
                    model: str = DEFAULT_MODEL) -> tuple[bool, str]:
    client = DeepSeekClient(api_key, base_url=base_url, model=model, timeout=30)
    try:
        content = client.chat(
            [{"role": "user", "content": "只回复两个字：成功"}],
            temperature=0,
            max_tokens=10,
            json_mode=False,
        )
        return True, content[:100]
    except DeepSeekError as exc:
        return False, exc.message


# ---------------------------------------------------------------------------
# Prompt 组装
# ---------------------------------------------------------------------------


def _tag_names(data: Any, tags: list[str]) -> list[str]:
    mapping = {t["id"]: t["label"] for t in data.catalog.get("preference_tags", [])}
    return [mapping.get(t, t) for t in tags]


def _attraction_brief(poi: dict, data: Any) -> dict[str, Any]:
    ticket = poi.get("ticket") or {}
    return {
        "id": poi["id"],
        "name": poi["name"],
        "area": poi.get("district", ""),
        "tags": _tag_names(data, list(poi.get("tags") or [])),
        "ticket": f"¥{ticket.get('amount', 0)}/{'人' if ticket.get('unit') == 'per_person' else '团'}",
        "stay_minutes": poi.get("visit", {}).get("recommended_minutes"),
        "best_time": poi.get("visit", {}).get("best_time"),
        "summary": poi.get("summary", ""),
    }


def _request_brief(request: dict, data: Any) -> dict[str, Any]:
    return {
        "destination": data.catalog["destination"]["name"],
        "start_date": request.get("start_date"),
        "end_date": request.get("end_date"),
        "travelers": request.get("travelers"),
        "origin": data.origins.get(request.get("origin_id"), {}).get("name", ""),
        "budget": request.get("budget"),
        "included_categories": [
            CATEGORY_LABELS.get(c, c) for c in request.get("included_categories", [])
        ],
        "preferences": _tag_names(data, list(request.get("preferences") or [])),
        "pace": data.catalog["pace_profiles"].get(request.get("pace"), {}).get("label", ""),
        "pace_max_attractions_per_day": data.catalog["pace_profiles"].get(
            request.get("pace"), {}
        ).get("max_attractions_per_day"),
        "hotel": data.hotels.get(request.get("hotel_id"), {}).get("name", ""),
        "dining": data.dining.get(request.get("dining_tier"), {}).get("label", ""),
        "transport_mode": data.transport.get("modes", {}).get(
            request.get("transport_mode"), {}
        ).get("label", ""),
        "must_visit": [data.attractions.get(p, {}).get("name", p)
                       for p in request.get("must_visit", [])],
        "avoid": [data.attractions.get(p, {}).get("name", p)
                  for p in request.get("avoid", [])],
        "closed_poi_ids": request.get("closed_poi_ids", []),
        "arrival_time": request.get("arrival_time"),
        "departure_time": request.get("departure_time"),
        "day_start_times": request.get("day_start_times", {}),
        "notes": request.get("notes", ""),
    }


CATEGORY_LABELS = {
    "tickets": "门票",
    "lodging": "住宿",
    "meals": "餐饮",
    "local_transport": "市内交通",
    "intercity": "城际交通",
}


def _availability(data: Any, candidates: list[dict]) -> list[dict[str, Any]]:
    """压缩候选景点的可用日期信息，避免把整份 data 塞进 Prompt。"""
    result = []
    for poi in candidates:
        result.append(_attraction_brief(poi, data))
    return result


def _date_availability(data: Any, candidates: list[dict], dates: list[str]) -> dict[str, Any]:
    from datetime import date as _date

    from validator import opening_for

    table: dict[str, Any] = {}
    for date_text in dates:
        try:
            d = _date.fromisoformat(date_text)
        except ValueError:
            continue
        table[date_text] = {}
        for poi in candidates:
            state = opening_for(poi, d)
            table[date_text][poi["id"]] = (
                "closed" if not state["is_open"]
                else f"{state.get('open')}-{state.get('close')}"
            )
    return table


def _plan_digest(plan: dict | None) -> dict[str, Any] | None:
    if not plan:
        return None
    days = []
    for day in plan.get("days") or []:
        stops = [
            item.get("poi_id") or item.get("name")
            for item in day.get("items") or []
            if item.get("type") == "attraction"
        ]
        days.append({
            "date": day.get("date"),
            "theme": day.get("theme", ""),
            "stops": stops,
            "end": day.get("end"),
        })
    costs = plan.get("costs") or {}
    return {
        "title": plan.get("title", ""),
        "days": days,
        "included_total": costs.get("included_total"),
        "budget_total": costs.get("budget_total"),
    }


def _system_itinerary_prompt() -> str:
    return (
        "你是「行迹」旅行规划应用中的行程提议模块。你只负责从候选景点中选择景点、"
        "按天组织顺序、给出每天主题和理由。\n"
        "硬性规则：\n"
        "1. 只能使用候选列表中出现的景点 id，绝不能编造景点、价格、开放时间或交通时间。\n"
        "2. 必去景点必须出现；避开、闭馆或当日不可用的景点绝不能出现。\n"
        "3. 每天景点数不能超过给定的 pace_max_attractions_per_day；宁可少排，不要赶路。\n"
        "4. 第一天要考虑到达时间，最后一天要考虑离开时间和返程缓冲，不要把重景点放在最后半天。\n"
        "5. 同一天尽量选择同一区域/顺路的景点；不要把相距很远的景点硬塞在一天。\n"
        "6. 不要输出门票金额、酒店金额、交通金额、总预算结论或精确交通耗时；"
        "这些由 Python 根据本地数据计算。\n"
        "7. 日期必须与请求中的日期逐日一致，每天至少 1 个景点。\n"
        "8. 如果依据给定条件无法组织出合理行程，返回 feasible=false，并说明未满足条件和可选取舍；"
        "不要假装成功。\n"
        "9. 只输出一个 JSON 对象，不要 Markdown 围栏，不要额外解释。\n"
        "10. 这是教学样例，pending 中要如实提示需要出行前确认的事项，不能声称实时。"
    )


def _user_itinerary_prompt(request: dict, candidates: list[dict], data: Any,
                           previous_plan: dict | None = None,
                           change_summary: str = "",
                           feedback: list[str] | None = None) -> str:
    brief = _request_brief(request, data)
    dates = []
    try:
        from datetime import date as _date, timedelta

        start = _date.fromisoformat(request["start_date"])
        end = _date.fromisoformat(request["end_date"])
        current = start
        while current <= end:
            dates.append(current.isoformat())
            current += timedelta(days=1)
    except Exception:
        dates = []
    payload = {
        "request": brief,
        "dates": dates,
        "candidates": _availability(data, candidates),
        "availability_by_date": _date_availability(data, candidates, dates),
        "previous_plan": _plan_digest(previous_plan),
        "change_summary": change_summary,
        "validation_feedback": feedback or [],
        "output_schema": {
            "feasible": True,
            "title": "不超过 24 字的方案名",
            "summary": "不超过 100 字的方案说明",
            "days": [
                {
                    "date": "YYYY-MM-DD",
                    "theme": "当天主题",
                    "reason": "为什么这样安排，引用偏好或限制",
                    "stops": [{"poi_id": "候选 id", "duration_min": 75}],
                }
            ],
            "assumptions": ["需要说明的估算/假设"],
            "pending": ["需要出行前确认的信息"],
        },
        "infeasible_schema": {
            "feasible": False,
            "reason": "为什么无法满足",
            "unmet": ["未满足条件 1"],
            "suggestions": ["可执行的取舍 1"],
        },
    }
    return (
        "请根据下面的 JSON 生成按天行程。\n"
        "如果 previous_plan 存在，请在保留仍然有效要求的前提下重新组织；"
        "change_summary 说明了本次调整。\n"
        "validation_feedback 非空时，必须逐条修正。\n\n"
        + json.dumps(payload, ensure_ascii=False, indent=2)
    )


def _validate_itinerary_payload(payload: dict, request: dict,
                                candidates: list[dict]) -> dict[str, Any]:
    if not isinstance(payload, dict):
        raise DeepSeekError("schema", "AI 返回的行程不是对象。")
    if payload.get("feasible") is False:
        return payload
    if "feasible" not in payload:
        # 有些模型会省略 feasible，只要 days 合理就接受。
        payload["feasible"] = bool(payload.get("days"))
    if not payload.get("feasible"):
        return payload
    allowed = {p["id"] for p in candidates}
    days = payload.get("days")
    if not isinstance(days, list) or not days:
        raise DeepSeekError("schema", "AI 返回的行程缺少 days。")
    expected_dates = []
    try:
        from datetime import date as _date, timedelta

        start = _date.fromisoformat(request["start_date"])
        end = _date.fromisoformat(request["end_date"])
        current = start
        while current <= end:
            expected_dates.append(current.isoformat())
            current += timedelta(days=1)
    except Exception:
        expected_dates = []
    actual_dates = [d.get("date") for d in days if isinstance(d, dict)]
    if expected_dates and actual_dates != expected_dates:
        raise DeepSeekError(
            "schema",
            "AI 返回的日期与请求不一致。",
            f"期望 {expected_dates}，实际 {actual_dates}",
        )
    for day in days:
        if not isinstance(day, dict):
            raise DeepSeekError("schema", "AI 返回的某一天不是对象。")
        stops = day.get("stops")
        if not isinstance(stops, list) or not stops:
            raise DeepSeekError("schema", f"AI 没有为 {day.get('date')} 安排景点。")
        clean_stops = []
        for stop in stops:
            if not isinstance(stop, dict):
                raise DeepSeekError("schema", "AI 返回的景点项不是对象。")
            poi_id = stop.get("poi_id")
            if poi_id not in allowed:
                raise DeepSeekError(
                    "schema",
                    "AI 选择了候选列表之外的景点，已拒绝该方案。",
                    f"未知 id：{poi_id}",
                )
            duration = stop.get("duration_min")
            try:
                duration = int(duration)
            except (TypeError, ValueError):
                duration = None
            clean_stops.append({"poi_id": poi_id, "duration_min": duration})
        day["stops"] = clean_stops
    payload["days"] = days
    payload["title"] = str(payload.get("title") or "大连出行方案")[:40]
    payload["summary"] = str(payload.get("summary") or "")[:300]
    payload["assumptions"] = [str(x)[:300] for x in (payload.get("assumptions") or [])][:8]
    payload["pending"] = [str(x)[:300] for x in (payload.get("pending") or [])][:10]
    return payload


def propose_itinerary(request: dict, candidates: list[dict], data: Any,
                      api_key: str, base_url: str = DEFAULT_BASE_URL,
                      model: str = DEFAULT_MODEL,
                      previous_plan: dict | None = None,
                      change_summary: str = "",
                      feedback: list[str] | None = None) -> dict[str, Any]:
    """调用 DeepSeek 生成按天景点顺序；不信任其价格/时间。"""
    client = DeepSeekClient(api_key, base_url=base_url, model=model)
    messages = [
        {"role": "system", "content": _system_itinerary_prompt()},
        {"role": "user", "content": _user_itinerary_prompt(
            request, candidates, data, previous_plan, change_summary, feedback
        )},
    ]
    content = client.chat(messages, temperature=0.35, max_tokens=3000, json_mode=True)
    payload = _extract_json(content)
    return _validate_itinerary_payload(payload, request, candidates)


# ---------------------------------------------------------------------------
# 自然语言调整
# ---------------------------------------------------------------------------


def _system_adjustment_prompt() -> str:
    return (
        "你是旅行规划应用中的“需求变更解析器”。把用户的一句自然语言改动用结构化 JSON 表示，"
        "不生成行程，不编造景点，不修改没有提到的条件。\n"
        "规则：\n"
        "1. 只输出一个 JSON 对象，不要 Markdown 围栏。\n"
        "2. changes 中只放用户明确要求改变的字段；未提到的字段不要出现。\n"
        "3. 预算要同时给出 budget_amount 和 budget_basis（total=全团，per_person=人均）；"
        "用户说“总预算/全团”用 total，说“人均”用 per_person；若无法判断，保留当前口径并在 "
        "clarifications 中询问。\n"
        "4. “第二天10:30再出发”写成 day_start_times: {\"2\": \"10:30\"}；"
        "“晚到”若指第一天到达，写 arrival_time。\n"
        "5. 闭馆/去不了/取消某景点用 closed_poi_ids；单纯“不去/不想去”用 avoid；"
        "这些列表要给出变更后的完整列表，并把该景点从 must_visit 中移除。\n"
        "6. 新增必去用 must_visit 的完整列表，并把它从 avoid/closed_poi_ids 中移除。\n"
        "7. 景点只能使用给定 id；不确定是哪个景点时不要猜，写入 clarifications。\n"
        "8. 用户没有要求时，不要改变日期、人数、酒店、餐饮、交通方式、偏好。\n"
        "9. 如果完全无法理解，understood=false，changes 为空，并给出一个具体问题。\n"
        "10. 教学样例不是实时数据；不要把价格或开放时间写进 changes。"
    )


def _request_for_adjustment(request: dict) -> dict:
    keep = [
        "start_date", "end_date", "travelers", "origin_id", "budget",
        "included_categories", "preferences", "pace", "hotel_id", "dining_tier",
        "transport_mode", "must_visit", "avoid", "closed_poi_ids",
        "arrival_time", "departure_time", "day_start_times", "notes",
    ]
    return {k: request.get(k) for k in keep}


def _parse_hhmm(value: Any) -> str | None:
    if not isinstance(value, str):
        return None
    match = re.fullmatch(r"(\d{1,2})[:：点时](\d{1,2})?", value.strip())
    if not match:
        return None
    hour, minute = int(match.group(1)), int(match.group(2) or 0)
    if hour == 24 and minute == 0:
        return "24:00"
    if not (0 <= hour <= 23 and 0 <= minute <= 59):
        return None
    return f"{hour:02d}:{minute:02d}"


def _normalise_adjustment(payload: dict, request: dict, data: Any,
                          source: str) -> dict[str, Any]:
    """过滤 AI/本地解析结果，只允许白名单字段与真实景点 id。"""
    if not isinstance(payload, dict):
        payload = {"understood": False, "clarifications": ["没有解析出可用的调整。"]}
    changes_in = payload.get("changes")
    if not isinstance(changes_in, dict):
        changes_in = {}
    allowed_categories = {c["id"] for c in data.catalog.get("budget_categories", [])}
    allowed_pace = set(data.catalog.get("pace_profiles", {}))
    allowed_preferences = {t["id"] for t in data.catalog.get("preference_tags", [])}
    allowed_pois = set(data.attractions)
    allowed_hotels = set(data.hotels)
    allowed_dining = set(data.dining)
    allowed_transport = set(data.transport.get("modes", {}))
    max_days = int(data.catalog.get("limits", {}).get("days_max", 7))
    clarifications = [str(x) for x in (payload.get("clarifications") or []) if str(x).strip()]
    changes: dict[str, Any] = {}

    def add(key: str, value: Any) -> None:
        if value is not None and value != "":
            changes[key] = value

    # 预算
    budget_amount = changes_in.get("budget_amount")
    budget_basis = changes_in.get("budget_basis")
    if isinstance(changes_in.get("budget"), dict):
        budget_amount = changes_in["budget"].get("amount", budget_amount)
        budget_basis = changes_in["budget"].get("basis", budget_basis)
    if budget_amount is not None:
        try:
            amount = float(budget_amount)
            if amount > 0:
                add("budget_amount", round(amount, 2))
            else:
                clarifications.append("预算金额需要大于 0。")
        except (TypeError, ValueError):
            clarifications.append("没有识别出有效的预算金额。")
    if budget_basis in ("total", "per_person"):
        add("budget_basis", budget_basis)
    elif budget_basis not in (None, ""):
        clarifications.append("预算口径只能说“总预算”或“人均预算”。")

    # 人数与时间
    if changes_in.get("travelers") is not None:
        try:
            travelers = int(changes_in["travelers"])
            if 1 <= travelers <= int(data.catalog.get("limits", {}).get("travelers_max", 8)):
                add("travelers", travelers)
            else:
                clarifications.append("出行人数超出当前版本支持范围。")
        except (TypeError, ValueError):
            clarifications.append("没有识别出有效的人数。")
    if changes_in.get("arrival_time") is not None:
        parsed = _parse_hhmm(changes_in["arrival_time"])
        if parsed:
            add("arrival_time", parsed)
        else:
            clarifications.append("没有识别出有效的到达时间。")
    if changes_in.get("departure_time") is not None:
        parsed = _parse_hhmm(changes_in["departure_time"])
        if parsed:
            add("departure_time", parsed)
        else:
            clarifications.append("没有识别出有效的离开时间。")
    day_starts = changes_in.get("day_start_times")
    if isinstance(day_starts, dict) and day_starts:
        parsed_day_starts: dict[str, str] = {}
        for key, value in day_starts.items():
            try:
                idx = int(key)
            except (TypeError, ValueError):
                clarifications.append(f"无法识别第 {key} 天。")
                continue
            parsed = _parse_hhmm(value)
            if parsed and 1 <= idx <= max_days:
                parsed_day_starts[str(idx)] = parsed
            else:
                clarifications.append(f"第 {key} 天的出发时间不完整。")
        if parsed_day_starts:
            add("day_start_times", parsed_day_starts)

    # 日期
    for key in ("start_date", "end_date"):
        value = changes_in.get(key)
        if value is not None:
            try:
                from datetime import date

                date.fromisoformat(str(value))
                add(key, str(value))
            except ValueError:
                clarifications.append(f"{key} 不是有效日期。")

    # 枚举与列表
    if changes_in.get("pace") in allowed_pace:
        add("pace", changes_in["pace"])
    elif changes_in.get("pace") not in (None, ""):
        clarifications.append("无法识别这个行程节奏。")
    if changes_in.get("hotel_id") in allowed_hotels:
        add("hotel_id", changes_in["hotel_id"])
    elif changes_in.get("hotel_id") not in (None, ""):
        clarifications.append("住宿档位不在当前数据中。")
    if changes_in.get("dining_tier") in allowed_dining:
        add("dining_tier", changes_in["dining_tier"])
    elif changes_in.get("dining_tier") not in (None, ""):
        clarifications.append("餐饮档位不在当前数据中。")
    if changes_in.get("transport_mode") in allowed_transport:
        add("transport_mode", changes_in["transport_mode"])
    elif changes_in.get("transport_mode") not in (None, ""):
        clarifications.append("交通方式不在当前数据中。")
    if isinstance(changes_in.get("included_categories"), list):
        cats = [c for c in changes_in["included_categories"] if c in allowed_categories]
        unknown = [c for c in changes_in["included_categories"] if c not in allowed_categories]
        if unknown:
            clarifications.append(f"忽略了未知费用类别：{', '.join(map(str, unknown))}。")
        if cats:
            add("included_categories", cats)
    if isinstance(changes_in.get("preferences"), list):
        prefs = [p for p in changes_in["preferences"] if p in allowed_preferences]
        unknown = [p for p in changes_in["preferences"] if p not in allowed_preferences]
        if unknown:
            clarifications.append(f"忽略了未知偏好：{', '.join(map(str, unknown))}。")
        add("preferences", prefs)

    for key in ("must_visit", "avoid", "closed_poi_ids"):
        if isinstance(changes_in.get(key), list):
            values = []
            unknown = []
            for poi_id in changes_in[key]:
                if poi_id in allowed_pois:
                    values.append(poi_id)
                else:
                    unknown.append(str(poi_id))
            if unknown:
                clarifications.append(f"忽略了不存在的景点：{', '.join(unknown)}。")
            changes[key] = list(dict.fromkeys(values))

    # 互相去重：闭馆/避开优先，必去不能与它们冲突
    if "must_visit" in changes:
        base_avoid = set(changes.get("avoid", request.get("avoid") or []))
        base_closed = set(changes.get("closed_poi_ids", request.get("closed_poi_ids") or []))
        removed = [p for p in changes["must_visit"] if p in base_avoid or p in base_closed]
        if removed:
            changes["must_visit"] = [p for p in changes["must_visit"] if p not in removed]
            clarifications.append(
                "同时从必去中移除了已避开/闭馆的景点："
                + "、".join(data.attractions[p]["name"] for p in removed if p in data.attractions)
            )
    if "closed_poi_ids" in changes and "must_visit" not in changes:
        must = request.get("must_visit") or []
        removed = [p for p in changes["closed_poi_ids"] if p in must]
        if removed:
            new_must = [p for p in must if p not in removed]
            changes["must_visit"] = new_must
            clarifications.append(
                "闭馆景点已自动从必去中移除："
                + "、".join(data.attractions[p]["name"] for p in removed if p in data.attractions)
            )
    if "avoid" in changes:
        must = changes.get("must_visit", request.get("must_visit") or [])
        removed = [p for p in changes["avoid"] if p in must]
        if removed:
            changes["must_visit"] = [p for p in must if p not in removed]
            clarifications.append(
                "已避开景点已自动从必去中移除："
                + "、".join(data.attractions[p]["name"] for p in removed if p in data.attractions)
            )

    if changes_in.get("notes") is not None:
        add("notes", str(changes_in["notes"])[:500])
    if changes_in.get("note_append") is not None:
        old = str(request.get("notes") or "").strip()
        add("notes", (old + ("；" if old else "") + str(changes_in["note_append"]))[:500])

    understood = bool(payload.get("understood", bool(changes)))
    summary = str(payload.get("summary") or "").strip()
    if not summary and changes:
        summary = "、".join(changes.keys())
    if not changes and not clarifications:
        clarifications.append("没有识别出要修改的条件，请换一种具体说法。")
        understood = False
    return {
        "understood": understood and bool(changes),
        "summary": summary,
        "changes": changes,
        "clarifications": clarifications,
        "source": source,
    }


def parse_adjustment(text: str, request: dict, data: Any, api_key: str,
                     base_url: str = DEFAULT_BASE_URL,
                     model: str = DEFAULT_MODEL) -> dict[str, Any]:
    """用 DeepSeek 把自然语言改成白名单字段。失败由调用方决定重试/本地解析。"""
    text = (text or "").strip()
    if not text:
        raise DeepSeekError("empty_input", "请先写下想调整的内容。", retryable=False)
    candidates = [
        {"id": poi["id"], "name": poi["name"], "area": poi.get("district", "")}
        for poi in data.attractions.values()
    ]
    payload = {
        "current_request": _request_for_adjustment(request),
        "attractions": candidates,
        "supported_fields": [
            "budget_amount", "budget_basis", "travelers", "included_categories",
            "preferences", "pace", "hotel_id", "dining_tier", "transport_mode",
            "must_visit", "avoid", "closed_poi_ids", "arrival_time",
            "departure_time", "day_start_times", "start_date", "end_date",
            "notes", "note_append",
        ],
        "user_text": text,
        "output_schema": {
            "understood": True,
            "summary": "一句话说明改了什么",
            "changes": {"budget_amount": 2600, "budget_basis": "total"},
            "clarifications": [],
        },
    }
    client = DeepSeekClient(api_key, base_url=base_url, model=model)
    content = client.chat(
        [
            {"role": "system", "content": _system_adjustment_prompt()},
            {"role": "user", "content": json.dumps(payload, ensure_ascii=False, indent=2)},
        ],
        temperature=0.1,
        max_tokens=1200,
        json_mode=True,
    )
    raw = _extract_json(content)
    return _normalise_adjustment(raw, request, data, source="ai")


def _find_name_in_text(text: str, name: str) -> int:
    """返回景点名在文本中的位置，找不到返回 -1；允许有限的简称匹配。"""
    if name in text:
        return text.find(name)
    aliases: list[str] = []
    stripped_suffix = name.replace("景区", "").replace("海洋公园", "")
    if stripped_suffix != name and len(stripped_suffix) >= 3:
        aliases.append(stripped_suffix)
    if name.startswith("大连"):
        stripped_city = name[2:]
        # “大连博物馆”去掉城市后只剩“博物馆”，太泛，容易误伤“旅顺博物馆”。
        if len(stripped_city) >= 4 and stripped_city != "博物馆":
            aliases.append(stripped_city)
    for alias in aliases:
        if alias in text:
            return text.find(alias)
    return -1


def parse_adjustment_locally(text: str, request: dict, data: Any) -> dict[str, Any]:
    """无 Key 或 AI 解析失败后的规则兜底，只支持常见、明确的说法。"""
    text = (text or "").strip()
    changes: dict[str, Any] = {}
    clarifications: list[str] = []
    summary_bits: list[str] = []

    # 预算
    budget_match = re.search(
        r"(人均|全团|总)?\s*(?:预算)[^0-9]{0,10}(\d+(?:\.\d+)?)\s*(?:元|块)?", text
    )
    if not budget_match:
        budget_match = re.search(r"(?:降到|改为|调整到|提高到|减少到)\s*(\d+(?:\.\d+)?)\s*元", text)
    if budget_match:
        groups = budget_match.groups()
        if len(groups) == 2:
            basis_word, amount_text = groups
        else:
            basis_word, amount_text = "", groups[0]
        try:
            amount = float(amount_text)
            if amount > 0:
                changes["budget_amount"] = amount
                if basis_word == "人均":
                    changes["budget_basis"] = "per_person"
                elif basis_word in ("全团", "总"):
                    changes["budget_basis"] = "total"
                summary_bits.append(f"预算改为 ¥{amount:,.0f}")
        except ValueError:
            pass
    if "人均" in text and "budget_amount" in changes:
        changes["budget_basis"] = "per_person"
    if ("总预算" in text or "全团" in text) and "budget_amount" in changes:
        changes["budget_basis"] = "total"
    # “预算减少 500 / 增加 500”按差额理解；“降到/提高到 2600”才是设为目标值。
    delta = re.search(r"(减少|降低|降|增加|提高|加)\s*(\d+(?:\.\d+)?)\s*(?:元|块)?", text)
    if delta and not re.search(r"(减少|降低|降|增加|提高|加)\s*(到|为|至)", text):
        try:
            value = float(delta.group(2))
            old_amount = float((request.get("budget") or {}).get("amount", 0) or 0)
            if delta.group(1) in ("减少", "降低", "降"):
                new_amount = max(0, old_amount - value)
            else:
                new_amount = old_amount + value
            if new_amount > 0:
                changes["budget_amount"] = new_amount
                # 去掉前面把它误当“目标值”的摘要，改用差额描述。
                summary_bits = [s for s in summary_bits if not s.startswith("预算改为")]
                summary_bits.append(f"预算调整为 ¥{new_amount:,.0f}")
        except (TypeError, ValueError):
            pass

    # 人数
    people = re.search(r"(\d+)\s*(?:人|个人|位)", text)
    if people:
        travelers = int(people.group(1))
        if 1 <= travelers <= 8:
            changes["travelers"] = travelers
            summary_bits.append(f"{travelers} 人")

    # 第二天晚出发
    day_time = re.search(r"第\s*([二三四五六七2-7])\s*天[^0-9]{0,8}(\d{1,2})[:：点](\d{1,2})?", text)
    if day_time:
        day_map = {"二": 2, "三": 3, "四": 4, "五": 5, "六": 6, "七": 7, "2": 2, "3": 3, "4": 4, "5": 5, "6": 6, "7": 7}
        idx = day_map.get(day_time.group(1), 2)
        hh = int(day_time.group(2))
        mm = int(day_time.group(3) or 0)
        if 0 <= hh <= 23 and 0 <= mm <= 59:
            changes["day_start_times"] = {str(idx): f"{hh:02d}:{mm:02d}"}
            summary_bits.append(f"第 {idx} 天 {hh:02d}:{mm:02d} 出发")
    # 第一天晚到
    arrival = re.search(r"晚到[^0-9]{0,4}(\d{1,2})[:：点](\d{1,2})?", text)
    if arrival:
        hh = int(arrival.group(1))
        mm = int(arrival.group(2) or 0)
        prefix = text[max(0, arrival.start() - 10): arrival.start()]
        if "第二天" not in prefix and "第2天" not in prefix:
            if 0 <= hh <= 23 and 0 <= mm <= 59:
                changes["arrival_time"] = f"{hh:02d}:{mm:02d}"
                summary_bits.append(f"到达时间改为 {hh:02d}:{mm:02d}")

    # 景点意图
    must = list(request.get("must_visit") or [])
    avoid = list(request.get("avoid") or [])
    closed = list(request.get("closed_poi_ids") or [])
    for poi in data.attractions.values():
        pos = _find_name_in_text(text, poi["name"])
        if pos < 0:
            continue
        around = text[max(0, pos - 8): pos + len(poi["name"]) + 8]
        if any(word in around for word in ("闭馆", "关闭", "不开", "去不了", "临时取消")):
            if poi["id"] not in closed:
                closed.append(poi["id"])
            if poi["id"] in must:
                must.remove(poi["id"])
            summary_bits.append(f"{poi['name']}按闭馆处理")
        elif any(word in around for word in ("不去", "不想去", "取消", "删掉", "避开")):
            if poi["id"] not in avoid:
                avoid.append(poi["id"])
            if poi["id"] in must:
                must.remove(poi["id"])
            summary_bits.append(f"避开{poi['name']}")
        elif any(word in around for word in ("必去", "一定要去", "加上", "新增")):
            if poi["id"] not in must:
                must.append(poi["id"])
            if poi["id"] in avoid:
                avoid.remove(poi["id"])
            if poi["id"] in closed:
                closed.remove(poi["id"])
            summary_bits.append(f"加入必去{poi['name']}")
    if must != list(request.get("must_visit") or []):
        changes["must_visit"] = must
    if avoid != list(request.get("avoid") or []):
        changes["avoid"] = avoid
    if closed != list(request.get("closed_poi_ids") or []):
        changes["closed_poi_ids"] = closed

    # 节奏
    if any(word in text for word in ("轻松", "慢一点", "不赶", "少排")):
        changes["pace"] = "relaxed"
        summary_bits.append("节奏改为轻松")
    elif any(word in text for word in ("紧凑", "多去", "赶一点")):
        changes["pace"] = "packed"
        summary_bits.append("节奏改为紧凑")
    elif "适中" in text:
        changes["pace"] = "balanced"
        summary_bits.append("节奏改为适中")

    if not changes and not clarifications:
        clarifications.append("没有识别出明确调整。可以试试“总预算降到 2600 元”“第二天 10:30 再出发”或“老虎滩闭馆，换一个”。")
    raw = {
        "understood": bool(changes),
        "summary": "；".join(summary_bits),
        "changes": changes,
        "clarifications": clarifications,
    }
    return _normalise_adjustment(raw, request, data, source="local")


# ---------------------------------------------------------------------------
# 合并补丁
# ---------------------------------------------------------------------------


def merge_request(request: dict, result: dict[str, Any]) -> dict[str, Any]:
    """把已通过白名单过滤的 changes 合并到 request，未提到的字段保持不变。"""
    merged = deepcopy(request)
    changes = result.get("changes") or {}
    if "budget_amount" in changes:
        merged.setdefault("budget", {})
        merged["budget"]["amount"] = changes["budget_amount"]
    if "budget_basis" in changes:
        merged.setdefault("budget", {})
        merged["budget"]["basis"] = changes["budget_basis"]
    for key in ("travelers", "start_date", "end_date", "arrival_time", "departure_time",
                "pace", "hotel_id", "dining_tier", "transport_mode",
                "included_categories", "preferences", "must_visit", "avoid",
                "closed_poi_ids", "notes"):
        if key in changes:
            merged[key] = deepcopy(changes[key])
    if "day_start_times" in changes:
        existing = dict(merged.get("day_start_times") or {})
        existing.update(changes["day_start_times"])
        merged["day_start_times"] = existing
    return merged
