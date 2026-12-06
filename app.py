"""行迹 · AI 出行规划与行程调整助手（Streamlit 入口）。

运行：
    streamlit run app.py

模块划分：
- app.py           入口、页面、导航与 Streamlit 状态
- planner_core.py  选点、行程编译与生成（无 Streamlit 依赖）
- calendar_export.py .ics 导出
- plan_store.py    已保存方案的原子 JSON 读写
- ui_theme.py      主题 CSS
- ui_components.py Hero 与通用 UI 片段

说明：
- AI 只提出按天景点顺序；费用、具体时刻、开放时间与交通衔接由 Python 编译和校验。
- 所有景点/价格/交通均为 data/*.json 中的教学样例，不是实时数据。
"""

from __future__ import annotations

import base64
import hmac
import html
import json
import math
import os
import uuid
from copy import deepcopy
from urllib.parse import quote
from datetime import date, datetime, time, timedelta, timezone
from pathlib import Path
from typing import Any

import streamlit as st
import pydeck as pdk
from streamlit.components.v1 import declare_component
st.set_page_config(
    page_title="行迹 · AI出行规划",
    page_icon="✈️"
)
from AI import (
    DEFAULT_BASE_URL,
    DEFAULT_MODEL,
    DeepSeekError,
    merge_request,
    parse_adjustment,
    parse_adjustment_locally,
    propose_itinerary,
    resolve_api_key,
    test_connection,
)
from hotel_live import LiveHotelError, search_live_hotels
from calendar_export import build_compatible_ics, build_plan_ics, calendar_filename, compatibility_filename
from plan_store import delete_saved_plan, load_saved_store, save_saved_store, upsert_plan
from planner_core import PlanCompileError, PlanQualityError, generate_plan
from ui_components import _cn_date, _hero, _section, _status_badge, esc, money
from ui_theme import inject_theme
from weather import (
    city_forecast_window_ok,
    fetch_forecast,
    is_rainy,
    weather_icon,
    weather_label,
)
from zoneinfo import ZoneInfo
from validator import (
    CATEGORY_LABELS,
    WEEKDAY_LABELS,
    RequestValidationError,
    TravelData,
    estimate_minimum_budget,
    estimate_transit,
    evaluate_plan,
    find_unmet_conditions,
    opening_for,
    prepare_request,
    validate_request,
)

ROOT = Path(__file__).resolve().parent
DATA_DIR = ROOT / "data"
SAVED_FILE = DATA_DIR / "saved_plans.json"

NAV_FORM = "① 填写需求"
NAV_PLAN = "② 行程方案"
NAV_ADJUST = "③ 调整与确认"
NAV_SAVED = "④ 已保存方案"
NAV_ITEMS = [NAV_FORM, NAV_PLAN, NAV_ADJUST, NAV_SAVED]
HOTEL_IMAGES = ROOT / "assets" / "hotels"
ATTRACTION_IMAGES = ROOT / "assets" / "attractions"
HOTEL_IMAGE_LABELS = {
    "room": "客房",
    "lobby": "大堂",
    "seaview": "海景",
    "family": "亲子房",
    "gym": "健身房",
    "pool": "泳池",
    "restaurant": "餐厅",
    "meeting": "会议室",
}
HOTEL_LEVEL_SHORT = {
    "economy": "经济",
    "comfort": "舒适",
    "family": "亲子",
    "business": "商务",
    "seaview": "海景",
    "resort": "度假",
    "transit": "交通",
    "boutique": "精品",
    "apartment": "公寓",
}
REMOTE_DISTRICTS = {"旅顺口区", "金州区", "普兰店区", "瓦房店市", "庄河市", "长海县"}
# 彩色道路/POI 底图；不依赖百度/高德 Key，坐标仍为 WGS84。
BASEMAP_STYLE = "https://tiles.openfreemap.org/styles/bright"
ATTRACTION_PICKER = declare_component(
    "attraction_picker", path=str(ROOT / "components" / "attraction_picker")
)

HOTEL_LEVEL_COLORS = {
    "economy": [84, 124, 116],
    "comfort": [15, 107, 104],
    "family": [228, 113, 87],
    "business": [57, 103, 137],
    "seaview": [44, 143, 163],
    "resort": [179, 123, 60],
    "transit": [108, 122, 137],
    "boutique": [139, 107, 158],
    "apartment": [93, 138, 95],
}

st.set_page_config(
    page_title="行迹 · AI 出行规划",
    page_icon="🧭",
    layout="wide",
    initial_sidebar_state="expanded",
)

# ---------------------------------------------------------------------------
# 视觉样式
# ---------------------------------------------------------------------------

inject_theme()


# ---------------------------------------------------------------------------
# 数据与状态
# ---------------------------------------------------------------------------


@st.cache_resource(show_spinner=False)
def load_travel_data() -> TravelData:
    return TravelData.from_dir(DATA_DIR)


def read_json(path: Path) -> dict:
    with path.open("r", encoding="utf-8") as fh:
        return json.load(fh)


@st.cache_data(show_spinner=False)
def load_attraction_media() -> dict:
    path = DATA_DIR / "attraction_media.json"
    if not path.exists():
        return {}
    try:
        return read_json(path)
    except Exception:
        return {}


def load_samples() -> list[dict]:
    return read_json(DATA_DIR / "sample_requests.json").get("samples", [])


@st.cache_data(ttl=600, show_spinner=False)
def cached_live_hotel_search(api_key: str, district: str, check_in: str,
                            check_out: str, adults: int) -> list[dict]:
    return search_live_hotels(
        api_key=api_key,
        district=district,
        check_in=date.fromisoformat(check_in),
        check_out=date.fromisoformat(check_out),
        adults=adults,
    )


@st.cache_data(ttl=1800, show_spinner=False)
def cached_forecast(dates: tuple[str, ...]) -> dict:
    return fetch_forecast(list(dates))


def _secret_key() -> str:
    try:
        return str(st.secrets.get("DEEPSEEK_API_KEY", "") or "").strip()
    except Exception:
        return ""


def _secret_setting(name: str, fallback: str) -> str:
    try:
        value = st.secrets.get(name, "")
        return str(value or "").strip() or fallback
    except Exception:
        return fallback


def current_api_key() -> str:
    explicit = str(st.session_state.get("api_key_input", "") or "").strip()
    if explicit:
        return explicit
    secret = _secret_key()
    if secret:
        return secret
    return resolve_api_key()


def key_source_label() -> str:
    if str(st.session_state.get("api_key_input", "") or "").strip():
        return "侧边栏临时输入（仅本次会话）"
    if _secret_key():
        return "Streamlit secrets"
    if resolve_api_key():
        return "环境变量"
    return "未配置"


def _default_request(data: TravelData) -> dict:
    samples = load_samples()
    if samples:
        return deepcopy(samples[0]["request"])
    d = data.catalog.get("defaults", {})
    today = date.today()
    return {
        "destination_id": data.catalog["destination"]["id"],
        "start_date": (today + timedelta(days=14)).isoformat(),
        "end_date": (today + timedelta(days=15)).isoformat(),
        "travelers": d.get("travelers", 2),
        "origin_id": d.get("origin_id", "beijing"),
        "budget": {"amount": d.get("budget_amount", 4200), "basis": d.get("budget_basis", "total")},
        "included_categories": d.get("included_categories", ["tickets", "lodging", "meals"]),
        "preferences": ["sea", "relaxed"],
        "pace": d.get("pace", "relaxed"),
        "hotel_id": d.get("hotel_id", "hotel_comfort"),
        "dining_tier": d.get("dining_tier", "standard"),
        "transport_mode": d.get("transport_mode", "mixed"),
        "must_visit": [],
        "avoid": [],
        "arrival_time": d.get("arrival_time", "09:30"),
        "departure_time": d.get("departure_time", "18:00"),
        "day_start_times": {},
        "closed_poi_ids": [],
        "notes": "",
    }


def init_state(data: TravelData) -> None:
    defaults: dict[str, Any] = {
        "nav": NAV_FORM,
        "form_nonce": 0,
        "request": _default_request(data),
        "plan": None,
        "plan_diff": None,
        "infeasible": None,
        "fallback_plan": None,
        "ai_error": None,
        "last_ai_action": None,
        "adjust_text": "",
        "pending_adjustment": None,
        "adjust_error": None,
        "adjust_validation_error": None,
        "adjust_notice": None,
        "api_key_input": "",
        "model_name": _secret_setting("DEEPSEEK_MODEL",
                                      os.getenv("DEEPSEEK_MODEL", DEFAULT_MODEL)),
        "base_url": _secret_setting("DEEPSEEK_BASE_URL",
                                    os.getenv("DEEPSEEK_BASE_URL", DEFAULT_BASE_URL)),
        "api_test": None,
        "delete_confirm_id": None,
        "form_errors": [],
        "show_hotel_map": False,
        "map_hotel_id": None,
        "live_hotel_mode": False,
        "live_hotel_results": [],
        "live_hotel_error": "",
        "live_hotel_id": None,
    }
    for key, value in defaults.items():
        if key not in st.session_state:
            st.session_state[key] = value


def go_to(page: str) -> None:
    """在当前脚本跑完后切换页面，避免直接改写已实例化的 radio 状态。"""
    st.session_state["_next_nav"] = page


def apply_next_nav() -> None:
    nxt = st.session_state.pop("_next_nav", None)
    if nxt in NAV_ITEMS:
        st.session_state.nav = nxt


def reset_for_request(raw: dict, nav: str = NAV_FORM) -> None:
    st.session_state.request = deepcopy(raw)
    st.session_state.plan = None
    st.session_state.infeasible = None
    st.session_state.fallback_plan = None
    st.session_state.plan_diff = None
    st.session_state.ai_error = None
    st.session_state.last_ai_action = None
    st.session_state.pending_adjustment = None
    st.session_state.adjust_error = None
    st.session_state.adjust_validation_error = None
    st.session_state.adjust_notice = None
    st.session_state.show_hotel_map = False
    st.session_state.map_hotel_id = raw.get("hotel_id")
    st.session_state.live_hotel_mode = False
    st.session_state.live_hotel_results = []
    st.session_state.live_hotel_error = ""
    st.session_state.live_hotel_id = None
    st.session_state.form_nonce += 1
    go_to(nav)


# ---------------------------------------------------------------------------
# 行程编译与生成
# ---------------------------------------------------------------------------


def _poi_name(data: TravelData, poi_id: str) -> str:
    poi = data.attraction(str(poi_id))
    return poi["name"] if poi else str(poi_id)


def plan_stop_ids(plan: dict | None) -> list[str]:
    result = []
    for day in (plan or {}).get("days") or []:
        for item in day.get("items") or []:
            if item.get("type") == "attraction" and item.get("poi_id"):
                result.append(str(item["poi_id"]))
    return result


def plan_stops_by_day(plan: dict | None) -> dict[str, list[str]]:
    result: dict[str, list[str]] = {}
    for day in (plan or {}).get("days") or []:
        result[day.get("date", "")] = [
            str(item["poi_id"]) for item in day.get("items") or []
            if item.get("type") == "attraction" and item.get("poi_id")
        ]
    return result


def describe_changes(old_request: dict, new_request: dict, data: TravelData,
                     result: dict) -> list[tuple[str, str, str]]:
    rows: list[tuple[str, str, str]] = []
    labels = {
        "travelers": "人数", "arrival_time": "第一天到达", "departure_time": "最后一天离开",
        "pace": "节奏", "hotel_id": "住宿", "dining_tier": "餐饮档位",
        "transport_mode": "市内交通", "start_date": "开始日期", "end_date": "结束日期",
        "notes": "补充说明", "included_categories": "预算包含", "must_visit": "必去景点",
        "avoid": "避开景点", "closed_poi_ids": "闭馆/不可用", "preferences": "偏好",
        "day_start_times": "每日出发时间",
    }
    name_maps = {
        "hotel_id": {k: v["name"] for k, v in data.hotels.items()},
        "dining_tier": {k: v["label"] for k, v in data.dining.items()},
        "transport_mode": {k: v.get("label", k) for k, v in data.transport.get("modes", {}).items()},
        "pace": {k: v.get("label", k) for k, v in data.catalog.get("pace_profiles", {}).items()},
    }

    def fmt(key: str, value: Any) -> str:
        if value is None or value == "":
            return "—"
        if key in name_maps:
            return name_maps[key].get(value, str(value))
        if key in ("must_visit", "avoid", "closed_poi_ids"):
            return "、".join(_poi_name(data, p) for p in value) or "无"
        if key == "included_categories":
            return "、".join(CATEGORY_LABELS.get(c, c) for c in value)
        if key == "preferences":
            mapping = {t["id"]: t["label"] for t in data.catalog.get("preference_tags", [])}
            return "、".join(mapping.get(p, p) for p in value)
        if key == "day_start_times":
            return "；".join(f"第{k}天 {v}" for k, v in value.items())
        return str(value)

    if old_request.get("budget") != new_request.get("budget"):
        old_b = old_request.get("budget") or {}
        new_b = new_request.get("budget") or {}
        basis = {"total": "全团", "per_person": "人均"}
        rows.append((
            "预算",
            f"{basis.get(old_b.get('basis'), '')} ¥{old_b.get('amount', '—')}",
            f"{basis.get(new_b.get('basis'), '')} ¥{new_b.get('amount', '—')}",
        ))
    for key in ("travelers", "arrival_time", "departure_time", "pace", "hotel_id",
                "dining_tier", "transport_mode", "start_date", "end_date",
                "included_categories", "must_visit", "avoid", "closed_poi_ids",
                "preferences", "day_start_times", "notes"):
        old, new = old_request.get(key), new_request.get(key)
        if old != new:
            rows.append((labels.get(key, key), fmt(key, old), fmt(key, new)))
    if result.get("summary") and not any(row[0] == "调整摘要" for row in rows):
        rows.append(("调整摘要", "—", result["summary"]))
    return rows


def make_tradeoffs(request: dict, data: TravelData, plan: dict | None,
                   evaluation: dict | None) -> list[dict]:
    options: list[dict] = []
    costs = (plan or {}).get("costs") or {}
    if not costs and evaluation:
        costs = evaluation.get("costs") or {}
    if costs and not costs.get("budget_ok"):
        included = float(costs.get("included_total", 0))
        travelers = int(request.get("travelers", 1))
        basis = (request.get("budget") or {}).get("basis", "total")
        if basis == "per_person":
            target = math.ceil(included / max(1, travelers) / 10) * 10
            options.append({
                "id": "raise_budget",
                "label": f"把人均预算提高到 ¥{target:,}",
                "description": "让当前方案的全部费用纳入预算；这是最快但最直接的取舍。",
                "action": {"type": "set_budget", "amount": target, "basis": "per_person"},
            })
        else:
            target = math.ceil(included / 10) * 10
            options.append({
                "id": "raise_budget",
                "label": f"把全团预算提高到 ¥{target:,}",
                "description": "让当前方案的全部费用纳入预算。",
                "action": {"type": "set_budget", "amount": target, "basis": "total"},
            })
        minimum = estimate_minimum_budget(request, data)
        if minimum.get("amount") and minimum["amount"] < included:
            min_amount = float(minimum["suggested_budget"])
            min_basis = str(minimum.get("budget_basis") or "total")
            if min_basis == "per_person":
                min_amount = math.ceil(min_amount / max(1, travelers) / 10) * 10
                min_label = f"先把人均预算提高到 ¥{min_amount:,}"
            else:
                min_label = f"先提高到最低必要预算 ¥{min_amount:,}"
            options.append({
                "id": "raise_to_minimum",
                "label": min_label,
                "description": "只覆盖必去门票/最低档必要费用；之后可能还要减少可选景点。",
                "action": {"type": "set_budget", "amount": min_amount,
                           "basis": min_basis},
            })
        current_hotel = data.hotels.get(request.get("hotel_id"))
        cheapest = min(data.hotels.values(), key=lambda h: float(h["price"]["amount"]))
        if current_hotel and current_hotel["id"] != cheapest["id"] and costs.get("nights", 0) > 0:
            rooms = int(costs.get("rooms", 1))
            nights = int(costs.get("nights", 0))
            save = (float(current_hotel["price"]["amount"])
                    - float(cheapest["price"]["amount"])) * rooms * nights
            options.append({
                "id": "downgrade_hotel",
                "label": f"换经济型住宿（约省 ¥{save:,.0f}）",
                "description": "降低住宿档位，保留景点和日期不变。",
                "action": {"type": "set_hotel", "hotel_id": cheapest["id"],
                           "label": cheapest["name"]},
            })
        must = list(request.get("must_visit") or [])
        if must:
            poi = data.attraction(must[0])
            if poi:
                ticket = poi.get("ticket") or {}
                unit = float(ticket.get("amount", 0) or 0)
                save = unit * travelers if ticket.get("unit") == "per_person" else unit
                options.append({
                    "id": "remove_must",
                    "label": f"移除必去「{poi['name']}」（约省 ¥{save:,.0f}）",
                    "description": "这会改变硬性要求；需要你确认后再重排。",
                    "action": {"type": "remove_must", "poi_id": poi["id"]},
                })
        if request.get("dining_tier") != "simple":
            options.append({
                "id": "downgrade_dining",
                "label": "把餐饮改为简单实惠",
                "description": "降低每餐估算，不改变景点安排。",
                "action": {"type": "set_dining", "tier": "simple"},
            })
        if len(plan_stop_ids(plan)) > 0:
            optional = [p for p in plan_stop_ids(plan) if p not in set(request.get("must_visit") or [])]
            if optional:
                poi = data.attraction(optional[-1])
                if poi:
                    options.append({
                        "id": "remove_optional",
                        "label": f"去掉可选景点「{poi['name']}」",
                        "description": "减少门票/交通支出，同时给行程留出余量。",
                        "action": {"type": "remove_optional", "poi_id": poi["id"]},
                    })
    if len(request.get("start_date", "")) == 10 and request.get("end_date"):
        try:
            start = date.fromisoformat(request["start_date"])
            end = date.fromisoformat(request["end_date"])
            if end > start:
                options.append({
                    "id": "shorten",
                    "label": "缩短为一日行程",
                    "description": "减少一晚住宿和一天餐饮；会牺牲部分景点。",
                    "action": {"type": "shorten_trip"},
                })
        except ValueError:
            pass
    if not options and plan and plan.get("validation", {}).get("issues"):
        for issue in plan["validation"]["issues"]:
            if issue.get("level") == "error":
                options.append({
                    "id": f"issue_{issue.get('code')}",
                    "label": issue.get("suggestion") or "按说明调整条件",
                    "description": issue.get("message", ""),
                    "action": {"type": "none"},
                })
    return options[:5]


# ---------------------------------------------------------------------------
# 生成动作与重试
# ---------------------------------------------------------------------------


def _do_generate(request: dict, data: TravelData, *, previous_plan: dict | None = None,
                 change_summary: str = "", force_local: bool = False,
                 adjustment: dict | None = None, retry_of: dict | None = None) -> None:
    key = current_api_key()
    action = {
        "kind": "generate",
        "request": deepcopy(request),
        "previous_plan": deepcopy(previous_plan),
        "change_summary": change_summary,
        "force_local": force_local,
        "adjustment": deepcopy(adjustment),
    }
    st.session_state.last_ai_action = action
    st.session_state.ai_error = None
    st.session_state.infeasible = None
    mode = "本地示例规划" if (force_local or not key) else "DeepSeek AI 规划"
    try:
        with st.spinner(f"{mode}中，并用 Python 复核时间、开放、交通与预算…"):
            result = generate_plan(
                request, data, key, st.session_state.base_url,
                st.session_state.model_name, force_local=force_local,
                previous_plan=previous_plan, change_summary=change_summary,
                adjustment=adjustment,
            )
    except DeepSeekError as exc:
        st.session_state.ai_error = exc.to_dict()
        go_to(NAV_PLAN)
        st.rerun()
        return
    except PlanQualityError as exc:
        st.session_state.ai_error = {
            "kind": "plan_quality",
            "message": str(exc),
            "detail": "AI 方案连续两次未通过 Python 校验。可以重试，或改用本地示例规划。",
            "retryable": True,
        }
        go_to(NAV_PLAN)
        st.rerun()
        return
    except Exception as exc:  # 不掩盖未知异常，但保留用户输入
        st.session_state.ai_error = {
            "kind": "unexpected",
            "message": "生成方案时发生意外错误。",
            "detail": f"{type(exc).__name__}: {exc}",
            "retryable": True,
        }
        go_to(NAV_PLAN)
        st.rerun()
        return

    if result.get("kind") == "plan" and result.get("plan"):
        new_plan = result["plan"]
        old_plan = st.session_state.plan
        if previous_plan or old_plan:
            base = previous_plan or old_plan
            st.session_state.plan_diff = build_plan_diff(base, new_plan, request, data)
        else:
            st.session_state.plan_diff = None
        st.session_state.plan = new_plan
        st.session_state.request = deepcopy(new_plan["request"])
        st.session_state.infeasible = None if new_plan.get("ok") else {
            "reason": "方案已生成，但未满足全部约束。",
            "unmet": new_plan.get("validation", {}).get("unmet", []),
            "suggestions": [],
            "plan": new_plan,
        }
        st.session_state.fallback_plan = None
        st.session_state.ai_error = None
        st.session_state.adjust_error = None
        st.session_state.adjust_validation_error = None
        st.session_state.adjust_notice = None
        st.session_state.pending_adjustment = None
        st.session_state.form_nonce += 1
    else:
        old = st.session_state.plan
        if old:
            st.session_state.fallback_plan = old
        st.session_state.infeasible = result
        st.session_state.plan = None
        st.session_state.plan_diff = None
        st.session_state.ai_error = None
    go_to(NAV_PLAN)
    st.rerun()


def build_plan_diff(old_plan: dict | None, new_plan: dict, new_request: dict,
                    data: TravelData) -> dict:
    old_stops = plan_stop_ids(old_plan)
    new_stops = plan_stop_ids(new_plan)
    old_costs = (old_plan or {}).get("costs") or {}
    new_costs = new_plan.get("costs") or {}
    old_req = (old_plan or {}).get("request") or {}
    rows = describe_changes(old_req, new_request, data, {})
    return {
        "rows": rows,
        "removed": [_poi_name(data, p) for p in old_stops if p not in new_stops],
        "added": [_poi_name(data, p) for p in new_stops if p not in old_stops],
        "old_total": old_costs.get("included_total"),
        "new_total": new_costs.get("included_total"),
        "old_ok": (old_plan or {}).get("ok"),
        "new_ok": new_plan.get("ok"),
        "reason": new_plan.get("adjustment_notice") or new_plan.get("change_summary") or "",
        "old_unmet": (old_plan or {}).get("validation", {}).get("unmet", []),
        "new_unmet": new_plan.get("validation", {}).get("unmet", []),
    }


def _do_parse_adjustment(text: str, data: TravelData, use_local: bool = False) -> None:
    if not st.session_state.plan:
        return
    key = current_api_key()
    st.session_state.adjust_error = None
    st.session_state.adjust_validation_error = None
    try:
        with st.spinner("解析调整内容…" if (key and not use_local) else "按本地规则解析调整…"):
            if key and not use_local:
                result = parse_adjustment(
                    text, st.session_state.plan["request"], data, key,
                    base_url=st.session_state.base_url,
                    model=st.session_state.model_name,
                )
            else:
                result = parse_adjustment_locally(
                    text, st.session_state.plan["request"], data
                )
    except DeepSeekError as exc:
        st.session_state.adjust_error = exc.to_dict()
        st.session_state.last_ai_action = {
            "kind": "parse_adjustment", "text": text,
        }
        st.rerun()
        return
    except Exception as exc:
        st.session_state.adjust_error = {
            "kind": "unexpected", "message": "解析调整时发生意外错误。",
            "detail": f"{type(exc).__name__}: {exc}", "retryable": True,
        }
        st.session_state.last_ai_action = {"kind": "parse_adjustment", "text": text}
        st.rerun()
        return
    st.session_state.last_ai_action = {"kind": "parse_adjustment", "text": text}
    if result.get("understood") and result.get("changes"):
        st.session_state.pending_adjustment = {
            "result": result,
            "old_request": deepcopy(st.session_state.plan["request"]),
            "text": text,
        }
        st.session_state.adjust_notice = (
            "已由 DeepSeek 解析，请确认后再应用。"
            if result.get("source") == "ai"
            else "已用本地规则解析，请确认后再应用。"
        )
    else:
        st.session_state.pending_adjustment = {
            "result": result,
            "old_request": deepcopy(st.session_state.plan["request"]),
            "text": text,
        }
        st.session_state.adjust_notice = "需要补充或确认信息后才能应用。"
    st.rerun()


def _apply_pending_adjustment(data: TravelData) -> None:
    pending = st.session_state.pending_adjustment
    if not pending:
        return
    result = pending["result"]
    old_request = pending["old_request"]
    new_request = merge_request(old_request, result)
    report = validate_request(new_request, data)
    if not report.ok:
        st.session_state.adjust_validation_error = report.to_dict()
        return
    change_log = []
    for field, value in (result.get("changes") or {}).items():
        change_log.append({"field": field, "value": value})
    adjustment = {
        "summary": result.get("summary", ""),
        "changes": result.get("changes", {}),
        "source": result.get("source", ""),
        "change_log": change_log,
    }
    old_plan = st.session_state.plan
    _do_generate(new_request, data, previous_plan=old_plan,
                 change_summary=result.get("summary", ""), adjustment=adjustment)


def _apply_tradeoff(action: dict, data: TravelData) -> None:
    req = deepcopy(st.session_state.request)
    typ = action.get("type")
    summary = ""
    if typ == "set_budget":
        req["budget"] = {"amount": action["amount"], "basis": action.get("basis", "total")}
        summary = f"提高预算到 ¥{action['amount']:,}"
    elif typ == "set_hotel":
        req["hotel_id"] = action["hotel_id"]
        summary = f"住宿改为{action.get('label', '更经济的档位')}"
    elif typ == "remove_must":
        req["must_visit"] = [p for p in req.get("must_visit", []) if p != action["poi_id"]]
        summary = f"移除必去「{_poi_name(data, action['poi_id'])}」"
    elif typ == "set_dining":
        req["dining_tier"] = action["tier"]
        summary = "餐饮改为简单实惠"
    elif typ == "remove_optional":
        req["avoid"] = list(dict.fromkeys([*(req.get("avoid") or []), action["poi_id"]]))
        summary = f"避开可选景点「{_poi_name(data, action['poi_id'])}」"
    elif typ == "shorten_trip":
        req["end_date"] = req["start_date"]
        req["day_start_times"] = {}
        summary = "缩短为一日行程"
    else:
        return
    _do_generate(req, data, previous_plan=st.session_state.plan,
                 change_summary=summary)


def _retry_last(data: TravelData) -> None:
    action = st.session_state.last_ai_action or {}
    if action.get("kind") == "parse_adjustment":
        _do_parse_adjustment(action.get("text", ""), data)
    elif action.get("kind") == "generate":
        _do_generate(
            action.get("request") or st.session_state.request, data,
            previous_plan=action.get("previous_plan"),
            change_summary=action.get("change_summary", ""),
            force_local=action.get("force_local", False),
            adjustment=action.get("adjustment"),
        )


# ---------------------------------------------------------------------------
# HTML 渲染组件
# ---------------------------------------------------------------------------


def _day_html(day: dict, data: TravelData) -> str:
    parts = [
        '<div class="day-card">',
        '<div class="day-head">',
        f'<span class="daynum">DAY {int(day.get("day_index", 1))}</span>',
        f'<h3>{esc(_cn_date(day.get("date", "")))}</h3>',
        f'<span class="date">{esc(day.get("start", ""))} – {esc(day.get("end", ""))}</span>',
        f'<span class="theme">{esc(day.get("theme", ""))}</span>',
        '</div>',
    ]
    if day.get("reason"):
        parts.append(f'<div class="day-reason">{esc(day["reason"])}</div>')
    parts.append('<div class="timeline">')
    for item in day.get("items") or []:
        if item.get("type") == "transit":
            mode = "🚕" if item.get("mode") == "taxi" else "🚇"
            purpose = item.get("purpose")
            label = {"arrival": "抵达接驳", "departure": "前往车站/机场",
                     "return": "返回住宿", "between": "前往下一站"}.get(purpose, "交通")
            fare = (item.get("fare") or {}).get("amount", 0)
            parts.append(
                '<div class="transit-row">'
                f'<span>{mode}</span><span>{esc(item.get("start"))}–{esc(item.get("end"))}</span>'
                f'<span class="arrow">→</span><span>{esc(item.get("from_name"))} 到 {esc(item.get("to_name"))}'
                f'</span><span class="arrow">·</span><span>{label}</span>'
                f'<span class="money">{int(item.get("minutes") or 0)} 分钟 · {money(fare)}</span>'
                '</div>'
            )
            continue
        if item.get("type") != "attraction":
            continue
        poi = data.attraction(str(item.get("poi_id"))) or {}
        pending = bool(poi.get("pending"))
        badge = _status_badge("pending" if pending else item.get("status", "estimated"))
        ticket = (item.get("ticket") or {}).get("amount")
        ticket_text = "免费" if float(ticket or 0) == 0 else money(ticket)
        opening = item.get("opening") or {}
        open_text = f'{opening.get("open", "—")}–{opening.get("close", "—")}'
        meta = (f'门票 {ticket_text} <span>·</span> 开放 {esc(open_text)} '
                f'<span>·</span> {badge}')
        if pending:
            meta += ' <span class="badge pending">有需确认项</span>'
        note = item.get("note")
        parts.append(
            '<div class="stop-row">'
            f'<div class="stop-time">{esc(item.get("start"))}<span>至 {esc(item.get("end"))}</span></div>'
            '<div class="stop-body">'
            f'<h4>{esc(item.get("name"))} {badge}</h4>'
            f'<p>{esc(poi.get("summary", ""))}</p>'
            f'<div class="stop-meta">{meta}</div>'
            + (f'<div class="stop-meta">{esc(note)}</div>' if note else "")
            + '</div></div>'
        )
    parts.append("</div>")
    if day.get("end"):
        parts.append(f'<div class="day-foot">当日结束约 {esc(day.get("end"))}。餐饮费用已按餐次估算，未锁定餐厅。</div>')
    parts.append("</div>")
    return "".join(parts)


def _lookup_point(data: TravelData, name: str) -> tuple[float, float] | None:
    if not name:
        return None
    for hotel in data.hotels.values():
        if hotel.get("name") == name:
            node = data.nodes.get(str(hotel.get("node_id")))
            if node:
                return float(node["lat"]), float(node["lon"])
    for attraction in data.attractions.values():
        if attraction.get("name") == name:
            coords = attraction.get("coordinates") or {}
            if coords:
                return float(coords["lat"]), float(coords["lon"])
    for node in data.nodes.values():
        if node.get("name") == name:
            return float(node["lat"]), float(node["lon"])
    return None


def _day_route_points(day: dict, data: TravelData) -> list[tuple[str, tuple[float, float]]]:
    points: list[tuple[str, tuple[float, float]]] = []
    for item in day.get("items") or []:
        if item.get("type") == "transit":
            names = [item.get("from_name"), item.get("to_name")]
        elif item.get("type") == "attraction":
            names = [item.get("name")]
        else:
            names = []
        for name in names:
            point = _lookup_point(data, str(name or ""))
            if not point:
                continue
            if not points or (round(points[-1][1][0], 5), round(points[-1][1][1], 5)) != (round(point[0], 5), round(point[1], 5)):
                points.append((str(name), point))
    hotel = data.hotels.get(str(day.get("hotel_id") or ""))
    if hotel:
        node = data.nodes.get(str(hotel.get("node_id")))
        if node:
            hp = (float(node["lat"]), float(node["lon"]))
            if points and (round(points[0][1][0], 5), round(points[0][1][1], 5)) != (round(hp[0], 5), round(hp[1], 5)):
                points.insert(0, (hotel["name"], hp))
            if points and (round(points[-1][1][0], 5), round(points[-1][1][1], 5)) != (round(hp[0], 5), round(hp[1], 5)):
                points.append((hotel["name"], hp))
    return points


def render_weather(plan: dict, data: TravelData) -> None:
    days = plan.get("days") or []
    dates = [str(day.get("date")) for day in days if day.get("date")]
    if not dates:
        return
    try:
        start = date.fromisoformat(dates[0])
        end = date.fromisoformat(dates[-1])
    except ValueError:
        return
    if not city_forecast_window_ok(start, end):
        st.caption("天气：当前日期超出 Open-Meteo 的预报范围，暂不显示天气预报。")
        return
    result = cached_forecast(tuple(sorted(set(dates))))
    if not result.get("ok"):
        st.caption(f"天气：{result.get('error', '暂时无法获取预报')}。这不影响行程校验。")
        return
    cards = []
    for day in days:
        w = (result.get("days") or {}).get(str(day.get("date")))
        if not w:
            continue
        high = "—" if w.get("high") is None else f"{w['high']:.0f}°"
        low = "—" if w.get("low") is None else f"{w['low']:.0f}°"
        rain = "—" if w.get("precipitation") is None else f"{w['precipitation']:.0f}%"
        cards.append(
            '<div class="weather-card">'
            f'<div class="weather-day">DAY {int(day.get("day_index", 1))}</div>'
            f'<div class="weather-icon">{w.get("icon", "🌡️")}</div>'
            f'<div class="weather-main">{esc(w.get("label", "天气未知"))}</div>'
            f'<div class="weather-meta">{low} / {high} · 降雨 {rain}</div>'
            '</div>'
        )
    if cards:
        st.markdown(f'<div class="weather-grid">{"".join(cards)}</div>', unsafe_allow_html=True)
        st.caption("天气来自 Open-Meteo，按大连市区坐标查询；预报会变化，出行前请再次核对。")
    rainy_days = [d for d in days if (result.get("days") or {}).get(str(d.get("date")), {}).get("rainy")]
    for day in rainy_days:
        outdoor = []
        indoor = []
        for item in day.get("items") or []:
            if item.get("type") != "attraction":
                continue
            poi = data.attraction(str(item.get("poi_id"))) or {}
            tags = set(poi.get("tags") or [])
            if tags & {"sea", "nature"} and "culture" not in tags:
                outdoor.append(poi.get("name", item.get("name")))
        for poi in data.attractions.values():
            tags = set(poi.get("tags") or [])
            if "culture" in tags and poi.get("name") not in [i.get("name") for i in day.get("items") or []]:
                indoor.append(poi.get("name"))
        message = f'<div class="weather-alert"><b>DAY {int(day.get("day_index", 1))} 可能有雨。</b>'
        if outdoor:
            message += " 户外安排：" + "、".join(esc(x) for x in outdoor) + "。"
        if indoor:
            message += " 可考虑室内备选：" + "、".join(esc(x) for x in indoor[:3]) + "。"
        message += "</div>"
        st.markdown(message, unsafe_allow_html=True)


def render_route_map(plan: dict, data: TravelData) -> None:
    colors = [
        [15, 107, 104], [228, 113, 87], [57, 103, 137], [179, 123, 60],
        [139, 107, 158], [70, 145, 92], [193, 105, 72],
    ]
    route_rows = []
    marker_rows = []
    all_points = []
    for idx, day in enumerate(plan.get("days") or []):
        points = _day_route_points(day, data)
        if len(points) < 2:
            continue
        color = colors[idx % len(colors)]
        route_rows.append({
            "day": int(day.get("day_index", idx + 1)),
            "path": [[p[1][1], p[1][0]] for p in points],
            "color": color,
        })
        all_points.extend([p[1] for p in points])
        for order, (name, (lat, lon)) in enumerate(points, 1):
            marker_rows.append({
                "day": int(day.get("day_index", idx + 1)),
                "order": order,
                "name": name,
                "lat": lat,
                "lon": lon,
                "color": color,
            })
    if not route_rows:
        st.info("这份方案没有足够的坐标点，暂时无法绘制路线地图。")
        return
    lats = [p[0] for p in all_points]
    lons = [p[1] for p in all_points]
    center_lat = (min(lats) + max(lats)) / 2
    center_lon = (min(lons) + max(lons)) / 2
    span = max(max(lats) - min(lats), (max(lons) - min(lons)) * 0.65)
    zoom = 12.2 if span < 0.05 else 11.3 if span < 0.13 else 10.2 if span < 0.3 else 9.2 if span < 0.7 else 8.4
    paths = pdk.Layer(
        "PathLayer", id="itinerary_paths", data=route_rows,
        get_path="path", get_color="color", get_width=5,
        width_units="'pixels'", width_min_pixels=3, width_max_pixels=7, opacity=0.82,
        pickable=False,
    )
    markers = pdk.Layer(
        "ScatterplotLayer", id="itinerary_stops", data=marker_rows,
        get_position=["lon", "lat"], get_radius=95,
        radius_min_pixels=6, radius_max_pixels=13,
        get_fill_color="color", get_line_color=[255, 255, 255],
        line_width_min_pixels=2, stroked=True, filled=True,
        pickable=True,
    )
    numbers = pdk.Layer(
        "TextLayer", id="itinerary_numbers", data=marker_rows,
        get_position=["lon", "lat"], get_text="order", get_size=11,
        get_color=[255, 255, 255], get_text_anchor="'middle'",
        get_alignment_baseline="'center'", billboard=True, pickable=False,
    )
    deck = pdk.Deck(
        layers=[paths, markers, numbers],
        initial_view_state=pdk.ViewState(
            latitude=center_lat, longitude=center_lon, zoom=zoom, pitch=0, bearing=0
        ),
        map_style=BASEMAP_STYLE, height=580,
        tooltip={
            "html": "<div style='font-family:Microsoft YaHei;font-size:12px;'>"
                    "<b>DAY {day} · {order}</b><br/>{name}</div>",
            "style": {"background": "#0F6B68", "color": "white", "border-radius": "8px"},
        },
    )
    st.pydeck_chart(deck, use_container_width=True, key="plan_route_map")
    legend = []
    for idx, day in enumerate(plan.get("days") or []):
        if not any(r["day"] == int(day.get("day_index", idx + 1)) for r in route_rows):
            continue
        color = colors[idx % len(colors)]
        legend.append(
            f'<span class="route-legend"><i style="background:rgb({color[0]},{color[1]},{color[2]})"></i>'
            f'DAY {int(day.get("day_index", idx + 1))} · {esc(day.get("theme", ""))}</span>'
        )
    st.markdown(f'<div class="route-legend-row">{"".join(legend)}</div>', unsafe_allow_html=True)
    st.caption("路线按方案中每天的到达顺序连接；点为景点/酒店/交通节点，数字为当天顺序。地图底图需联网。")


def render_daily(plan: dict, data: TravelData) -> None:
    render_weather(plan, data)
    st.caption("时间为 Python 按到达、开放、最后入场和交通耗时编译的结果；交通金额为教学估算。")
    for day in plan.get("days") or []:
        st.markdown(_day_html(day, data), unsafe_allow_html=True)


def render_metrics(plan: dict) -> None:
    costs = plan.get("costs") or {}
    validation = plan.get("validation") or {}
    remaining = float(costs.get("remaining", 0) or 0)
    status = validation.get("status", "fail")
    status_text = {"pass": "全部通过", "warn": "有提醒", "fail": "未通过"}.get(status, "—")
    st.markdown(
        f"""
<div class="metrics">
  <div class="metric"><div class="mini-label">纳入预算</div>
    <div class="num">{money(costs.get("included_total"))}</div>
    <div class="sub">上限 {money(costs.get("budget_total"))}</div></div>
  <div class="metric"><div class="mini-label">人均花费</div>
    <div class="num">{money(costs.get("per_person_included"))}</div>
    <div class="sub">仅统计勾选的费用类别</div></div>
  <div class="metric {('bad' if remaining < 0 else 'good')}">
    <div class="mini-label">预算余量</div>
    <div class="num">{money(remaining)}</div>
    <div class="sub">{esc(costs.get("scope_note", ""))}</div></div>
  <div class="metric {('bad' if status == 'fail' else ('warn' if status == 'warn' else 'good'))}">
    <div class="mini-label">约束检查</div>
    <div class="num">{status_text}</div>
    <div class="sub">{validation.get("error_count", 0)} 个错误 · {validation.get("warning_count", 0)} 个提醒</div></div>
</div>
""",
        unsafe_allow_html=True,
    )


def render_costs(plan: dict) -> None:
    costs = plan.get("costs") or {}
    lines = costs.get("lines") or []
    rows = []
    for line in lines:
        included = line.get("included")
        cls = "" if included else ' class="excluded"'
        status = line.get("status", "estimated")
        rows.append(
            f"<tr{cls}>"
            f'<td>{esc(CATEGORY_LABELS.get(line.get("category"), line.get("category")))}</td>'
            f'<td><b>{esc(line.get("label"))}</b><div class="formula">{esc(line.get("formula"))}</div></td>'
            f'<td>{esc(line.get("quantity"))}</td>'
            f'<td>{money(line.get("unit_amount"))}</td>'
            f'<td class="amount">{money(line.get("amount"))}</td>'
            f'<td>{"纳入" if included else "不计入"}</td>'
            f'<td>{_status_badge(status)}</td>'
            "</tr>"
        )
    rows.append(
        '<tr class="total"><td colspan="4">纳入预算合计</td>'
        f'<td class="amount">{money(costs.get("included_total"))}</td><td colspan="2">'
        f'上限 {money(costs.get("budget_total"))}</td></tr>'
    )
    if float(costs.get("excluded_total", 0) or 0) > 0:
        rows.append(
            '<tr class="excluded"><td colspan="4">未纳入预算的费用</td>'
            f'<td class="amount">{money(costs.get("excluded_total"))}</td>'
            '<td colspan="2">仍展示，避免漏看</td></tr>'
        )
    st.markdown(
        f'<div class="card soft" style="margin-bottom:12px;"><b>{esc(costs.get("scope_note", ""))}</b>'
        f'<div class="small-note" style="margin-top:4px;">{esc(costs.get("note", ""))}</div></div>',
        unsafe_allow_html=True,
    )
    categories = costs.get("categories") or []
    max_amount = max([float(c.get("amount", 0) or 0) for c in categories] or [1])
    bars = []
    for cat in categories:
        amount = float(cat.get("amount", 0) or 0)
        pct = max(2, round(amount / max_amount * 100)) if max_amount else 2
        included = cat.get("included", True)
        bars.append(
            '<div class="budget-bar-row">'
            f'<div class="budget-bar-label">{esc(cat.get("label", cat.get("id", "")))}</div>'
            f'<div class="budget-bar-track"><span style="width:{pct}%;'
            f'background:{"linear-gradient(90deg,#0f6b68,#2a9d8f)" if included else "#c9d6d1"}"></span></div>'
            f'<div class="budget-bar-amount">{money(amount)}</div></div>'
        )
    if bars:
        st.markdown(
            '<div class="card" style="margin-bottom:12px;"><div class="mini-label">费用构成</div>'
            f'<div class="budget-bars">{"".join(bars)}</div></div>',
            unsafe_allow_html=True,
        )
    st.markdown(
        '<div class="card"><table class="cost-table">'
        "<thead><tr><th>类别</th><th>费项与计价公式</th><th>数量</th><th>单价</th>"
        "<th style='text-align:right'>金额</th><th>预算</th><th>状态</th></tr></thead><tbody>"
        + "".join(rows)
        + "</tbody></table></div>",
        unsafe_allow_html=True,
    )
    st.caption("说明：只把用户勾选的费用类别计入“纳入预算合计”；未勾选类别仍展示。所有金额来自本地教学数据与 Python 复算。")
    with st.expander("计价单位说明"):
        st.markdown(
            """
- **per_person**：按人数乘；**per_group**：按团/车乘。
- **per_visit**：一次游览；**per_night**：每晚；**per_ride**：每段交通；**per_meal**：每餐。
- 住宿：房间数 = ceil(人数 ÷ 每间可住人数)，再乘晚数。
- 市内交通：逐段按人数或车次估算；`mixed` 会逐段选择更便宜的公共交通或打车。
- 城际交通：按出发地的往返人均费用乘人数。
"""
        )


def render_checks(plan: dict) -> None:
    validation = plan.get("validation") or {}
    checks = validation.get("checks") or []
    if checks:
        cards = []
        for check in checks:
            cards.append(
                '<div class="check-item"><div class="head">'
                f'<span class="name">{esc(check.get("label"))}</span>'
                f'{_status_badge(check.get("status"))}</div>'
                f'<div class="detail">{esc(check.get("detail"))}</div></div>'
            )
        st.markdown(f'<div class="check-grid">{"".join(cards)}</div>', unsafe_allow_html=True)
    issues = validation.get("issues") or []
    if issues:
        st.markdown("#### 检查明细")
        for issue in issues:
            cls = issue.get("level", "info")
            suggestion = issue.get("suggestion")
            st.markdown(
                f'<div class="issue {cls}"><b>{esc(issue.get("level_label"))}</b> · '
                f'{esc(issue.get("message"))}'
                + (f'<br><span class="small-note">建议：{esc(suggestion)}</span>' if suggestion else "")
                + "</div>",
                unsafe_allow_html=True,
            )
    unmet = validation.get("unmet") or []
    if unmet:
        st.markdown("#### 未满足条件")
        for item in unmet:
            st.markdown(
                f'<div class="issue error"><b>{esc(item.get("code", "unmet"))}</b> · '
                f'{esc(item.get("message"))}'
                + (f'<br><span class="small-note">{esc(item.get("detail", ""))}</span>'
                   if item.get("detail") else "")
                + "</div>",
                unsafe_allow_html=True,
            )
    with st.expander("查看原始校验数据"):
        st.json(validation)


def render_sources(plan: dict, data: TravelData) -> None:
    visited = list(dict.fromkeys(plan_stop_ids(plan)))
    rows = []
    for poi_id in visited:
        poi = data.attraction(poi_id)
        if not poi:
            continue
        source = data.source(str(poi.get("source_id"))) or {}
        link = (f'<a href="{esc(source.get("url"))}" target="_blank">'
                f'{esc(source.get("name", "—"))}</a>'
                if source.get("url") else esc(source.get("name", "—")))
        pending = "；".join(poi.get("pending") or []) or "—"
        rows.append(
            "<tr>"
            f'<td><b>{esc(poi.get("name"))}</b><div class="formula">{esc(poi.get("district", ""))}</div></td>'
            f"<td>{link}<div class=\"formula\">{esc(source.get('subject', ''))}</div></td>"
            f"<td>{esc(source.get('compiled_on', '—'))}</td>"
            f"<td>{esc(source.get('valid_until', data.catalog.get('valid_until', '—')))}</td>"
            f"<td>{_status_badge(poi.get('verification', 'estimated'))}</td>"
            f"<td>{esc(pending)}</td>"
            "</tr>"
        )
    st.markdown(
        '<div class="card"><table class="source-table">'
        "<thead><tr><th>景点</th><th>来源</th><th>整理日期</th><th>适用至</th><th>状态</th><th>待确认</th></tr></thead><tbody>"
        + ("".join(rows) or '<tr><td colspan="6">暂无景点来源。</td></tr>')
        + "</tbody></table></div>",
        unsafe_allow_html=True,
    )
    st.caption(
        f"数据集版本：{data.catalog.get('dataset_name')} · 整理日期 {data.catalog.get('as_of')} · "
        f"适用至 {data.catalog.get('valid_until')} · 价格与开放时间均为教学样例，不是实时数据。"
    )
    st.info(
        "“已核对”仅表示在所选教学样例数据内部一致；“估算”表示价格/耗时按样例或参数推算；"
        "“待确认”表示房态、预约、喷泉时段、临时闭馆等需要出行前向官方确认。"
    )
    with st.expander("生成与 AI 调用记录"):
        if plan.get("source") == "ai":
            st.write(f"调用方式：DeepSeek API · 模型 `{plan.get('model') or '—'}`")
            st.write(f"方案生成时间：{plan.get('created_at', '—')}")
            st.write(f"方案 ID：{plan.get('plan_id', '—')}")
            st.caption(
                "AI 返回的是景点 id、按天顺序、主题与理由；本页展示的具体时刻、费用、"
                "开放时间与交通衔接均由 Python 根据 data/*.json 计算，AI 返回值未直接进入预算结论。"
            )
        else:
            st.write("调用方式：本地示例规划（未调用 AI）")
            st.write(f"方案生成时间：{plan.get('created_at', '—')}")
            st.caption("本地示例用于在没有 API Key 或 AI 不可用时仍能演示完整流程，不会冒充 AI 结果。")


def render_pending(plan: dict) -> None:
    pending = plan.get("pending") or []
    assumptions = plan.get("assumptions") or []
    if pending:
        st.markdown("#### 尚需确认的信息")
        for item in pending:
            st.markdown(f'<div class="issue warning">{esc(item)}</div>', unsafe_allow_html=True)
    if assumptions:
        st.markdown("#### 方案假设")
        for item in assumptions:
            st.markdown(f'<div class="issue info">{esc(item)}</div>', unsafe_allow_html=True)
    st.caption("这些信息不会被“校验通过”自动消除；请在出行前通过官方渠道确认。")


def render_infeasible(result: dict, data: TravelData, plan: dict | None = None) -> None:
    st.markdown(
        f'<div class="card bad"><div class="mini-label">未满足条件</div>'
        f'<h3 style="margin:6px 0 4px;">没有找到满足全部要求的方案</h3>'
        f'<p style="margin:0;font-size:.85rem;">{esc(result.get("reason", "请调整条件后重试。"))}</p></div>',
        unsafe_allow_html=True,
    )
    unmet = result.get("unmet") or []
    if unmet:
        st.markdown("#### 具体卡在哪里")
        for item in unmet:
            if isinstance(item, str):
                st.markdown(f'<div class="issue error">{esc(item)}</div>', unsafe_allow_html=True)
            else:
                st.markdown(
                    f'<div class="issue error"><b>{esc(item.get("message", ""))}</b>'
                    + (f'<br><span class="small-note">建议：{esc(item.get("suggestion", ""))}</span>'
                       if item.get("suggestion") else "")
                    + "</div>",
                    unsafe_allow_html=True,
                )
    minimum = result.get("minimum") or {}
    if minimum.get("amount"):
        st.markdown(
            f'<div class="card soft"><b>预算下界：{money(minimum.get("amount"))}</b>'
            f'<div class="small-note" style="margin-top:5px;">{esc(minimum.get("note", ""))}'
            f' 其中：' + "；".join(
                f'{esc(c.get("label"))} {money(c.get("amount"))}'
                for c in minimum.get("components", [])
            ) + "</div></div>",
            unsafe_allow_html=True,
        )
    options = make_tradeoffs(
        st.session_state.request, data, plan, {"costs": (plan or {}).get("costs")}
    ) if plan else _infeasible_tradeoffs(result, data)
    if options:
        st.markdown("#### 可以选择一种取舍")
        for idx, option in enumerate(options):
            st.markdown(
                f'<div class="tradeoff"><b>{esc(option.get("label"))}</b>'
                f'<p>{esc(option.get("description"))}</p></div>',
                unsafe_allow_html=True,
            )
            if option.get("action", {}).get("type") != "none":
                if st.button(f"应用：{option['label']}", key=f"tradeoff_{idx}_{option['id']}"):
                    _apply_tradeoff(option["action"], data)
    if result.get("suggestions"):
        with st.expander("其他可尝试的方向"):
            for suggestion in result["suggestions"]:
                st.write("·", suggestion)


def _infeasible_tradeoffs(result: dict, data: TravelData) -> list[dict]:
    options = []
    minimum = result.get("minimum") or {}
    if minimum.get("amount"):
        amount = float(minimum.get("suggested_budget", minimum["amount"]))
        basis = str(minimum.get("budget_basis") or "total")
        travelers = max(1, int(minimum.get("travelers", 1)))
        if basis == "per_person":
            amount = math.ceil(amount / travelers / 10) * 10
            label = f"把人均预算提高到 ¥{amount:,}"
        else:
            label = f"把全团预算提高到 ¥{amount:,}"
        options.append({
            "id": "raise_min",
            "label": label,
            "description": minimum.get("note", ""),
            "action": {"type": "set_budget", "amount": amount, "basis": basis},
        })
    for item in result.get("unmet") or []:
        if isinstance(item, dict) and item.get("code") == "budget_below_minimum":
            pass
    must = list(st.session_state.request.get("must_visit") or [])
    if must:
        poi = data.attraction(must[0])
        if poi:
            options.append({
                "id": "remove_must",
                "label": f"移除必去「{poi['name']}」再试",
                "description": "这会改变硬性要求；应用前请确认你愿意放弃它。",
                "action": {"type": "remove_must", "poi_id": poi["id"]},
            })
    return options


# ---------------------------------------------------------------------------
# 页面：填写需求
# ---------------------------------------------------------------------------


def _map_selected_hotel_id(event: Any, valid_ids: set[str]) -> str | None:
    """兼容 Streamlit PydeckState / dict 两种返回形态。"""
    if not event:
        return None
    selection = getattr(event, "selection", None)
    if selection is None and isinstance(event, dict):
        selection = event.get("selection")
    objects = getattr(selection, "objects", None)
    if objects is None and isinstance(selection, dict):
        objects = selection.get("objects")
    if isinstance(objects, dict):
        flattened = []
        for value in objects.values():
            if isinstance(value, list):
                flattened.extend(value)
        objects = flattened
    for item in objects or []:
        if isinstance(item, dict) and item.get("hotel_id") in valid_ids:
            return str(item["hotel_id"])
    return None


def _hotel_map_rows(data: TravelData, hotels: list[dict]) -> list[dict]:
    rows = []
    for hotel in hotels:
        node = data.nodes.get(str(hotel.get("node_id")))
        if not node:
            continue
        price = float((hotel.get("price") or {}).get("amount", 0))
        level = str(hotel.get("level", "economy"))
        short = HOTEL_LEVEL_SHORT.get(level, hotel.get("level_label", "住宿"))
        rows.append({
            "hotel_id": hotel["id"],
            "name": hotel["name"],
            "district": hotel.get("district", ""),
            "area": hotel.get("area", ""),
            "lat": float(node["lat"]),
            "lon": float(node["lon"]),
            "label_lat": float(node["lat"]) + 0.0025,
            "price": price,
            "price_label": f"¥{price:,.0f}/晚",
            "tier_label": hotel.get("level_label", short),
            "label": f"CNY {price:,.0f}",
            "rating": hotel.get("rating", 0),
            "color": HOTEL_LEVEL_COLORS.get(level, [15, 107, 104]),
        })
    return rows


def _attraction_map_rows(data: TravelData) -> list[dict]:
    rows = []
    for order, attraction in enumerate(data.attractions.values(), 1):
        coords = attraction.get("coordinates") or {}
        if not coords:
            continue
        lat = float(coords.get("lat", 0))
        lon = float(coords.get("lon", 0))
        tags = set(attraction.get("tags") or [])
        if "culture" in tags or "history" in tags:
            color = [176, 103, 61]
        elif "nature" in tags:
            color = [70, 145, 92]
        elif "sea" in tags:
            color = [53, 132, 180]
        elif "family" in tags:
            color = [224, 142, 61]
        else:
            color = [190, 64, 48]
        rows.append({
            "name": attraction.get("name", ""),
            "district": attraction.get("district", ""),
            "area": attraction.get("name", ""),
            "order": order,
            "lat": lat,
            "lon": lon,
            "label_lat": lat - 0.0022,
            "label": str(order),
            "color": color,
            "tier_label": "候选景点",
            "price_label": "景点",
        })
    return rows


def _live_images(urls: list[str], name: str) -> None:
    if not urls:
        st.info("该酒店没有返回图片。")
        return
    cols = st.columns(min(3, len(urls)))
    for i, url in enumerate(urls[:3]):
        with cols[i % len(cols)]:
            st.markdown(
                f'<img src="{esc(url)}" alt="{esc(name)}" loading="lazy" '
                f'referrerpolicy="no-referrer" style="width:100%;height:180px;'
                f'object-fit:cover;border-radius:12px;border:1px solid #e1e9e5;" />',
                unsafe_allow_html=True,
            )
    st.caption("图片来自 Google Hotels / 原酒店或图片提供方，版权归来源所有；仅用于展示搜索结果。")


def page_live_hotels(data: TravelData) -> None:
    _hero(compact=True)
    c1, c2 = st.columns([1, 3])
    with c1:
        if st.button("返回教学样例", key="live_back", use_container_width=True):
            st.session_state.live_hotel_mode = False
            st.rerun()
    with c2:
        st.caption("Google Hotels 实时搜索 · 真实酒店名称、房价与图片 · 需要 SerpApi Key")

    _section("实时酒店", "Google Hotels via SerpApi · 价格随日期、房型和库存变化")
    st.info(
        f"当前 {len(data.hotels)} 家教学样例是虚构酒店，不能给它们配真实价格或真实照片。"
        "本页单独查询真实酒店，选中后会把该酒店作为当前住宿交给 Python 费用校验。"
    )
    api_key = _secret_setting("SERPAPI_KEY", os.getenv("SERPAPI_KEY", ""))
    if not api_key:
        st.markdown("在 `.streamlit/secrets.toml` 中添加 `SERPAPI_KEY`，或临时输入：")
        manual_key = st.text_input(
            "临时 SerpApi Key（只保存在当前会话）", type="password",
            key="serpapi_key_input",
        ).strip()
        st.caption("SerpApi 是第三方搜索 API；Google Hotels 的报价可能为税前价，图片版权归原酒店/来源。")
        st.link_button("打开 SerpApi 注册页", "https://serpapi.com/users/sign_up")
        api_key = manual_key
    if not api_key:
        st.info("配置 Key 后，本页会查询真实酒店的价格、评分和图片；当前教学样例不会被冒充成实时数据。")
        return

    request = st.session_state.request
    try:
        start = date.fromisoformat(str(request.get("start_date")))
    except (TypeError, ValueError):
        start = date.today() + timedelta(days=1)
    try:
        end = date.fromisoformat(str(request.get("end_date")))
    except (TypeError, ValueError):
        end = start + timedelta(days=1)
    today = date.today()
    if start < today:
        start = today
    if end <= start:
        end = start + timedelta(days=1)
    adults = max(1, min(int(request.get("travelers", 2) or 2), 8))
    districts = list(dict.fromkeys(h.get("district", "其他") for h in data.hotels.values()))
    current = data.hotels.get(str(request.get("hotel_id")))
    default_district = current.get("district") if current else "中山区"
    if default_district not in districts:
        default_district = districts[0]

    c1, c2, c3, c4 = st.columns([1.5, 1, 1, 0.8])
    with c1:
        live_district = st.selectbox("行政区", districts,
                                     index=districts.index(default_district))
    with c2:
        live_start = st.date_input("入住", value=start, min_value=today)
    with c3:
        live_end = st.date_input("退房", value=max(end, live_start + timedelta(days=1)),
                                 min_value=live_start + timedelta(days=1))
    with c4:
        live_adults = st.number_input("成人", min_value=1, max_value=8, value=adults)
    if live_end <= live_start:
        live_end = live_start + timedelta(days=1)

    if st.button("查询实时房价与图片", type="primary", key="live_search_btn"):
        try:
            with st.spinner("正在查询 Google Hotels…"):
                results = cached_live_hotel_search(
                    api_key, live_district, live_start.isoformat(),
                    live_end.isoformat(), int(live_adults),
                )
        except LiveHotelError as exc:
            st.session_state.live_hotel_error = str(exc)
            st.session_state.live_hotel_results = []
            st.error(str(exc))
        else:
            st.session_state.live_hotel_error = ""
            if not results:
                st.session_state.live_hotel_results = []
                st.warning("没有查到符合条件的酒店，请换一个行政区或日期。")
            else:
                for hotel in results:
                    data.hotels[hotel["id"]] = hotel
                    coords = hotel.get("node_coordinates") or {}
                    data.nodes[hotel["node_id"]] = {
                        "name": hotel["name"],
                        "lat": coords.get("lat"),
                        "lon": coords.get("lon"),
                    }
                st.session_state.live_hotel_results = results
                st.session_state.live_hotel_id = results[0]["id"]
                st.toast(f"查到 {len(results)} 家实时酒店")
                st.rerun()

    if st.session_state.live_hotel_error:
        st.error(st.session_state.live_hotel_error)
    results = st.session_state.live_hotel_results
    if not results:
        st.caption("点击“查询实时房价与图片”开始；查询结果会缓存 10 分钟，避免重复消耗 API 配额。")
        return

    rows = _hotel_map_rows(data, results)
    if not rows:
        st.error("实时结果缺少坐标，暂时无法显示地图。")
        return
    c1, c2 = st.columns([1, 1])
    with c1:
        show_labels = st.toggle("显示价格标签", value=True, key="live_labels")
    with c2:
        show_attractions = st.toggle("显示候选景点", value=True, key="live_attractions")

    current_id = st.session_state.get("live_hotel_id") or rows[0]["hotel_id"]
    if current_id not in {r["hotel_id"] for r in rows}:
        current_id = rows[0]["hotel_id"]

    attraction_rows = _attraction_map_rows(data) if show_attractions else []
    hotel_layer = pdk.Layer(
        "ScatterplotLayer", id="live_hotels", data=rows,
        get_position=["lon", "lat"], get_radius=130,
        radius_min_pixels=6, radius_max_pixels=18,
        get_fill_color="color", get_line_color=[255, 255, 255],
        line_width_min_pixels=2, stroked=True, filled=True,
        pickable=True, auto_highlight=True,
    )
    attraction_layer = pdk.Layer(
        "ScatterplotLayer", id="live_attractions", data=attraction_rows,
        get_position=["lon", "lat"], get_radius=90,
        radius_min_pixels=4, radius_max_pixels=10,
        get_fill_color="color", get_line_color=[255, 255, 255],
        line_width_min_pixels=1, stroked=True, filled=True, pickable=False,
    )
    label_layer = pdk.Layer(
        "TextLayer", id="live_labels", data=rows,
        get_position=["lon", "label_lat"], get_text="label",
        get_size=10.5, get_color=[23, 51, 58],
        get_text_anchor="'middle'", get_alignment_baseline="'bottom'",
        billboard=True, pickable=False,
    )
    lats = [r["lat"] for r in rows]
    lons = [r["lon"] for r in rows]
    center_lat = (min(lats) + max(lats)) / 2
    center_lon = (min(lons) + max(lons)) / 2
    span = max(max(lats) - min(lats), (max(lons) - min(lons)) * 0.65)
    zoom = 12.0 if span < 0.06 else 11.0 if span < 0.16 else 10.0 if span < 0.35 else 9.0 if span < 0.75 else 8.3
    layers = [hotel_layer, attraction_layer]
    if show_labels:
        layers.append(label_layer)
    deck = pdk.Deck(
        layers=layers,
        initial_view_state=pdk.ViewState(latitude=center_lat, longitude=center_lon,
                                         zoom=zoom, pitch=0, bearing=0),
        map_style=BASEMAP_STYLE, height=620,
        tooltip={
            "html": "<div style='font-family:Microsoft YaHei;font-size:12px;'>"
                    "<b>{name}</b><br/>{district} · {tier_label}<br/>"
                    "<span style='font-size:14px;font-weight:700'>{price_label}</span></div>",
            "style": {"background": "#0F6B68", "color": "white", "border-radius": "8px"},
        },
    )
    event = st.pydeck_chart(deck, use_container_width=True, on_select="rerun",
                            selection_mode="single-object", key="live_hotel_map")
    selected_id = _map_selected_hotel_id(event, {r["hotel_id"] for r in rows})
    if selected_id:
        st.session_state.live_hotel_id = selected_id
        current_id = selected_id
    selected = data.hotels.get(str(current_id))
    if not selected:
        return

    with st.container(key="live_detail"):
        st.markdown('<div class="card-anchor"></div>', unsafe_allow_html=True)
        st.caption("价格来自 Google Hotels（SerpApi），可能为税前价；图片为来源图片，版权归原酒店/来源。点击标记查看详情。")
        c1, c2 = st.columns([1.65, 1])
        with c1:
            st.markdown(f"### {esc(selected['name'])}")
            st.caption(f"{esc(selected.get('district', ''))} · {esc(selected.get('area', ''))} · "
                       f"{esc(selected.get('level_label', '实时酒店'))}")
            if selected.get("google_hotels_link"):
                st.link_button("在 Google Hotels 查看", selected["google_hotels_link"])
            if selected.get("description"):
                st.write(selected["description"])
            st.write("**设施**：" + "  ·  ".join(esc(x) for x in selected.get("facilities", [])[:12]))
        with c2:
            st.metric("实时每晚价格", money(selected["price"]["amount"]))
            st.caption(f"查询于 {selected.get('price_checked_at', '—')} · CNY")
            st.metric("Google 评分", f"{selected.get('rating') or '—'} / 5")
            st.caption(f"{selected.get('review_count', 0)} 条 Google 评价")
            is_current = st.session_state.request.get("hotel_id") == selected["id"]
            if st.button("当前已选择" if is_current else "使用这家酒店",
                         key=f"use_live_{selected['id']}", type="primary",
                         use_container_width=True, disabled=is_current):
                req = deepcopy(st.session_state.request)
                req["hotel_id"] = selected["id"]
                req["start_date"] = live_start.isoformat()
                req["end_date"] = live_end.isoformat()
                st.session_state.request = req
                st.session_state.live_hotel_mode = False
                st.session_state.show_hotel_map = False
                st.session_state.form_nonce += 1
                st.toast(f"已选择实时酒店：{selected['name']}")
                st.rerun()
        st.markdown("#### 真实图片")
        _live_images(selected.get("image_urls") or [], selected["name"])
        st.caption("房价、房态、税费、早餐与取消政策以 Google Hotels 指向的预订页为准；本应用不代订。")


def page_hotel_map(data: TravelData) -> None:
    if st.session_state.get("live_hotel_mode"):
        page_live_hotels(data)
        return
    _hero(compact=True)
    c1, c2 = st.columns([1, 3])
    with c1:
        if st.button("返回填写需求", key="map_back", use_container_width=True):
            st.session_state.show_hotel_map = False
            st.rerun()
    with c2:
        cc1, cc2 = st.columns([2, 1])
        with cc1:
            st.caption("点击地图上的酒店标记，查看价格、档次、设施图片与教学样例评价。")
        with cc2:
            if st.button("实时酒店（Google Hotels）", key="open_live_hotels",
                         use_container_width=True):
                st.session_state.live_hotel_mode = True
                st.session_state.live_hotel_error = ""
                st.rerun()

    _section("地图选酒店", "大连市 10 个行政区教学样例 · 地图底图需要网络")
    level_labels = {}
    for hotel in data.hotels.values():
        level_labels.setdefault(hotel.get("level"), hotel.get("level_label", ""))
    level_chips = " ".join(
        f'<span style="display:inline-block;margin:2px 6px 2px 0;padding:3px 8px;'
        f'border-radius:999px;background:#f2f7f4;color:#203b3f;font-size:12px;">'
        f'<span style="display:inline-block;width:8px;height:8px;border-radius:50%;'
        f'margin-right:4px;background:rgb({",".join(map(str, HOTEL_LEVEL_COLORS.get(level, [100,100,100])))})"></span>'
        f'{esc(label)}</span>'
        for level, label in level_labels.items()
    )
    st.markdown(
        f'<div style="margin:4px 0 10px;">{level_chips} '
        f'<span style="font-size:12px;color:#61777b;">｜ 景点：'
        f'<b style="color:#3584b4;">蓝</b> 海景 · '
        f'<b style="color:#46915c;">绿</b> 自然 · '
        f'<b style="color:#b0673d;">棕</b> 人文 · '
        f'<b style="color:#e08e3d;">橙</b> 亲子</span></div>',
        unsafe_allow_html=True,
    )
    all_hotels = list(data.hotels.values())
    search = st.text_input(
        "搜索酒店、区域或设施",
        placeholder="例如：星海、亲子、海景、旅顺、温泉",
        key="map_search",
    ).strip()
    attraction_names = {a["id"]: a["name"] for a in data.attractions.values()}
    focus_poi = st.selectbox(
        "按景点找酒店（可选）",
        options=[None] + list(attraction_names),
        format_func=lambda pid: "不指定景点" if not pid else attraction_names[pid],
        key="map_focus_poi",
        help="选择景点后，只显示该景点附近有标记的住宿样例。",
    )
    districts = list(dict.fromkeys(h.get("district", "其他") for h in all_hotels))
    levels = list(dict.fromkeys(h.get("level_label", "住宿") for h in all_hotels))
    prices = [float(h["price"]["amount"]) for h in all_hotels]

    c1, c2, c3 = st.columns([2.1, 2.1, 2.1])
    with c1:
        chosen_districts = st.multiselect(
            "行政区", options=districts, default=districts, key="map_districts"
        )
    with c2:
        chosen_levels = st.multiselect(
            "档次", options=levels, default=levels, key="map_levels"
        )
    with c3:
        max_price = st.slider(
            "每晚最高价", min_value=int(min(prices)), max_value=int(max(prices)),
            value=int(max(prices)), step=20, key="map_max_price",
        )
    show_labels = st.toggle("地图上显示价格标签", value=False, key="map_labels")
    show_attractions = st.toggle("显示候选景点", value=True, key="map_attractions")

    filtered = [
        h for h in all_hotels
        if h.get("district", "其他") in chosen_districts
        and h.get("level_label", "住宿") in chosen_levels
        and float(h["price"]["amount"]) <= max_price
        and (not focus_poi or h.get("nearby_poi_id") == focus_poi)
        and (not search or any(search in str(h.get(k, "")) for k in
                               ("name", "district", "area", "level_label", "description", "nearby_poi_name"))
             or any(search in str(x) for x in h.get("facilities", [])))
    ]
    if not filtered:
        st.warning("当前筛选条件下没有住宿，请放宽搜索、行政区、档次或价格。")
        return
    if focus_poi:
        st.caption(f"已按景点筛选：{attraction_names[focus_poi]}附近 · 当前显示 {len(filtered)} 家住宿。")
    else:
        st.caption(f"当前显示 {len(filtered)} 家住宿，覆盖 {len({h.get('district') for h in filtered})} 个行政区。")

    list_ids = [h["id"] for h in filtered]
    current_for_list = st.session_state.get("map_hotel_id") or st.session_state.request.get("hotel_id")
    if current_for_list not in list_ids:
        current_for_list = list_ids[0]
    with st.form("map_pick_form"):
        c1, c2 = st.columns([4.0, 1.15])
        with c1:
            picked_id = st.selectbox(
                "也可以从列表选择酒店",
                options=list_ids,
                index=list_ids.index(current_for_list),
                format_func=lambda x: f"{data.hotels[x].get('district', '')} · "
                                      f"{data.hotels[x]['name']} · "
                                      f"{data.hotels[x].get('level_label', '')} · "
                                      f"¥{data.hotels[x]['price']['amount']:,.0f}/晚",
                help="地图标记不方便点击时，可以用这个列表选定酒店。",
            )
        with c2:
            st.markdown('<div style="height: 1.72rem;"></div>', unsafe_allow_html=True)
            if st.form_submit_button("查看这家酒店", use_container_width=True):
                st.session_state.map_hotel_id = picked_id
                st.rerun()

    rows = _hotel_map_rows(data, filtered)
    if not rows:
        st.error("酒店缺少地图坐标，暂时无法显示地图。")
        return

    current_id = st.session_state.get("map_hotel_id") or st.session_state.request.get("hotel_id")
    if current_id not in {r["hotel_id"] for r in rows}:
        current_id = rows[0]["hotel_id"]
        st.session_state.map_hotel_id = current_id

    attraction_rows = _attraction_map_rows(data) if show_attractions else []

    scatter = pdk.Layer(
        "ScatterplotLayer",
        id="hotels",
        data=rows,
        get_position=["lon", "lat"],
        get_radius=130,
        radius_min_pixels=6,
        radius_max_pixels=18,
        get_fill_color="color",
        get_line_color=[255, 255, 255],
        line_width_min_pixels=2,
        stroked=True,
        filled=True,
        pickable=True,
        auto_highlight=True,
    )
    attraction_halo = pdk.Layer(
        "ScatterplotLayer",
        id="attraction_halo",
        data=attraction_rows,
        get_position=["lon", "lat"],
        get_radius=320,
        radius_min_pixels=12,
        radius_max_pixels=28,
        get_fill_color=[255, 255, 255, 42],
        get_line_color=[228, 113, 87, 235],
        line_width_min_pixels=3,
        stroked=True,
        filled=True,
        pickable=False,
    )
    attraction_layer = pdk.Layer(
        "ScatterplotLayer",
        id="attractions",
        data=attraction_rows,
        get_position=["lon", "lat"],
        get_radius=210,
        radius_min_pixels=9,
        radius_max_pixels=21,
        get_fill_color="color",
        get_line_color=[255, 255, 255],
        line_width_min_pixels=3,
        stroked=True,
        filled=True,
        pickable=True,
    )
    attraction_numbers = pdk.Layer(
        "TextLayer",
        id="attraction_numbers",
        data=attraction_rows,
        get_position=["lon", "lat"],
        get_text="order",
        get_size=15,
        get_color=[255, 255, 255],
        get_text_anchor="'middle'",
        get_alignment_baseline="'center'",
        billboard=True,
        pickable=False,
    )
    labels = pdk.Layer(
        "TextLayer",
        id="hotel_labels",
        data=rows,
        get_position=["lon", "label_lat"],
        get_text="label",
        get_size=10.5,
        get_color=[23, 51, 58],
        get_text_anchor="'middle'",
        get_alignment_baseline="'bottom'",
        billboard=True,
        pickable=False,
    )
    lats = [r["lat"] for r in rows]
    lons = [r["lon"] for r in rows]
    center_lat = (min(lats) + max(lats)) / 2
    center_lon = (min(lons) + max(lons)) / 2
    span = max(max(lats) - min(lats), (max(lons) - min(lons)) * 0.65)
    if span < 0.06:
        zoom = 12.0
    elif span < 0.16:
        zoom = 11.0
    elif span < 0.35:
        zoom = 10.0
    elif span < 0.75:
        zoom = 9.0
    elif span < 1.3:
        zoom = 8.3
    else:
        zoom = 7.7

    map_layers = [scatter]
    if show_attractions:
        map_layers.extend([attraction_halo, attraction_layer, attraction_numbers])
    if show_labels:
        map_layers.append(labels)
    deck = pdk.Deck(
        layers=map_layers,
        initial_view_state=pdk.ViewState(
            latitude=center_lat, longitude=center_lon, zoom=zoom, pitch=0, bearing=0
        ),
        map_style=BASEMAP_STYLE,
        height=620,
        tooltip={
            "html": "<div style='font-family:Microsoft YaHei;font-size:12px;'>"
                    "<b>{name}</b><br/>{district} · {area} · {tier_label}<br/>"
                    "<span style='font-size:14px;font-weight:700'>{price_label}</span></div>",
            "style": {"background": "#0F6B68", "color": "white", "border-radius": "8px"},
        },
    )
    event = st.pydeck_chart(
        deck,
        use_container_width=True,
        on_select="rerun",
        selection_mode="single-object",
        key="hotel_map",
    )
    selected_id = _map_selected_hotel_id(event, {r["hotel_id"] for r in rows})
    if selected_id:
        st.session_state.map_hotel_id = selected_id
        current_id = selected_id

    if show_attractions and attraction_rows:
        chips = "".join(
            '<span class="attraction-chip">'
            f'<b>{int(item["order"])}</b>{esc(item["name"])}</span>'
            for item in attraction_rows
        )
        st.markdown(
            f'<div class="attraction-legend"><span class="legend-label">景点位置</span>{chips}</div>'
            '<div class="small-note" style="margin-top:2px;">'
            '地图上珊瑚色描边、带编号的大圆点为景点；编号对应上方图例，选择“按景点找酒店”可直接看附近住宿。</div>',
            unsafe_allow_html=True,
        )

    selected = data.hotels.get(str(current_id))
    if not selected:
        return

    with st.container(key="map_detail"):
        st.markdown('<div class="card-anchor"></div>', unsafe_allow_html=True)
        st.caption(f"彩色圆点为酒店，彩色点为候选景点（蓝=海景、绿=自然、棕=人文、橙=亲子）；点击酒店标记查看详情。当前 {len(all_hotels)} 家酒店，默认隐藏价格标签，打开上方开关可显示。底图为 OpenFreeMap Bright 彩色路网/POI 地图。")
        c1, c2 = st.columns([1.65, 1])
        with c1:
            st.markdown(f"### {esc(selected['name'])}")
            st.caption(
                f"{esc(selected.get('district', ''))} · {esc(selected.get('area', ''))} · "
                f"{esc(selected.get('level_label', ''))} · {esc(selected.get('location_note', ''))}"
            )
            if selected.get("district") in REMOTE_DISTRICTS:
                st.warning("该住宿位于远郊或县市。当前景点数据集中在市区，生成行程时会按实际交通时间判断，可能出现时间不可行。")
            st.write(selected.get("description", ""))
            st.write("**设施**：" + "  ·  ".join(esc(x) for x in selected.get("facilities", [])))
        with c2:
            st.metric("每晚价格", money(selected["price"]["amount"]))
            st.metric("教学样例评分", f"{selected.get('rating', '—')} / 5")
            st.caption(f"{selected.get('review_count', 0)} 条虚拟教学评价")
            is_current = st.session_state.request.get("hotel_id") == selected["id"]
            if st.button("当前已选择" if is_current else "使用这家酒店",
                         key=f"use_hotel_{selected['id']}", type="primary",
                         use_container_width=True, disabled=is_current):
                req = deepcopy(st.session_state.request)
                req["hotel_id"] = selected["id"]
                st.session_state.request = req
                st.session_state.map_hotel_id = selected["id"]
                st.session_state.show_hotel_map = False
                st.session_state.form_nonce += 1
                st.toast(f"已选择：{selected['name']}")
                st.rerun()

        st.markdown("#### 设施图片")
        image_keys = selected.get("image_keys") or ["room", "lobby", "restaurant"]
        img_cols = st.columns(min(3, len(image_keys)))
        for i, key in enumerate(image_keys[:3]):
            path = HOTEL_IMAGES / f"{key}.png"
            with img_cols[i % len(img_cols)]:
                if path.exists():
                    st.image(str(path), caption=f"{HOTEL_IMAGE_LABELS.get(key, key)} · 教学示意", use_container_width=True)
                else:
                    st.info(f"{HOTEL_IMAGE_LABELS.get(key, key)}图片缺失")
        st.caption("图片为课程教学示意图，不是酒店真实照片；评价为虚拟教学评价，不代表真实住客反馈。")

        st.markdown("#### 评价")
        for review in selected.get("reviews", []):
            st.markdown(
                f"**{esc(review.get('author', '住客'))}**　"
                f"{esc(review.get('score', '—'))} / 5　"
                f"<span class='small-note'>{esc(review.get('date', ''))}</span><br/>"
                f"{esc(review.get('text', ''))}",
                unsafe_allow_html=True,
            )
        st.caption("住宿价格、房态、设施与评价均为教学样例，预订前必须向酒店官方确认。")


def _attraction_picker_options(data: TravelData) -> list[dict]:
    media = load_attraction_media()
    tag_labels = {t["id"]: t["label"] for t in data.catalog.get("preference_tags", [])}
    rows = []
    for attraction in data.attractions.values():
        m = media.get(str(attraction.get("id"))) or {}
        ticket = (attraction.get("ticket") or {}).get("amount", 0)
        visit = attraction.get("visit") or {}
        opening = attraction.get("opening") or {}
        pending = "；".join(str(x) for x in (attraction.get("pending") or []))
        images = []
        for img in (m.get("images") or []):
            item = dict(img)
            if item.get("is_exact") is False:
                item["credit"] = f"{attraction.get('name', '')}所在区域资料图，Wikimedia Commons"
            else:
                item["credit"] = f"{attraction.get('name', '')}实景，Wikimedia Commons"
            images.append(item)
        rows.append({
            "id": str(attraction.get("id")),
            "name": attraction.get("name", ""),
            "district": attraction.get("district", ""),
            "summary": attraction.get("summary", ""),
            "tags": [tag_labels.get(t, t) for t in (attraction.get("tags") or [])],
            "ticket_label": "免费" if float(ticket or 0) == 0 else money(ticket),
            "visit_label": f"{int(visit.get('recommended_minutes', 0) or 0)} 分钟",
            "last_entry": opening.get("last_entry") or "以景区公告为准",
            "pending": pending,
            "images": images,
        })
    return rows


def _attraction_picker(options: list[dict], default: list[str], label: str, key: str) -> list[str]:
    state_key = f"{key}_selection"
    current = st.session_state.get(state_key)
    if not isinstance(current, list):
        current = list(default)
    result = ATTRACTION_PICKER(
        options=options, selected=list(current), label=label,
        key=key, default=list(current),
    )
    if result is None:
        result = current
    valid = {o["id"] for o in options}
    selected = [str(x) for x in result if str(x) in valid] if isinstance(result, list) else list(current)
    st.session_state[state_key] = selected
    return selected


@st.dialog("景点详情")
def _attraction_detail_dialog(attraction: dict, data: TravelData) -> None:
    if not attraction:
        st.warning("没有找到这个景点的资料。")
        return
    media = load_attraction_media().get(str(attraction.get("id")), {})
    c1, c2 = st.columns([1.15, 1])
    with c1:
        local_image = ATTRACTION_IMAGES / f"{attraction.get('id')}.jpg"
        if local_image.exists():
            st.image(str(local_image), use_container_width=True)
        elif media.get("image_url"):
            st.markdown(
                f'<img src="{esc(media["image_url"])}" alt="{esc(attraction.get("name", ""))}" '
                f'style="width:100%;max-height:310px;object-fit:cover;border-radius:16px;'
                f'border:1px solid #dbe7df;" />',
                unsafe_allow_html=True,
            )
        else:
            st.info("暂未配置该景点的实景图片。")
        if local_image.exists() or media.get("image_url"):
            st.caption(media.get("credit", "实景图片 · Wikimedia Commons"))
            if media.get("page_url"):
                st.link_button("查看原图与授权信息", media["page_url"])
            if not media.get("is_exact", True):
                st.caption("这张图片是景点所在区域的资料图，并非景点内部照片。")
    with c2:
        st.markdown(f"### {esc(attraction.get('name', ''))}")
        st.caption(f"{esc(attraction.get('district', ''))} · 候选景点")
        st.write(attraction.get("summary", ""))
        tags = {t["id"]: t for t in data.catalog.get("preference_tags", [])}
        tag_labels = [tags.get(t, {}).get("label", t) for t in (attraction.get("tags") or [])
                      if tags.get(t, {}).get("label", t)]
        if tag_labels:
            st.markdown(" ".join(f'<span class="chip dark">{esc(x)}</span>' for x in tag_labels),
                        unsafe_allow_html=True)
        ticket = (attraction.get("ticket") or {}).get("amount", 0)
        visit = attraction.get("visit") or {}
        opening = attraction.get("opening") or {}
        st.markdown(
            f"**门票**：{'免费' if float(ticket or 0) == 0 else money(ticket)}  \n"
            f"**建议停留**：{int(visit.get('recommended_minutes', 0) or 0)} 分钟  \n"
            f"**最后入场**：{esc(opening.get('last_entry') or '以景区公告为准')}"
        )
        source = data.source(str(attraction.get("source_id") or "")) or {}
        if source.get("name"):
            st.caption(f"资料：{source['name']} · {source.get('verification', '')}")
        pending = attraction.get("pending") or []
        if pending:
            st.warning("待确认：" + "；".join(esc(x) for x in pending))
    st.caption("景点介绍来自项目教学数据；实景图片来自 Wikimedia Commons，授权信息以文件页为准。")


def page_form(data: TravelData) -> None:
    if st.session_state.get("show_hotel_map"):
        page_hotel_map(data)
        return
    _hero()
    st.markdown(
        '<div class="plan-steps">'
        '<div class="plan-step"><span class="num">01</span><div><b>填写条件</b><small>日期 / 预算 / 偏好 / 必去</small></div></div>'
        '<div class="plan-arrow">→</div>'
        '<div class="plan-step"><span class="num">02</span><div><b>生成与检查</b><small>AI 选点 + Python 编译校验</small></div></div>'
        '<div class="plan-arrow">→</div>'
        '<div class="plan-step"><span class="num">03</span><div><b>调整与导出</b><small>确认 / 保存 / 下载日历</small></div></div>'
        '</div>'
        '<div id="plan-form"></div>',
        unsafe_allow_html=True,
    )

    request = st.session_state.request

    def d(value: Any, fallback: date) -> date:
        try:
            return date.fromisoformat(str(value))
        except (ValueError, TypeError):
            return fallback

    today = date.today()
    min_date = max(today, d(data.catalog.get("as_of"), today))
    max_date = d(data.catalog.get("valid_until"), today + timedelta(days=180))
    if min_date > max_date:
        st.error(
            f"当前教学数据适用至 {max_date.isoformat()}，已经过期，无法继续生成。"
            "请更新 data/catalog.json 与景点数据后再使用。"
        )
        return
    start_default = max(min_date, min(d(request.get("start_date"), today + timedelta(days=14)), max_date))
    end_default = max(start_default, min(d(request.get("end_date"), start_default + timedelta(days=1)), max_date))
    nonce = st.session_state.form_nonce
    picker_options = _attraction_picker_options(data)

    with st.container(border=True, key="plan_form_card"):
        _section("① 出行条件", "预算到底包含什么，比金额本身更重要")
        c1, c2 = st.columns([1, 2])
        with c1:
            st.text_input("目的地", value=data.catalog["destination"]["name"], disabled=True)
        with c2:
            date_range = st.date_input(
                "出行日期（1–7 天）",
                value=(start_default, end_default),
                min_value=min_date,
                max_value=max_date,
                help="第一天按到达时间开始，最后一天为离开时间预留返程缓冲。",
            )

        c1, c2, c3 = st.columns(3)
        with c1:
            travelers = st.number_input(
                "出行人数", min_value=1, max_value=8,
                value=max(1, min(8, int(request.get("travelers", 2)))), step=1,
                help="房间数会按人数和每间可住人数自动换算。",
            )
        with c2:
            origin_ids = list(data.origins)
            origin_labels = {}
            for k in origin_ids:
                item = data.origins[k]
                origin_labels[k] = (
                    item["name"] if item.get("is_local")
                    else f"{item.get('kind', '出发地')} · {item['name']}"
                )
            origin_id = st.selectbox(
                "出发地", options=origin_ids,
                index=origin_ids.index(request.get("origin_id"))
                if request.get("origin_id") in origin_ids else 0,
                format_func=lambda x: origin_labels[x],
                help="含大连本地、4 个直辖市和 27 个省会/首府；城际费用为教学估算，港澳台暂未纳入。",
            )
        with c3:
            pace_ids = list(data.catalog.get("pace_profiles", {}))
            pace_labels = {k: data.catalog["pace_profiles"][k]["label"] for k in pace_ids}
            pace_id = st.selectbox(
                "行程节奏", options=pace_ids,
                index=pace_ids.index(request.get("pace")) if request.get("pace") in pace_ids else 0,
                format_func=lambda x: pace_labels[x],
                help="节奏会限制每天主要景点数量，并在校验时给出提醒。",
            )

        st.markdown('<div class="form-subhead">预算与费用口径</div>', unsafe_allow_html=True)
        c1, c2 = st.columns([2, 1])
        with c1:
            budget_amount = st.number_input(
                "预算金额（元）", min_value=1.0, max_value=1000000.0,
                value=float((request.get("budget") or {}).get("amount", 4200)), step=100.0,
            )
        with c2:
            budget_basis = st.radio(
                "预算口径", options=["total", "per_person"],
                index=0 if (request.get("budget") or {}).get("basis", "total") == "total" else 1,
                format_func=lambda x: "全团总预算" if x == "total" else "人均预算",
                horizontal=True,
            )

        category_ids = [c["id"] for c in data.catalog.get("budget_categories", [])]
        category_labels = {c["id"]: c["label"] for c in data.catalog.get("budget_categories", [])}
        included = st.multiselect(
            "预算包含哪些费用",
            options=category_ids,
            default=[c for c in request.get("included_categories", []) if c in category_ids],
            format_func=lambda x: category_labels.get(x, x),
            help="未勾选的费用不会被悄悄算进预算结论，但会展示出来。",
        )

        st.markdown('<div class="form-subhead">住宿与餐饮</div>', unsafe_allow_html=True)
        hotel_ids = list(data.hotels)
        hotel_labels = {k: f"{v.get('district', '')} · {v['name']} · ¥{v['price']['amount']}/间/晚" for k, v in data.hotels.items()}
        c1, c2 = st.columns([4.1, 1.15])
        with c1:
            hotel_id = st.selectbox(
                "住宿档位", options=hotel_ids,
                index=hotel_ids.index(request.get("hotel_id")) if request.get("hotel_id") in hotel_ids else 0,
                format_func=lambda x: hotel_labels[x],
                help=f"{len(hotel_ids)} 个教学样例，覆盖大连 10 个行政区；价格按每间每晚计，房间数按人数换算。",
            )
        with c2:
            st.markdown('<div style="height: 1.72rem;"></div>', unsafe_allow_html=True)
            map_clicked = st.button(
                "地图选酒店", use_container_width=True,
                help="在大连地图上按价格/档次找酒店，查看设施图片与评价",
                key="map_choose_button",
            )

        cd1, cd2 = st.columns(2)
        with cd1:
            dining_ids = list(data.dining)
            dining_labels = {k: f"{v['label']} · 午 ¥{v['lunch']} / 晚 ¥{v['dinner']}" for k, v in data.dining.items()}
            dining_tier = st.selectbox(
                "餐饮档位", options=dining_ids,
                index=dining_ids.index(request.get("dining_tier")) if request.get("dining_tier") in dining_ids else 0,
                format_func=lambda x: dining_labels[x],
            )
        with cd2:
            mode_ids = list(data.transport.get("modes", {}))
            mode_labels = {k: data.transport["modes"][k]["label"] for k in mode_ids}
            transport_mode = st.selectbox(
                "市内交通", options=mode_ids,
                index=mode_ids.index(request.get("transport_mode")) if request.get("transport_mode") in mode_ids else 0,
                format_func=lambda x: mode_labels[x],
            )

        st.markdown('<div class="form-subhead">偏好与必去景点</div>', unsafe_allow_html=True)
        pref_ids = [t["id"] for t in data.catalog.get("preference_tags", [])]
        pref_labels = {t["id"]: f"{t.get('emoji', '')} {t['label']}" for t in data.catalog.get("preference_tags", [])}
        preferences = st.multiselect(
            "偏好（影响 AI 选点与本地规划排序）",
            options=pref_ids,
            default=[p for p in request.get("preferences", []) if p in pref_ids],
            format_func=lambda x: pref_labels.get(x, x),
        )

        poi_ids = list(data.attractions)
        poi_labels = {k: v["name"] for k, v in data.attractions.items()}
        c1, c2 = st.columns(2)
        with c1:
            must_visit = _attraction_picker(
                picker_options,
                [p for p in request.get("must_visit", []) if p in poi_ids],
                "必去景点（硬性）",
                f"must_picker_{nonce}",
            )
        with c2:
            avoid = _attraction_picker(
                picker_options,
                [p for p in request.get("avoid", []) if p in poi_ids],
                "不想去 / 避开",
                f"avoid_picker_{nonce}",
            )

        st.markdown('<div class="form-subhead">到达、离开与补充说明</div>', unsafe_allow_html=True)
        c1, c2 = st.columns(2)
        with c1:
            arrival_default = _time_value(request.get("arrival_time"), time(9, 30))
            arrival = st.time_input("第一天到达时间", value=arrival_default, step=timedelta(minutes=15))
        with c2:
            departure_default = _time_value(request.get("departure_time"), time(18, 0))
            departure = st.time_input("最后一天离开时间", value=departure_default, step=timedelta(minutes=15))

        notes = st.text_area(
            "补充说明（可选）", value=str(request.get("notes") or ""),
            placeholder="例如：带孩子、不想早起、想留出海边散步时间……",
            height=80,
        )

        if request.get("closed_poi_ids"):
            st.caption("当前仍标记为闭馆/不可用：" + "、".join(
                data.attractions.get(p, {}).get("name", p) for p in request["closed_poi_ids"]
            ))

        submitted = st.button("生成行程并复核约束", type="primary", use_container_width=True,
                              key="generate_plan_button")

    st.markdown(
        '<div class="trust-band">'
        '<span><b>教学样例</b> · 价格与房态不构成预订依据</span>'
        '<span>数据来源：公开资料整理 + 虚拟教学酒店</span>'
        '</div>',
        unsafe_allow_html=True,
    )

    if map_clicked:
        # 地图入口是表单内的第二个提交按钮：先把当前表单内容写回 request，
        # 避免用户改过日期/偏好后再选酒店时丢失未提交的修改。
        draft = deepcopy(request)
        if isinstance(date_range, (tuple, list)):
            if len(date_range) == 2:
                draft["start_date"] = date_range[0].isoformat()
                draft["end_date"] = date_range[1].isoformat()
            elif len(date_range) == 1:
                draft["start_date"] = date_range[0].isoformat()
        else:
            draft["start_date"] = date_range.isoformat()
        draft.update({
            "travelers": int(travelers),
            "origin_id": origin_id,
            "budget": {"amount": float(budget_amount), "basis": budget_basis},
            "included_categories": included,
            "preferences": preferences,
            "pace": pace_id,
            "hotel_id": hotel_id,
            "dining_tier": dining_tier,
            "transport_mode": transport_mode,
            "must_visit": must_visit,
            "avoid": avoid,
            "arrival_time": arrival.strftime("%H:%M"),
            "departure_time": departure.strftime("%H:%M"),
            "notes": notes,
        })
        st.session_state.request = draft
        st.session_state.show_hotel_map = True
        st.session_state.map_hotel_id = hotel_id
        st.rerun()

    if submitted:
        if isinstance(date_range, (tuple, list)):
            if len(date_range) == 2:
                start_d, end_d = date_range
            elif len(date_range) == 1:
                start_d = end_d = date_range[0]
            else:
                st.error("请选择完整的出行日期。")
                return
        else:
            start_d = end_d = date_range
        new_request = deepcopy(request)
        new_request.update({
            "destination_id": data.catalog["destination"]["id"],
            "start_date": start_d.isoformat(),
            "end_date": end_d.isoformat(),
            "travelers": int(travelers),
            "origin_id": origin_id,
            "budget": {"amount": float(budget_amount), "basis": budget_basis},
            "included_categories": included,
            "preferences": preferences,
            "pace": pace_id,
            "hotel_id": hotel_id,
            "dining_tier": dining_tier,
            "transport_mode": transport_mode,
            "must_visit": must_visit,
            "avoid": avoid,
            "arrival_time": arrival.strftime("%H:%M"),
            "departure_time": departure.strftime("%H:%M"),
            "notes": notes,
        })
        # 保留之前通过自然语言加入的闭馆标记与每日出发时间
        new_request["day_start_times"] = request.get("day_start_times") or {}
        new_request["closed_poi_ids"] = request.get("closed_poi_ids") or []
        report = validate_request(new_request, data)
        if not report.ok:
            st.error("请先修正以下问题：")
            for issue in report.errors:
                st.markdown(f"- {issue.message}")
            return
        st.session_state.request = new_request
        _do_generate(new_request, data)


def _time_value(value: Any, fallback: time) -> time:
    try:
        return time.fromisoformat(str(value))
    except (ValueError, TypeError):
        return fallback


# ---------------------------------------------------------------------------
# 页面：行程方案
# ---------------------------------------------------------------------------


def _calendar_fallback(plan: dict, key: str) -> None:
    """Static, compatibility and copyable fallbacks for stubborn clients."""
    try:
        full_ics = build_plan_ics(plan)
        compat_ics = build_compatible_ics(plan)
        full_name = calendar_filename(plan)
        compat_name = compatibility_filename(plan)
        static_dir = ROOT / "static"
        static_dir.mkdir(parents=True, exist_ok=True)
        (static_dir / full_name).write_text(full_ics, encoding="utf-8", newline="")
        (static_dir / compat_name).write_text(compat_ics, encoding="utf-8", newline="")

        import io
        import zipfile
        zip_name = compat_name[:-4] + ".zip"
        zip_buffer = io.BytesIO()
        with zipfile.ZipFile(zip_buffer, "w", zipfile.ZIP_DEFLATED) as archive:
            archive.writestr(compat_name, compat_ics)
        (static_dir / zip_name).write_bytes(zip_buffer.getvalue())

        compat_href = f"/app/static/{compat_name}"
        full_href = f"/app/static/{full_name}"
        zip_href = f"/app/static/{zip_name}"
        data_href = "data:text/calendar;charset=utf-8," + quote(compat_ics)
        st.markdown(
            '<div class="calendar-fallback">'
            f'<a class="primary-fallback" href="{esc(compat_href)}" download="{esc(compat_name)}">'
            '兼容模式 .ics（仅景点，推荐导入）</a>'
            '<span class="sep">·</span>'
            f'<a href="{esc(full_href)}" download="{esc(full_name)}">完整版 .ics</a>'
            '<span class="sep">·</span>'
            f'<a href="{esc(zip_href)}" download="{esc(zip_name)}">下载兼容 ZIP</a>'
            '<span class="sep">·</span>'
            f'<a href="{esc(data_href)}" download="{esc(compat_name)}">数据链接</a>'
            '</div>'
            f'<div class="calendar-url">还不行？在地址栏打开：<code>{esc(compat_href)}</code>'
            '，或右键上面的“兼容模式 .ics”选择“链接另存为”。</div>',
            unsafe_allow_html=True,
        )
        with st.expander("导入失败？查看 / 复制兼容版 .ics 原文", expanded=False):
            st.code(compat_ics, language="text")
            st.caption("兼容版只保留景点事件，不含 METHOD/CATEGORIES 等扩展字段；复制后另存为 .ics。") 
    except Exception:
        return

def page_plan(data: TravelData) -> None:
    _hero(compact=True)
    if st.session_state.ai_error:
        error = st.session_state.ai_error
        st.markdown(
            f'<div class="card bad"><div class="mini-label">调用失败 / 方案未通过</div>'
            f'<h3 style="margin:6px 0 4px;">{esc(error.get("message"))}</h3>'
            f'<p style="margin:0;font-size:.82rem;">{esc(error.get("detail", ""))}</p></div>',
            unsafe_allow_html=True,
        )
        c1, c2, c3 = st.columns(3)
        with c1:
            if st.button("重试上一次调用", type="primary", use_container_width=True):
                _retry_last(data)
        with c2:
            if st.button("改用本地示例规划", use_container_width=True):
                action = st.session_state.last_ai_action or {}
                _do_generate(
                    action.get("request") or st.session_state.request, data,
                    previous_plan=action.get("previous_plan"),
                    change_summary=action.get("change_summary", ""),
                    force_local=True,
                )
        with c3:
            if st.button("返回修改需求", key="back_from_error", use_container_width=True):
                go_to(NAV_FORM)
                st.rerun()
        with st.expander("错误详情"):
            st.json(error)
        if st.session_state.plan:
            st.info("上一次的方案仍保留在下方；失败没有覆盖它。")
        else:
            return

    if st.session_state.infeasible and not st.session_state.plan:
        result = st.session_state.infeasible
        render_infeasible(result, data)
        if st.session_state.fallback_plan:
            st.divider()
            st.markdown("#### 上一次的方案仍然有效")
            st.caption("调整没有成功，下面保留的是调整前方案，可直接返回继续查看或保存。")
            if st.button("查看上一次方案"):
                st.session_state.plan = st.session_state.fallback_plan
                st.session_state.infeasible = None
                st.rerun()
        if st.button("返回修改需求", key="back_from_infeasible"):
            go_to(NAV_FORM)
            st.rerun()
        return

    plan = st.session_state.plan
    if not plan:
        st.markdown(
            '<div class="empty"><h3>还没有行程</h3>'
            '<p>先填写日期、人数、预算和偏好，再生成一份能逐项检查的方案。</p></div>',
            unsafe_allow_html=True,
        )
        if st.button("去填写需求", type="primary"):
            go_to(NAV_FORM)
            st.rerun()
        return

    validation = plan.get("validation") or {}
    source_class = "ai" if plan.get("source") == "ai" else "local"
    source_label = "AI 提议" if plan.get("source") == "ai" else "本地规划"
    status = plan.get("status", "draft")
    status_badge = (
        '<span class="badge ok">已确认</span>' if status == "confirmed"
        else ('<span class="badge fail">未通过</span>' if not validation.get("ok")
              else '<span class="badge info">草稿</span>')
    )
    st.markdown(
        f'<div class="card" style="margin-bottom:12px;">'
        f'<div style="display:flex;align-items:flex-start;gap:12px;flex-wrap:wrap;">'
        f'<div style="flex:1;min-width:260px;"><div class="mini-label">方案 · {esc(plan.get("plan_id"))}</div>'
        f'<h2 style="margin:4px 0 5px;">{esc(plan.get("title"))}</h2>'
        f'<p style="margin:0;color:#60767b;font-size:.84rem;line-height:1.65;">{esc(plan.get("summary"))}</p></div>'
        f'<div style="text-align:right;"><span class="badge {source_class}">{source_label}</span> '
        f'{status_badge}<div class="small-note" style="margin-top:6px;">{esc(plan.get("created_at", ""))}</div></div>'
        f'</div></div>',
        unsafe_allow_html=True,
    )

    if not validation.get("ok") and not st.session_state.infeasible:
        st.warning("这份方案没有通过全部约束。请查看“约束检查”，确认后再调整条件。")
    if st.session_state.infeasible and plan:
        st.warning("方案已生成，但还没有满足全部约束。请查看“约束检查”，再选择取舍或调整条件。")

    render_metrics(plan)
    st.caption(f"{plan.get('source_label')} · 数据整理于 {plan.get('data_as_of')} · 教学样例，非实时")

    tabs = st.tabs(["每日行程", "路线地图", "费用明细", "约束检查", "数据来源", "待确认"])
    with tabs[0]:
        render_daily(plan, data)
    with tabs[1]:
        render_route_map(plan, data)
    with tabs[2]:
        render_costs(plan)
    with tabs[3]:
        render_checks(plan)
    with tabs[4]:
        render_sources(plan, data)
    with tabs[5]:
        render_pending(plan)

    if plan.get("repair_notes"):
        with st.expander("Python 为保证时间可行所做的调整"):
            for note in plan["repair_notes"]:
                st.write("·", note)
    if plan.get("adjustment_notice"):
        st.info(f"本次调整：{plan['adjustment_notice']}")

    if st.session_state.infeasible and plan:
        render_infeasible(st.session_state.infeasible, data, plan)

    if st.session_state.plan_diff:
        _render_diff(st.session_state.plan_diff, data)

    st.divider()
    c1, c2, c3, c4, c5 = st.columns([1.3, 0.95, 0.95, 0.95, 1])
    with c1:
        if st.button("调整行程", type="primary", use_container_width=True):
            go_to(NAV_ADJUST)
            st.rerun()
    with c2:
        if st.button("保存方案", use_container_width=True):
            try:
                if plan.get("status") != "confirmed":
                    plan["status"] = "draft" if validation.get("ok") else "infeasible"
                upsert_plan(plan)
                st.toast("方案已保存到 data/saved_plans.json")
            except Exception as exc:
                st.error(f"保存失败：{type(exc).__name__}: {exc}")
    with c3:
        if st.button("确认方案", use_container_width=True, disabled=not validation.get("ok")):
            try:
                plan["status"] = "confirmed"
                plan["confirmed_at"] = datetime.now().astimezone().isoformat(timespec="seconds")
                upsert_plan(plan)
                st.session_state.plan = plan
                st.toast("方案已确认并保存")
                st.rerun()
            except Exception as exc:
                st.error(f"确认失败：{exc}")
    with c4:
        st.download_button(
            "下载 JSON",
            data=json.dumps(plan, ensure_ascii=False, indent=2),
            file_name=f"行迹_{plan.get('plan_id')}.json",
            mime="application/json",
            on_click="ignore",
            use_container_width=True,
        )
    with c5:
        st.download_button(
            "下载日历",
            data=build_compatible_ics(plan),
            file_name=compatibility_filename(plan),
            mime="application/octet-stream",
            on_click="ignore",
            use_container_width=True,
            help="兼容模式仅含景点；完整版见下方链接",
        )
        _calendar_fallback(plan, "plan")


def _render_diff(diff: dict, data: TravelData) -> None:
    st.markdown("#### 调整前后")
    if diff.get("reason"):
        st.markdown(f'<div class="card soft"><b>调整原因：</b>{esc(diff["reason"])}</div>',
                    unsafe_allow_html=True)
    rows = diff.get("rows") or []
    if rows:
        table = "".join(
            f"<tr><td><b>{esc(label)}</b></td><td>{esc(old)}</td><td>→</td><td>{esc(new)}</td></tr>"
            for label, old, new in rows
        )
        st.markdown(
            '<table class="cost-table"><thead><tr><th>条件</th><th>调整前</th><th></th>'
            "<th>调整后</th></tr></thead><tbody>" + table + "</tbody></table>",
            unsafe_allow_html=True,
        )
    c1, c2, c3 = st.columns(3)
    with c1:
        st.markdown("**移除的景点**")
        st.write("、".join(diff.get("removed") or []) or "无")
    with c2:
        st.markdown("**新增的景点**")
        st.write("、".join(diff.get("added") or []) or "无")
    with c3:
        st.markdown("**预算变化**")
        old = diff.get("old_total")
        new = diff.get("new_total")
        if old is not None and new is not None:
            st.write(f"{money(old)} → {money(new)}（{money(float(new) - float(old))}）")
        else:
            st.write("—")
    st.caption(
        f"调整前校验：{'通过' if diff.get('old_ok') else '未通过'} · "
        f"调整后校验：{'通过' if diff.get('new_ok') else '未通过'}。"
        "未在调整语句中出现的要求会被保留。"
    )


# ---------------------------------------------------------------------------
# 页面：调整与确认
# ---------------------------------------------------------------------------


def _load_saved_plan_into_session(saved: dict, data: TravelData) -> dict:
    restored = deepcopy(saved)
    evaluated = evaluate_plan(restored, data)
    restored["costs"] = evaluated["costs"]
    restored["validation"] = evaluated["report"]
    restored["ok"] = restored["validation"].get("ok", False)
    if not restored["ok"] and restored.get("status") == "confirmed":
        restored["status"] = "draft"
    st.session_state.request = deepcopy(restored["request"])
    st.session_state.plan = restored
    st.session_state.form_nonce += 1
    st.session_state.plan_diff = None
    st.session_state.infeasible = None
    st.session_state.ai_error = None
    return restored


def _confirmed_saved_loader(data: TravelData) -> None:
    """Offer to load a confirmed saved plan when the current plan is not it."""
    try:
        store = load_saved_store()
    except Exception:
        return
    confirmed = [p for p in (store.get("plans") or []) if p.get("status") == "confirmed"]
    if not confirmed:
        return
    current = st.session_state.get("plan")
    options = {str(p.get("plan_id")): p for p in confirmed}
    if current and current.get("status") == "confirmed":
        return
    # 当前会话里可能还留着同一方案的草稿副本；以保存库的确认状态为准。
    if current and str(current.get("plan_id")) in options:
        saved = options[str(current.get("plan_id"))]
        current["status"] = "confirmed"
        current["confirmed_at"] = saved.get("confirmed_at")
        st.session_state.plan = current
        st.toast("已从保存库同步“已确认”状态")
        return
    st.markdown(
        '<div class="confirm-state"><b>已保存方案中有确认方案</b>'
        '<div class="small-note" style="margin-top:4px;">当前编辑的不是已确认方案。'
        '可以先载入确认方案，再取消确认或继续调整。</div></div>',
        unsafe_allow_html=True,
    )
    chosen_id = st.selectbox(
        "载入已确认方案", options=list(options),
        format_func=lambda pid: str(options[pid].get("title") or pid),
        key="adjust_confirmed_plan_id",
    )
    if st.button("载入这个已确认方案", type="primary", key="adjust_load_confirmed"):
        try:
            loaded = _load_saved_plan_into_session(options[chosen_id], data)
            st.toast(f"已载入确认方案：{loaded.get('title', '')}")
            st.rerun()
        except Exception as exc:
            st.error(f"载入确认方案失败：{exc}")


def page_adjust(data: TravelData) -> None:
    _hero(compact=True)
    _confirmed_saved_loader(data)
    plan = st.session_state.plan
    if not plan:
        st.markdown(
            '<div class="empty"><h3>先生成一份行程</h3><p>有方案后才能做自然语言调整。</p></div>',
            unsafe_allow_html=True,
        )
        if st.button("去生成行程", type="primary"):
            go_to(NAV_PLAN if st.session_state.plan else NAV_FORM)
            st.rerun()
        return

    _section("③ 说一句，改一版", "预算、晚到、闭馆、避开、必去都可以；每次调整后会重跑全部校验")
    costs = plan.get("costs") or {}
    st.markdown(
        f'<div class="card soft"><b>当前方案：{esc(plan.get("title"))}</b>'
        f'<div class="small-note" style="margin-top:4px;">'
        f'{esc(plan.get("request", {}).get("start_date"))} 至 {esc(plan.get("request", {}).get("end_date"))} · '
        f'纳入预算 {money(costs.get("included_total"))} / 上限 {money(costs.get("budget_total"))} · '
        f'校验 {"通过" if plan.get("ok") else "未通过"}</div></div>',
        unsafe_allow_html=True,
    )
    plan_status = str(plan.get("status", "draft"))
    if plan_status == "confirmed":
        confirmed_at = plan.get("confirmed_at") or "—"
        c1, c2 = st.columns([3.2, 1.2])
        with c1:
            st.markdown(
                f'<div class="confirm-state"><span class="badge ok">已确认</span>'
                f'<b style="margin-left:8px;">这份方案已作为最终方案</b>'
                f'<div class="small-note" style="margin-top:4px;">确认时间：{esc(confirmed_at)}。'
                f'取消确认只会把状态恢复为草稿，不会删除方案。</div></div>',
                unsafe_allow_html=True,
            )
        with c2:
            if st.button("取消确认", key="unconfirm_current_plan", use_container_width=True):
                try:
                    plan["status"] = "draft"
                    plan["confirmed_at"] = None
                    plan["unconfirmed_at"] = datetime.now().astimezone().isoformat(timespec="seconds")
                    upsert_plan(plan)
                    st.session_state.plan = plan
                    st.toast("已取消确认，方案恢复为草稿")
                    st.rerun()
                except Exception as exc:
                    st.error(f"取消确认失败：{exc}")
    else:
        st.caption("当前方案为草稿；确认后可在本页取消确认。")

    ics = build_compatible_ics(plan)
    c1, c2 = st.columns([1.35, 2.65])
    with c1:
        st.download_button(
            "下载当前方案日历",
            data=ics,
            file_name=compatibility_filename(plan),
            mime="application/octet-stream",
            on_click="ignore",
            key="adjust_download_calendar",
            use_container_width=True,
            help="兼容模式仅含景点事件；如果导入失败，请用下方复制原文",
        )
        _calendar_fallback(plan, "adjust")
    with c2:
        st.caption(
            f"兼容版包含 {ics.count('BEGIN:VEVENT')} 个景点事件；"
            " 需要到达/返程与住宿时请用下方“完整版 .ics”。"
        )

    examples = [
        "把总预算降到 2600 元",
        "第二天 10:30 再出发",
        "老虎滩闭馆，换一个",
        "不去旅顺博物馆",
    ]
    cols = st.columns(len(examples))
    for idx, example in enumerate(examples):
        with cols[idx]:
            if st.button(example, key=f"adjust_example_{idx}", use_container_width=True):
                st.session_state.adjust_text = example
                st.session_state.pending_adjustment = None
                st.session_state.adjust_error = None
                st.rerun()

    text = st.text_area(
        "自然语言调整",
        key="adjust_text",
        height=100,
        placeholder="例如：预算降到 3000 元；第二天 10 点再出发；某某景点闭馆，换一个……",
    )
    c1, c2 = st.columns([1, 3])
    with c1:
        parse_clicked = st.button("解析调整", type="primary", use_container_width=True)
    with c2:
        st.caption("如果 DeepSeek 未配置或调用失败，可以用本地规则解析常见明确说法。")

    if st.session_state.adjust_error:
        err = st.session_state.adjust_error
        st.markdown(
            f'<div class="card bad"><b>{esc(err.get("message"))}</b>'
            f'<div class="small-note" style="margin-top:4px;">{esc(err.get("detail", ""))}</div></div>',
            unsafe_allow_html=True,
        )
        c1, c2 = st.columns(2)
        with c1:
            if st.button("重试 AI 解析"):
                _do_parse_adjustment(text, data)
        with c2:
            if st.button("用本地规则解析"):
                _do_parse_adjustment(text, data, use_local=True)

    if parse_clicked:
        _do_parse_adjustment(text, data)

    if st.session_state.adjust_notice:
        st.info(st.session_state.adjust_notice)

    pending = st.session_state.pending_adjustment
    if pending:
        result = pending["result"]
        old_request = pending["old_request"]
        changes = result.get("changes") or {}
        st.markdown("#### 将变更")
        if changes:
            new_preview = merge_request(old_request, result)
            rows = describe_changes(old_request, new_preview, data, result)
            if rows:
                html_rows = "".join(
                    f"<tr><td><b>{esc(label)}</b></td><td>{esc(old)}</td><td>→</td><td>{esc(new)}</td></tr>"
                    for label, old, new in rows
                )
                st.markdown(
                    '<table class="cost-table"><thead><tr><th>条件</th><th>原值</th><th></th>'
                    "<th>新值</th></tr></thead><tbody>" + html_rows + "</tbody></table>",
                    unsafe_allow_html=True,
                )
            st.caption(f"解析来源：{'DeepSeek' if result.get('source') == 'ai' else '本地规则'}。"
                       "未在变更表中出现的条件会保持不变。")
            if result.get("clarifications"):
                for item in result["clarifications"]:
                    st.warning(item)
            c1, c2 = st.columns([1, 1])
            with c1:
                if st.button("应用调整并重排", type="primary", use_container_width=True):
                    _apply_pending_adjustment(data)
            with c2:
                if st.button("取消", use_container_width=True):
                    st.session_state.pending_adjustment = None
                    st.session_state.adjust_notice = None
                    st.rerun()
        else:
            st.warning("没有可应用的变更。")
            for item in result.get("clarifications") or []:
                st.write("·", item)
            if st.button("我知道了"):
                st.session_state.pending_adjustment = None
                st.rerun()

    if st.session_state.adjust_validation_error:
        st.error("调整后的需求未通过校验，尚未重排：")
        for issue in st.session_state.adjust_validation_error.get("issues", []):
            if issue.get("level") == "error":
                st.markdown(f"- {issue.get('message')}")

    if plan.get("adjustment_notice"):
        st.info(f"上一次成功调整：{plan['adjustment_notice']}")
    st.caption("应用调整后会保留未提到的要求，并用 Python 重新检查预算、时间、开放、交通和必去/避开。")


# ---------------------------------------------------------------------------
# 页面：已保存方案
# ---------------------------------------------------------------------------


def render_plan_comparison(plans: list[dict], data: TravelData) -> None:
    if len(plans) < 2:
        return
    metrics = []
    for plan in plans:
        costs = plan.get("costs") or {}
        days = plan.get("days") or []
        transit_minutes = sum(
            int(item.get("minutes") or 0)
            for day in days for item in (day.get("items") or [])
            if item.get("type") == "transit"
        )
        hotel = data.hotel(str((plan.get("request") or {}).get("hotel_id") or ""))
        validation = plan.get("validation") or {}
        pace = str((plan.get("request") or {}).get("pace", ""))
        pace_label = (data.catalog.get("pace_profiles", {}).get(pace) or {}).get("label", pace or "—")
        metrics.append({
            "id": str(plan.get("plan_id") or ""),
            "title": plan.get("title") or "未命名方案",
            "included": float(costs.get("included_total", 0) or 0),
            "per_person": float(costs.get("per_person_included", 0) or 0),
            "budget": float(costs.get("budget_total", 0) or 0),
            "days": len(days),
            "stops": len(list(dict.fromkeys(plan_stop_ids(plan)))),
            "transit": transit_minutes,
            "hotel": hotel.get("name", "—") if hotel else "—",
            "valid": bool(validation.get("ok")),
            "pace": pace_label,
            "status": str(plan.get("status", "draft")),
        })
    min_cost = min(m["included"] for m in metrics)
    min_transit = min(m["transit"] for m in metrics)
    headers = "".join(f"<th>{esc(m['title'])}</th>" for m in metrics)
    rows = [
        ("纳入预算", [money(m["included"]) for m in metrics], [m["included"] == min_cost for m in metrics]),
        ("人均", [money(m["per_person"]) for m in metrics], [False] * len(metrics)),
        ("预算上限", [money(m["budget"]) for m in metrics], [False] * len(metrics)),
        ("天数", [str(m["days"]) for m in metrics], [False] * len(metrics)),
        ("景点数", [str(m["stops"]) for m in metrics], [False] * len(metrics)),
        ("交通时间", [f"{m['transit']} 分钟" for m in metrics], [m["transit"] == min_transit for m in metrics]),
        ("住宿", [m["hotel"] for m in metrics], [False] * len(metrics)),
        ("节奏", [m["pace"] for m in metrics], [False] * len(metrics)),
        ("校验", ["通过" if m["valid"] else "未通过" for m in metrics], [m["valid"] for m in metrics]),
        ("状态", [{"confirmed": "已确认", "draft": "草稿", "infeasible": "未通过"}.get(m["status"], m["status"]) for m in metrics], [m["status"] == "confirmed" for m in metrics]),
    ]
    body = "".join(
        "<tr><td><b>" + esc(label) + "</b></td>" +
        "".join(f'<td class="{"best" if best else ""}">{esc(value)}</td>'
                for value, best in zip(values, bests)) + "</tr>"
        for label, values, bests in rows
    )
    st.markdown(
        f'<div class="card" style="margin-bottom:14px;"><div class="mini-label">方案对比</div>'
        f'<table class="cost-table compare-table"><thead><tr><th>指标</th>{headers}</tr></thead>'
        f'<tbody>{body}</tbody></table>'
        '<div class="small-note" style="margin-top:8px;">绿色为当前对比中的更优值；费用仅按已纳入预算的项目口径。</div></div>',
        unsafe_allow_html=True,
    )

    # Final decision: confirmation is deliberately separate from "best value".
    st.markdown('<div class="compare-final"><b>最后确认</b>'
                '<div class="small-note" style="margin-top:3px;">对比完成后，选择一个方案作为最终方案；'
                '确认后会写入本地保存库，状态改为“已确认”。</div></div>',
                unsafe_allow_html=True)
    final_options = [m["id"] for m in metrics]
    final_id = st.selectbox(
        "选择最终方案", options=final_options,
        format_func=lambda pid: next((m["title"] for m in metrics if m["id"] == pid), pid),
        key=f"final_plan_{'_'.join(final_options)}",
    )
    chosen = next((m for m in metrics if m["id"] == final_id), None)
    if chosen:
        if not chosen["valid"]:
            st.warning("该方案没有通过全部约束，不能确认；请先调整预算、时间或必去景点。")
        elif chosen["status"] == "confirmed":
            st.success("该方案已经是“已确认”状态。")
        else:
            if st.button("确认这是最终方案", type="primary", key=f"confirm_final_{final_id}",
                         use_container_width=True):
                plan = next((p for p in plans if str(p.get("plan_id")) == final_id), None)
                if plan:
                    final_plan = deepcopy(plan)
                    final_plan["status"] = "confirmed"
                    final_plan["confirmed_at"] = datetime.now().astimezone().isoformat(timespec="seconds")
                    upsert_plan(final_plan)
                    st.session_state.plan = final_plan
                    st.session_state.request = deepcopy(final_plan.get("request") or st.session_state.request)
                    st.session_state.infeasible = None
                    st.session_state.ai_error = None
                    st.toast(f"已确认最终方案：{final_plan.get('title', '')}")
                    st.rerun()


def page_saved(data: TravelData) -> None:
    _hero(compact=True)
    _section("④ 已保存方案", "保存的是完整请求、行程、费用与校验结果")
    try:
        store = load_saved_store()
    except Exception as exc:
        st.error(f"读取 data/saved_plans.json 失败：{exc}")
        st.caption("可以检查 JSON 是否损坏；修复前不会覆盖该文件。")
        return
    plans = store.get("plans") or []
    if not plans:
        st.markdown(
            '<div class="empty"><h3>还没有保存的方案</h3>'
            '<p>在行程方案页点击“保存方案”或“确认方案”，刷新后仍可从这里恢复。</p></div>',
            unsafe_allow_html=True,
        )
        return
    st.caption(f"共 {len(plans)} 个方案 · 文件：data/saved_plans.json · 最多保留 30 个")
    plan_options = {str(p.get("plan_id")): p for p in plans}
    default_compare = list(plan_options)[:2] if len(plan_options) >= 2 else []
    compare_ids = st.multiselect(
        "选择 2–3 个方案进行对比",
        options=list(plan_options),
        default=default_compare,
        format_func=lambda pid: str(plan_options[pid].get("title") or pid),
        key="compare_plan_ids",
    )
    if len(compare_ids) >= 2:
        render_plan_comparison([plan_options[pid] for pid in compare_ids[:3]], data)
    elif compare_ids:
        st.info("再选择至少一个方案即可对比。")

    for plan in plans:
        status = plan.get("status", "draft")
        status_label = {"confirmed": "已确认", "draft": "草稿", "infeasible": "未通过"}.get(status, status)
        costs = plan.get("costs") or {}
        validation = plan.get("validation") or {}
        title = plan.get("title") or "未命名方案"
        with st.expander(f"{title} · {plan.get('request', {}).get('start_date', '')} · {status_label}"):
            c1, c2, c3, c4 = st.columns(4)
            with c1:
                st.metric("纳入预算", money(costs.get("included_total")))
            with c2:
                st.metric("预算上限", money(costs.get("budget_total")))
            with c3:
                st.metric("校验", "通过" if validation.get("ok") else "未通过")
            with c4:
                st.metric("人数", plan.get("request", {}).get("travelers", "—"))
            st.caption(f"保存 / 更新时间：{plan.get('updated_at') or plan.get('created_at') or '—'}")
            c1, c2, c3, c4 = st.columns(4)
            with c1:
                if st.button("载入恢复", key=f"load_{plan.get('plan_id')}", type="primary",
                             use_container_width=True):
                    try:
                        restored = deepcopy(plan)
                        evaluated = evaluate_plan(restored, data)
                        restored["costs"] = evaluated["costs"]
                        restored["validation"] = evaluated["report"]
                        restored["ok"] = restored["validation"].get("ok", False)
                        if not restored["ok"] and restored.get("status") == "confirmed":
                            restored["status"] = "draft"
                        st.session_state.request = deepcopy(restored["request"])
                        st.session_state.plan = restored
                        st.session_state.form_nonce += 1
                        st.session_state.plan_diff = None
                        st.session_state.infeasible = None
                        st.session_state.ai_error = None
                        st.session_state.adjust_error = None
                        go_to(NAV_PLAN)
                        st.toast("已载入保存的方案，并按当前数据重新校验")
                        st.rerun()
                    except Exception as exc:
                        st.error(f"恢复失败：{exc}")
            with c2:
                st.download_button(
                    "下载 JSON",
                    data=json.dumps(plan, ensure_ascii=False, indent=2),
                    file_name=f"行迹_{plan.get('plan_id')}.json",
                    mime="application/json",
                    on_click="ignore",
                    key=f"download_{plan.get('plan_id')}",
                    use_container_width=True,
                )
            with c3:
                st.download_button(
                    "下载日历",
                    data=build_compatible_ics(plan),
                    file_name=compatibility_filename(plan),
                    mime="application/octet-stream",
                    on_click="ignore",
                    key=f"download_ics_{plan.get('plan_id')}",
                    use_container_width=True,
                    help="兼容模式仅含景点；完整版见下方链接",
                )
                _calendar_fallback(plan, f"saved_{plan.get('plan_id')}")
            with c4:
                if st.button("删除", key=f"delete_{plan.get('plan_id')}", use_container_width=True):
                    st.session_state.delete_confirm_id = plan.get("plan_id")
                if st.session_state.delete_confirm_id == plan.get("plan_id"):
                    if st.button("确认删除", key=f"confirm_delete_{plan.get('plan_id')}",
                                 type="primary", use_container_width=True):
                        try:
                            delete_saved_plan(plan.get("plan_id"))
                            st.session_state.delete_confirm_id = None
                            st.toast("已删除")
                            st.rerun()
                        except Exception as exc:
                            st.error(f"删除失败：{exc}")


# ---------------------------------------------------------------------------
# 侧边栏与主入口
# ---------------------------------------------------------------------------


def sidebar(data: TravelData) -> None:
    with st.sidebar:
        st.markdown(
            '<div style="padding:10px 4px 2px;">'
            '<div style="font-size:1.28rem;font-weight:850;letter-spacing:.02em;">行迹 <span style="color:#8dd3c5;">/</span></div>'
            '<div style="font-size:.68rem;letter-spacing:.18em;color:#9cc4bb;text-transform:uppercase;margin-top:3px;">'
            "AI TRAVEL PLANNER</div>"
            '<div style="font-size:.73rem;color:#b8d5cd;margin-top:9px;line-height:1.55;">'
            "预算 · 时间 · 开放 · 交通<br>每一项都重新核对</div></div>",
            unsafe_allow_html=True,
        )
        st.markdown('<div style="height:10px"></div>', unsafe_allow_html=True)
        nav = st.radio("流程", NAV_ITEMS, key="nav", label_visibility="collapsed")
        st.divider()

        key_configured = bool(current_api_key())
        st.markdown(
            f'<div class="small-note" style="color:#cfe4dd;">DeepSeek：'
            f'{"已配置" if key_configured else "未配置"} · {esc(key_source_label())}</div>',
            unsafe_allow_html=True,
        )
        st.text_input("临时 API Key", type="password", key="api_key_input",
                      placeholder="sk-...（只保存在本次会话）",
                      help="也可以写入 .streamlit/secrets.toml 的 DEEPSEEK_API_KEY。")
        with st.expander("模型与连接设置"):
            st.text_input("模型", key="model_name")
            st.text_input("Base URL", key="base_url")
            if st.button("测试连接", use_container_width=True):
                ok, msg = test_connection(current_api_key(), st.session_state.base_url,
                                          st.session_state.model_name)
                st.session_state.api_test = (ok, msg)
            if st.session_state.api_test:
                ok, msg = st.session_state.api_test
                if ok:
                    st.success(f"连接成功：{msg}")
                else:
                    st.error(msg)
            st.caption("调用失败不会覆盖当前输入或已保存方案。")
        st.divider()
        st.markdown(
            f'<div class="small-note" style="color:#b8d5cd;">'
            f"数据：{esc(data.catalog.get('dataset_name'))}<br>"
            f"整理 {esc(data.catalog.get('as_of'))} · 适用至 {esc(data.catalog.get('valid_until'))}<br>"
            f"{esc(data.catalog.get('notice', ''))}</div>",
            unsafe_allow_html=True,
        )
        st.markdown('<div style="height:10px"></div>', unsafe_allow_html=True)
        if st.button("重新开始", use_container_width=True):
            reset_for_request(_default_request(data), NAV_FORM)
            st.toast("已恢复到演示样例，可重新填写")
            st.rerun()
        st.caption("教学样例数据 · 非实时 · 不构成预订依据")


def require_access() -> None:
    """Optional password gate for public tunnels.

    Local development works without a code when APP_ACCESS_CODE is unset.
    For a public Cloudflare tunnel, set APP_ACCESS_CODE in secrets.
    """
    expected = _secret_setting("APP_ACCESS_CODE", os.getenv("APP_ACCESS_CODE", "")).strip()
    if not expected or st.session_state.get("_access_ok"):
        return
    st.markdown(
        '<div class="access-wrap">'
        '<div class="access-kicker">行迹 · PRIVATE PREVIEW</div>'
        '<h1>先确认一下，<br><em>这是你的行程空间。</em></h1>'
        '<p>这是一个带真实 API 额度的演示环境。输入访问口令后进入；'
        '口令只用于本次会话，不会写入浏览器存储。</p>'
        '</div>',
        unsafe_allow_html=True,
    )
    with st.form("access_form"):
        code = st.text_input("访问口令", type="password", placeholder="请输入访问口令")
        if st.form_submit_button("进入行迹", type="primary", use_container_width=True):
            if hmac.compare_digest(code.strip(), expected):
                st.session_state._access_ok = True
                st.rerun()
            else:
                st.error("口令不正确。")
    st.caption("课程演示访问口令由项目维护者提供。")
    st.stop()


def main() -> None:
    try:
        require_access()
        data = load_travel_data()
    except Exception as exc:
        st.error(f"无法加载教学数据：{exc}")
        st.caption("请检查 data/*.json 是否存在且为合法 UTF-8 JSON。")
        return
    init_state(data)
    apply_next_nav()
    sidebar(data)

    page = st.session_state.nav
    if page == NAV_FORM:
        page_form(data)
    elif page == NAV_PLAN:
        page_plan(data)
    elif page == NAV_ADJUST:
        page_adjust(data)
    elif page == NAV_SAVED:
        page_saved(data)
    else:
        page_form(data)

    st.markdown(
        '<div class="divider-soft"></div>'
        '<div class="small-note" style="text-align:center;padding:4px 0 12px;">'
        "行迹 · AI 出行规划与行程调整助手 · Streamlit + DeepSeek + Python 校验 · "
        "教学样例不冒充实时数据</div>",
        unsafe_allow_html=True,
    )


if __name__ == "__main__":
    main()
