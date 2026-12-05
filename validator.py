"""行程约束、费用口径与可行性校验。

这个模块刻意不依赖 Streamlit，也不依赖网络。它只接收：
- data 目录中的教学 JSON；
- 应用整理好的 request；
- 已经由 Python 编译出具体时刻的 plan。

然后独立完成费用换算与约束校验，便于单独测试，也便于在答辩时说明
“AI 提议、Python 复算与检查”的边界。

运行自测：
    python validator.py
"""

from __future__ import annotations

import json
import math
import re
import sys
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any, Iterable

WEEKDAY_KEYS = ["mon", "tue", "wed", "thu", "fri", "sat", "sun"]
WEEKDAY_LABELS = ["周一", "周二", "周三", "周四", "周五", "周六", "周日"]
CATEGORY_ORDER = ["tickets", "lodging", "meals", "local_transport", "intercity"]
CATEGORY_LABELS = {
    "tickets": "景点门票",
    "lodging": "住宿",
    "meals": "餐饮",
    "local_transport": "市内交通",
    "intercity": "城际交通",
}
STATUS_LABELS = {
    "verified": "已核对",
    "estimated": "估算",
    "pending": "待确认",
}
LEVEL_LABELS = {"error": "错误", "warning": "警告", "info": "提示"}
DATA_DIR = Path(__file__).resolve().parent / "data"


# ---------------------------------------------------------------------------
# 基础数据与报告对象
# ---------------------------------------------------------------------------


@dataclass
class Issue:
    code: str
    level: str
    message: str
    field: str | None = None
    suggestion: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "code": self.code,
            "level": self.level,
            "level_label": LEVEL_LABELS.get(self.level, self.level),
            "message": self.message,
            "field": self.field,
            "suggestion": self.suggestion,
        }


@dataclass
class Check:
    id: str
    label: str
    status: str
    detail: str

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "label": self.label,
            "status": self.status,
            "status_label": {
                "pass": "通过",
                "warn": "注意",
                "fail": "未通过",
                "info": "说明",
            }.get(self.status, self.status),
            "detail": self.detail,
        }


@dataclass
class Report:
    issues: list[Issue] = field(default_factory=list)
    checks: list[Check] = field(default_factory=list)
    costs: dict[str, Any] | None = None
    unmet: list[dict[str, Any]] = field(default_factory=list)
    pending: list[str] = field(default_factory=list)

    @property
    def errors(self) -> list[Issue]:
        return [i for i in self.issues if i.level == "error"]

    @property
    def warnings(self) -> list[Issue]:
        return [i for i in self.issues if i.level == "warning"]

    @property
    def ok(self) -> bool:
        return not self.errors

    def add(self, code: str, level: str, message: str, field: str | None = None,
            suggestion: str | None = None) -> None:
        self.issues.append(Issue(code, level, message, field, suggestion))

    def add_check(self, check_id: str, label: str, status: str, detail: str) -> None:
        self.checks.append(Check(check_id, label, status, detail))

    def check_since(self, start: int, check_id: str, label: str,
                    passed_detail: str) -> None:
        new = self.issues[start:]
        errors = [i for i in new if i.level == "error"]
        warnings = [i for i in new if i.level == "warning"]
        if errors:
            self.add_check(check_id, label, "fail", errors[0].message)
        elif warnings:
            self.add_check(check_id, label, "warn", warnings[0].message)
        else:
            self.add_check(check_id, label, "pass", passed_detail)

    def merge(self, other: "Report", prefix: str = "") -> None:
        self.issues.extend(other.issues)
        for check in other.checks:
            self.checks.append(
                Check(f"{prefix}{check.id}" if prefix else check.id, check.label,
                      check.status, check.detail)
            )
        if other.costs is not None and self.costs is None:
            self.costs = other.costs
        if other.unmet:
            self.unmet.extend(other.unmet)
        if other.pending:
            self.pending.extend(other.pending)

    def to_dict(self) -> dict[str, Any]:
        status = "fail" if self.errors else ("warn" if self.warnings else "pass")
        return {
            "ok": self.ok,
            "status": status,
            "status_label": {"pass": "全部通过", "warn": "通过但有提醒", "fail": "存在未通过项"}[status],
            "error_count": len(self.errors),
            "warning_count": len(self.warnings),
            "issues": [i.to_dict() for i in self.issues],
            "checks": [c.to_dict() for c in self.checks],
            "unmet": self.unmet,
            "pending": self.pending,
        }


class RequestValidationError(ValueError):
    """request 缺少关键字段或不合法。"""

    def __init__(self, report: Report):
        self.report = report
        super().__init__("request 未通过校验")


class DataError(RuntimeError):
    """教学数据缺失或结构错误。"""


class TravelData:
    """对 data/*.json 的只读封装。"""

    def __init__(self, catalog: dict, attractions: dict, transport: dict,
                 origins: dict, lodging: dict, dining: dict, sources: dict):
        self.catalog = catalog
        self.attractions_doc = attractions
        self.transport = transport
        self.origins_doc = origins
        self.lodging_doc = lodging
        self.dining_doc = dining
        self.sources_doc = sources
        self.attractions = {a["id"]: a for a in attractions.get("attractions", [])}
        self.origins = {o["id"]: o for o in origins.get("origins", [])}
        self.hotels = {h["id"]: h for h in lodging.get("hotels", [])}
        self.dining = {t["id"]: t for t in dining.get("tiers", [])}
        self.sources = {s["id"]: s for s in sources.get("sources", [])}
        self.nodes = transport.get("nodes", {})
        self.valid_until = _parse_date(catalog.get("valid_until"))
        self.as_of = _parse_date(catalog.get("as_of"))

    @classmethod
    def from_dir(cls, data_dir: str | Path = DATA_DIR) -> "TravelData":
        path = Path(data_dir)

        def load(name: str) -> dict:
            file_path = path / name
            try:
                with file_path.open("r", encoding="utf-8") as fh:
                    return json.load(fh)
            except FileNotFoundError as exc:
                raise DataError(f"缺少数据文件：{file_path}") from exc
            except json.JSONDecodeError as exc:
                raise DataError(f"数据文件不是合法 JSON：{file_path}（{exc}）") from exc

        return cls(
            catalog=load("catalog.json"),
            attractions=load("attractions.json"),
            transport=load("transport.json"),
            origins=load("origins.json"),
            lodging=load("lodging.json"),
            dining=load("dining.json"),
            sources=load("sources.json"),
        )

    def attraction(self, poi_id: str) -> dict | None:
        return self.attractions.get(poi_id)

    def hotel(self, hotel_id: str) -> dict | None:
        return self.hotels.get(hotel_id)

    def dining_tier(self, tier_id: str) -> dict | None:
        return self.dining.get(tier_id)

    def origin(self, origin_id: str) -> dict | None:
        return self.origins.get(origin_id)

    def source(self, source_id: str) -> dict | None:
        return self.sources.get(source_id)


# ---------------------------------------------------------------------------
# 小工具
# ---------------------------------------------------------------------------


def _parse_date(value: Any) -> date | None:
    if isinstance(value, date) and not isinstance(value, datetime):
        return value
    if not isinstance(value, str) or not value.strip():
        return None
    try:
        return date.fromisoformat(value.strip())
    except ValueError:
        return None


def _parse_time(value: Any) -> int | None:
    """返回从 00:00 起的分钟数；24:00 合法，返回 1440。"""
    if isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        return int(value) if 0 <= float(value) <= 1440 else None
    if not isinstance(value, str):
        return None
    text = value.strip()
    match = re.fullmatch(r"(\d{1,2}):(\d{2})", text)
    if not match:
        match = re.fullmatch(r"(\d{1,2})[：点时](\d{1,2})?", text)
    if not match:
        return None
    hour = int(match.group(1))
    minute = int(match.group(2) or 0)
    if hour == 24 and minute == 0:
        return 1440
    if not (0 <= hour <= 23 and 0 <= minute <= 59):
        return None
    return hour * 60 + minute


def _fmt_time(minutes: int | float | None) -> str:
    if minutes is None:
        return "—"
    total = int(round(float(minutes)))
    if total >= 1440:
        return "24:00"
    return f"{total // 60:02d}:{total % 60:02d}"


def _to_int(value: Any, default: int | None = None) -> int | None:
    try:
        if isinstance(value, bool):
            raise ValueError
        return int(value)
    except (TypeError, ValueError):
        return default


def _to_float(value: Any, default: float | None = None) -> float | None:
    try:
        if isinstance(value, bool):
            raise ValueError
        return float(value)
    except (TypeError, ValueError):
        return default


def _ceil_div(a: int, b: int) -> int:
    return (a + b - 1) // b


def _money(value: float) -> float:
    return round(float(value) + 1e-9, 2)


def _weekday(date_value: date) -> tuple[str, str]:
    return WEEKDAY_KEYS[date_value.weekday()], WEEKDAY_LABELS[date_value.weekday()]


def _haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    radius = 6371.0088
    phi1, phi2 = math.radians(lat1), math.radians(lat2)
    dphi = math.radians(lat2 - lat1)
    dlambda = math.radians(lon2 - lon1)
    a = math.sin(dphi / 2) ** 2 + math.cos(phi1) * math.cos(phi2) * math.sin(dlambda / 2) ** 2
    return 2 * radius * math.asin(math.sqrt(a))


def _round5(minutes: float) -> int:
    return max(0, int(round(minutes / 5.0)) * 5)


def _trip_dates(start: date, end: date) -> list[date]:
    return [start + timedelta(days=i) for i in range((end - start).days + 1)]


def _tag_label(data: TravelData, tag_id: str) -> str:
    for tag in data.catalog.get("preference_tags", []):
        if tag.get("id") == tag_id:
            return tag.get("label", tag_id)
    return tag_id


# ---------------------------------------------------------------------------
# 请求校验与上下文
# ---------------------------------------------------------------------------


@dataclass
class RequestContext:
    request: dict[str, Any]
    dates: list[date]
    travelers: int
    origin: dict[str, Any]
    hotel: dict[str, Any]
    dining: dict[str, Any]
    pace: dict[str, Any]
    budget_amount: float
    budget_basis: str
    budget_total: float
    included: set[str]
    must_visit: list[str]
    avoid: list[str]
    closed_poi_ids: list[str]
    arrival: int
    departure: int
    day_start_times: dict[int, int]
    nights: int
    rooms: int

    @property
    def default_day_start(self) -> int:
        return _parse_time(
            self.request.get("day_start_default")
            or self.request.get("_default_day_start")
            or "08:45"
        ) or 525

    def start_for_day(self, index: int) -> int:
        """index 从 1 开始。"""
        if index == 1:
            return self.arrival
        return self.day_start_times.get(index, self.default_day_start)

    @property
    def gateway_node(self) -> str | None:
        return self.origin.get("gateway_node")

    def meal_counts(self) -> dict[str, int]:
        """按到达/离开时刻估算餐次，避免把明显不会发生的餐次计入。"""
        days = len(self.dates)
        lunch_days = days - (1 if self.arrival >= 14 * 60 else 0)
        dinner_days = days - (1 if self.departure <= 18 * 60 + 30 else 0)
        return {
            "lunch": max(0, lunch_days),
            "dinner": max(0, dinner_days),
            "breakfast": 0,
        }


def validate_request(raw: Any, data: TravelData) -> Report:
    """检查用户请求是否具备规划所需的关键条件。"""
    report = Report()
    if not isinstance(raw, dict):
        report.add("request_missing", "error", "没有可用的出行需求。", "request")
        report.add_check("request_required", "关键条件", "fail", "没有可用的出行需求。")
        return report

    # --- 关键字段 ---
    start = 0
    for key, label in [
        ("start_date", "出行开始日期"),
        ("end_date", "出行结束日期"),
        ("travelers", "出行人数"),
        ("origin_id", "出发地"),
        ("budget", "预算"),
        ("included_categories", "预算包含费用"),
        ("pace", "行程节奏"),
        ("hotel_id", "住宿档位"),
        ("dining_tier", "餐饮档位"),
        ("transport_mode", "市内交通方式"),
    ]:
        value = raw.get(key)
        if value is None or value == "" or value == []:
            report.add("missing_field", "error", f"缺少关键条件：{label}。", key,
                       f"请补充{label}后再生成行程。")
    if raw.get("destination_id") not in (None, data.catalog["destination"]["id"]):
        report.add("destination_unsupported", "error",
                   f"当前教学数据只支持{data.catalog['destination']['name']}，不支持该目的地。",
                   "destination_id")
    report.check_since(start, "request_required", "关键条件",
                       "日期、人数、出发地、预算、偏好与限制均已提供。")

    # --- 日期 ---
    start = len(report.issues)
    start_date = _parse_date(raw.get("start_date"))
    end_date = _parse_date(raw.get("end_date"))
    dates: list[date] = []
    if start_date is None:
        report.add("date_invalid", "error", "出行开始日期格式不正确。", "start_date")
    if end_date is None:
        report.add("date_invalid", "error", "出行结束日期格式不正确。", "end_date")
    if start_date and end_date:
        if end_date < start_date:
            report.add("date_order", "error", "结束日期早于开始日期。", "end_date",
                       "请调整日期顺序。")
        else:
            dates = _trip_dates(start_date, end_date)
            limits = data.catalog.get("limits", {})
            min_days = int(limits.get("days_min", 1))
            max_days = int(limits.get("days_max", 7))
            if not (min_days <= len(dates) <= max_days):
                report.add("date_span", "error",
                           f"当前版本支持 {min_days}–{max_days} 天行程，当前为 {len(dates)} 天。",
                           "end_date")
            if data.as_of and start_date < data.as_of:
                report.add("data_not_yet_valid", "error",
                           f"所选日期早于数据集适用起始日 {data.as_of.isoformat()}。", "start_date")
            if data.valid_until and end_date > data.valid_until:
                report.add("data_expired", "error",
                           f"所选日期超出数据集适用期（至 {data.valid_until.isoformat()}）。",
                           "end_date", "请更换日期或更新 data 中的教学数据。")
    report.check_since(start, "request_dates", "日期范围",
                       f"{dates[0].isoformat()} 至 {dates[-1].isoformat()}，共 {len(dates)} 天。"
                       if dates else "日期检查未通过。")

    # --- 人数 ---
    start = len(report.issues)
    travelers = _to_int(raw.get("travelers"))
    limits = data.catalog.get("limits", {})
    if travelers is None:
        report.add("travelers_invalid", "error", "出行人数必须是整数。", "travelers")
    else:
        low, high = int(limits.get("travelers_min", 1)), int(limits.get("travelers_max", 8))
        if not (low <= travelers <= high):
            report.add("travelers_range", "error",
                       f"当前版本支持 {low}–{high} 人，当前为 {travelers} 人。", "travelers")
    report.check_since(start, "request_travelers", "人数范围",
                       f"{travelers} 人。" if travelers else "人数检查未通过。")

    # --- 预算与包含类别 ---
    start = len(report.issues)
    budget = raw.get("budget")
    budget_amount = _to_float(budget.get("amount")) if isinstance(budget, dict) else None
    budget_basis = budget.get("basis") if isinstance(budget, dict) else None
    if budget_amount is None or budget_amount <= 0:
        report.add("budget_invalid", "error", "预算金额必须大于 0。", "budget.amount")
    if budget_basis not in ("total", "per_person"):
        report.add("budget_basis_invalid", "error",
                   "预算口径必须是“全团总预算”或“人均预算”。", "budget.basis")
    included = raw.get("included_categories")
    if not isinstance(included, list) or not included:
        report.add("included_missing", "error", "至少选择一项预算包含费用。",
                   "included_categories")
        included = []
    unknown_categories = [c for c in included if c not in CATEGORY_ORDER]
    if unknown_categories:
        report.add("included_unknown", "error",
                   f"未知的费用类别：{', '.join(map(str, unknown_categories))}。",
                   "included_categories")
    if not any(c in included for c in CATEGORY_ORDER):
        report.add("included_empty", "error", "预算包含费用不包含任何有效类别。",
                   "included_categories")
    report.check_since(start, "request_budget", "预算口径",
                       f"{'全团' if budget_basis == 'total' else '人均'}预算 ¥{budget_amount:,.0f}，"
                       f"包含 {len([c for c in included if c in CATEGORY_ORDER])} 类费用。"
                       if budget_amount else "预算检查未通过。")

    # --- 档位与交通方式 ---
    start = len(report.issues)
    pace_id = raw.get("pace")
    if pace_id not in data.catalog.get("pace_profiles", {}):
        report.add("pace_unknown", "error", f"未知的行程节奏：{pace_id}。", "pace")
    if raw.get("hotel_id") not in data.hotels:
        report.add("hotel_unknown", "error", "住宿档位不在教学数据中。", "hotel_id")
    if raw.get("dining_tier") not in data.dining:
        report.add("dining_unknown", "error", "餐饮档位不在教学数据中。", "dining_tier")
    if raw.get("transport_mode") not in data.transport.get("modes", {}):
        report.add("transport_mode_unknown", "error", "市内交通方式不在教学数据中。",
                   "transport_mode")
    report.check_since(start, "request_preferences", "偏好与档位",
                       "节奏、住宿、餐饮与交通档位有效。")

    # --- 出发地 ---
    start = len(report.issues)
    origin = data.origin(str(raw.get("origin_id") or ""))
    if origin is None:
        report.add("origin_unknown", "error", "出发地不在教学数据中。", "origin_id")
    report.check_since(start, "request_origin", "出发地",
                       f"{origin['name']}，城际往返约 ¥{origin['round_trip']['amount']:,.0f}/人。"
                       if origin else "出发地检查未通过。")

    # --- 必去、避开、闭馆 ---
    start = len(report.issues)
    must = raw.get("must_visit") or []
    avoid = raw.get("avoid") or []
    closed = raw.get("closed_poi_ids") or []
    if not isinstance(must, list) or not isinstance(avoid, list) or not isinstance(closed, list):
        report.add("lists_invalid", "error", "必去、避开或闭馆景点必须是列表。", "must_visit")
        must, avoid, closed = [], [], []
    unknown = [p for p in [*must, *avoid, *closed] if p not in data.attractions]
    if unknown:
        report.add("poi_unknown", "error",
                   f"以下景点不在教学数据中：{', '.join(sorted(set(map(str, unknown))))}。",
                   "must_visit")
    overlap = set(must) & set(avoid)
    if overlap:
        report.add("must_avoid_overlap", "error",
                   f"同一景点不能既必去又避开：{', '.join(sorted(overlap))}。", "must_visit")
    must_closed = set(must) & set(closed)
    if must_closed:
        report.add("must_closed", "error",
                   f"必去景点被标记为闭馆/不可用：{', '.join(sorted(must_closed))}。",
                   "must_visit", "请取消闭馆标记或移除该必去景点。")
    report.check_since(start, "request_pois", "必去与避开",
                       f"必去 {len(must)} 个，避开 {len(avoid)} 个，闭馆/不可用 {len(closed)} 个。")

    # --- 到达/离开时间与每日出发时间 ---
    start = len(report.issues)
    arrival = _parse_time(raw.get("arrival_time"))
    departure = _parse_time(raw.get("departure_time"))
    if arrival is None:
        report.add("arrival_invalid", "error", "第一天到达时间格式不正确。", "arrival_time")
    if departure is None:
        report.add("departure_invalid", "error", "最后一天离开时间格式不正确。", "departure_time")
    if arrival is not None and departure is not None and len(dates) == 1 and departure <= arrival:
        report.add("same_day_time", "error", "一日游的离开时间必须晚于到达时间。", "departure_time")
    day_starts = raw.get("day_start_times") or {}
    if not isinstance(day_starts, dict):
        report.add("day_start_invalid", "error", "每日出发时间必须是对象。", "day_start_times")
        day_starts = {}
    for key, value in day_starts.items():
        idx = _to_int(key)
        if idx is None or idx < 1 or idx > len(dates):
            report.add("day_start_key", "error", f"每日出发时间包含无效的天数：{key}。",
                       "day_start_times")
        if _parse_time(value) is None:
            report.add("day_start_value", "error", f"第 {key} 天的出发时间格式不正确。",
                       "day_start_times")
    report.check_since(start, "request_logistics", "到达与离开",
                       f"到达 {raw.get('arrival_time')}，离开 {raw.get('departure_time')}。")

    # --- 必去景点在日期内是否开放 ---
    start = len(report.issues)
    if dates and must:
        for poi_id in must:
            attraction = data.attraction(poi_id)
            if not attraction:
                continue
            open_dates = [d for d in dates if opening_for(attraction, d)["is_open"]]
            if not open_dates:
                report.add("must_unavailable", "error",
                           f"必去景点「{attraction['name']}」在所选日期内均闭馆或不可用。",
                           "must_visit", "请更换日期、取消闭馆标记或移除该必去景点。")
    report.check_since(start, "request_must_availability", "必去可达性",
                       "所有必去景点在行程日期内至少有一天可安排。")

    return report


def prepare_request(raw: dict[str, Any], data: TravelData) -> RequestContext:
    """把已经通过表单校验的 request 变成计算上下文。"""
    report = validate_request(raw, data)
    if not report.ok:
        raise RequestValidationError(report)

    start = _parse_date(raw["start_date"])
    end = _parse_date(raw["end_date"])
    assert start and end
    dates = _trip_dates(start, end)
    travelers = int(raw["travelers"])
    budget = raw["budget"]
    budget_amount = float(budget["amount"])
    budget_basis = str(budget["basis"])
    budget_total = budget_amount * travelers if budget_basis == "per_person" else budget_amount
    origin = data.origin(str(raw["origin_id"]))
    hotel = data.hotel(str(raw["hotel_id"]))
    dining = data.dining_tier(str(raw["dining_tier"]))
    assert origin and hotel and dining
    pace = data.catalog["pace_profiles"][str(raw["pace"])]
    rooms = _ceil_div(travelers, int(hotel.get("max_guests_per_room", 2)))
    nights = max(0, len(dates) - 1)
    day_starts: dict[int, int] = {}
    for key, value in (raw.get("day_start_times") or {}).items():
        idx = _to_int(key)
        parsed = _parse_time(value)
        if idx is not None and parsed is not None:
            day_starts[idx] = parsed
    return RequestContext(
        request=raw,
        dates=dates,
        travelers=travelers,
        origin=origin,
        hotel=hotel,
        dining=dining,
        pace=pace,
        budget_amount=budget_amount,
        budget_basis=budget_basis,
        budget_total=_money(budget_total),
        included=set(raw["included_categories"]),
        must_visit=list(raw.get("must_visit") or []),
        avoid=list(raw.get("avoid") or []),
        closed_poi_ids=list(raw.get("closed_poi_ids") or []),
        arrival=_parse_time(raw.get("arrival_time")) or 9 * 60,
        departure=_parse_time(raw.get("departure_time")) or 18 * 60,
        day_start_times=day_starts,
        nights=nights,
        rooms=rooms,
    )


# ---------------------------------------------------------------------------
# 开放时间与市内交通估算
# ---------------------------------------------------------------------------


def opening_for(attraction: dict, day: date) -> dict[str, Any]:
    """返回某天的开放状态。weekly 中 null 或 closed_weekdays 均表示闭馆。"""
    iso = day.isoformat()
    weekday_key, weekday_label = _weekday(day)
    opening = attraction.get("opening") or {}
    special = opening.get("special_closures") or []
    if iso in special:
        return {
            "is_open": False,
            "reason": f"{iso} 为数据中标注的临时闭馆日",
            "weekday": weekday_label,
        }
    if weekday_key in (opening.get("closed_weekdays") or []):
        return {
            "is_open": False,
            "reason": f"{weekday_label}闭馆",
            "weekday": weekday_label,
        }
    slot = (opening.get("weekly") or {}).get(weekday_key)
    if not slot or len(slot) != 2:
        return {
            "is_open": False,
            "reason": f"{weekday_label}无开放时段",
            "weekday": weekday_label,
        }
    open_minutes = _parse_time(slot[0])
    close_minutes = _parse_time(slot[1])
    if open_minutes is None or close_minutes is None or close_minutes <= open_minutes:
        return {
            "is_open": False,
            "reason": f"{weekday_label}开放时间数据无效",
            "weekday": weekday_label,
        }
    last_entry = _parse_time(opening.get("last_entry")) if opening.get("last_entry") else None
    return {
        "is_open": True,
        "reason": "",
        "weekday": weekday_label,
        "open": slot[0],
        "close": slot[1],
        "open_minutes": open_minutes,
        "close_minutes": close_minutes,
        "last_entry": opening.get("last_entry"),
        "last_entry_minutes": last_entry,
    }


def _transit_option(from_node: str, to_node: str, travelers: int,
                    requested_mode: str, data: TravelData) -> dict[str, Any]:
    nodes = data.nodes
    if from_node not in nodes or to_node not in nodes:
        raise ValueError(f"交通节点不存在：{from_node} -> {to_node}")
    a, b = nodes[from_node], nodes[to_node]
    if from_node == to_node:
        return {
            "mode": requested_mode if requested_mode in ("public", "taxi") else "public",
            "from": from_node,
            "to": to_node,
            "from_name": a.get("name", from_node),
            "to_name": b.get("name", to_node),
            "distance_km": 0.0,
            "minutes": 0,
            "fare": {"amount": 0.0, "unit": "per_group", "charge": "per_ride",
                     "vehicles": 1, "formula": "同一地点，无需交通"},
        }

    straight = _haversine_km(float(a["lat"]), float(a["lon"]),
                             float(b["lat"]), float(b["lon"]))
    modes = data.transport.get("modes", {})
    planning = data.transport.get("planning", {})
    buffer = float(planning.get("walking_and_waiting_buffer_minutes", 5))

    options: list[dict[str, Any]] = []
    for mode in ("public", "taxi"):
        profile = modes.get(mode)
        if not profile:
            continue
        distance = straight * float(profile.get("detour_factor", 1.3))
        minutes = _round5(
            float(profile.get("fixed_minutes", 5))
            + distance / max(1.0, float(profile.get("speed_kmh", 20))) * 60.0
            + buffer
        )
        fare = profile.get("fare", {})
        base = float(fare.get("base", 0))
        per_km = float(fare.get("per_km", 0))
        minimum = float(fare.get("minimum", 0))
        maximum = fare.get("maximum")
        raw_fare = max(minimum, base + per_km * distance)
        if maximum is not None:
            raw_fare = min(raw_fare, float(maximum))
        if mode == "public":
            vehicles = 1
            amount = raw_fare * travelers
            formula = f"{travelers} 人 × ¥{raw_fare:.2f}/人/次"
        else:
            seats = max(1, int(profile.get("seats_per_vehicle", 4)))
            vehicles = _ceil_div(travelers, seats)
            amount = raw_fare * vehicles
            formula = f"{vehicles} 车 × ¥{raw_fare:.2f}/车/次"
        options.append({
            "mode": mode,
            "from": from_node,
            "to": to_node,
            "from_name": a.get("name", from_node),
            "to_name": b.get("name", to_node),
            "distance_km": round(distance, 2),
            "minutes": minutes,
            "fare": {
                "amount": _money(amount),
                "unit": "per_person" if mode == "public" else "per_group",
                "charge": "per_ride",
                "vehicles": vehicles,
                "formula": formula,
            },
        })

    if not options:
        raise ValueError("没有可用的市内交通参数")
    if requested_mode == "mixed":
        # 先比较总价；差价小于 1 元时选择更快的打车，避免为了 0.5 元多花半小时。
        options.sort(key=lambda o: (o["fare"]["amount"], o["minutes"]))
        chosen = options[0]
        if len(options) > 1 and abs(options[0]["fare"]["amount"] - options[1]["fare"]["amount"]) <= 1:
            chosen = min(options[:2], key=lambda o: o["minutes"])
        return chosen
    if requested_mode not in ("public", "taxi"):
        raise ValueError(f"不支持的交通方式：{requested_mode}")
    return next(o for o in options if o["mode"] == requested_mode)


def estimate_transit(from_node: str, to_node: str, travelers: int,
                     requested_mode: str, data: TravelData) -> dict[str, Any]:
    """公开的交通估算函数，供 planner 与 validator 共用。"""
    return _transit_option(from_node, to_node, travelers, requested_mode, data)


# ---------------------------------------------------------------------------
# 费用计算
# ---------------------------------------------------------------------------


def _status_of(items: Iterable[str]) -> str:
    values = list(items)
    if "pending" in values:
        return "pending"
    if "estimated" in values:
        return "estimated"
    return "verified"


def calculate_costs(ctx: RequestContext, plan: dict[str, Any], data: TravelData) -> dict[str, Any]:
    """把 plan 中的人/次/晚换算成统一的全团预算口径。"""
    lines: list[dict[str, Any]] = []
    days = plan.get("days") or []

    # 1) 门票：按人次/团次 × 访问次数
    attraction_count = 0
    for day in days:
        for item in day.get("items") or []:
            if item.get("type") != "attraction":
                continue
            attraction_count += 1
            poi = data.attraction(str(item.get("poi_id")))
            if not poi:
                continue
            ticket = poi.get("ticket") or {}
            unit_amount = float(ticket.get("amount", 0) or 0)
            unit = ticket.get("unit", "per_person")
            quantity = ctx.travelers if unit == "per_person" else 1
            amount = unit_amount * quantity
            lines.append({
                "id": f"ticket_{poi['id']}_{attraction_count}",
                "category": "tickets",
                "label": f"{poi['name']}门票",
                "quantity": quantity,
                "unit_amount": _money(unit_amount),
                "unit": unit,
                "charge": ticket.get("charge", "per_visit"),
                "amount": _money(amount),
                "included": "tickets" in ctx.included,
                "status": ticket.get("verification", poi.get("verification", "estimated")),
                "source_id": poi.get("source_id"),
                "formula": (
                    f"{quantity} 人 × ¥{unit_amount:,.2f}/人 × 1 次"
                    if unit == "per_person"
                    else f"¥{unit_amount:,.2f}/团 × 1 次"
                ),
                "note": ticket.get("includes", ""),
            })

    # 2) 住宿：房间数 × 晚数
    price = ctx.hotel.get("price") or {}
    room_price = float(price.get("amount", 0) or 0)
    lodging_amount = room_price * ctx.rooms * ctx.nights
    lines.append({
        "id": "lodging",
        "category": "lodging",
        "label": f"{ctx.hotel['name']}（{ctx.rooms} 间 × {ctx.nights} 晚）",
        "quantity": ctx.rooms * ctx.nights,
        "unit_amount": _money(room_price),
        "unit": "per_room_per_night",
        "charge": "per_night",
        "amount": _money(lodging_amount),
        "included": "lodging" in ctx.included,
        "status": ctx.hotel.get("verification", "estimated"),
        "source_id": ctx.hotel.get("source_id"),
        "formula": f"{ctx.rooms} 间 × {ctx.nights} 晚 × ¥{room_price:,.2f}/间/晚",
        "note": "含早餐" if ctx.hotel.get("breakfast_included") else "不含早餐",
    })

    # 3) 餐饮：人 × 餐次
    meal_counts = ctx.meal_counts()
    meal_labels = {"lunch": "午餐", "dinner": "晚餐", "breakfast": "早餐"}
    for meal in ("lunch", "dinner", "breakfast"):
        count_days = meal_counts.get(meal, 0)
        if meal == "breakfast":
            if ctx.hotel.get("breakfast_included"):
                continue
        if count_days <= 0:
            continue
        unit_amount = float(ctx.dining.get(meal, 0) or 0)
        quantity = ctx.travelers * count_days
        amount = unit_amount * quantity
        lines.append({
            "id": f"meal_{meal}",
            "category": "meals",
            "label": f"{meal_labels[meal]}估算（{ctx.dining.get('label', '')}）",
            "quantity": quantity,
            "unit_amount": _money(unit_amount),
            "unit": "per_person_per_meal",
            "charge": "per_meal",
            "amount": _money(amount),
            "included": "meals" in ctx.included,
            "status": ctx.dining.get("verification", "estimated"),
            "source_id": ctx.dining.get("source_id"),
            "formula": f"{ctx.travelers} 人 × {count_days} 餐 × ¥{unit_amount:,.2f}/人/餐",
            "note": "不锁定餐厅，不含酒水",
        })

    # 4) 市内交通：按 plan 中的每段行程重新估算，不直接相信 plan 里的金额
    transit_groups: dict[str, dict[str, Any]] = {}
    for day in days:
        for item in day.get("items") or []:
            if item.get("type") != "transit":
                continue
            mode = str(item.get("mode") or "public")
            if mode not in ("public", "taxi"):
                mode = "public"
            try:
                estimate = _transit_option(str(item.get("from")), str(item.get("to")),
                                           ctx.travelers, mode, data)
            except ValueError:
                continue
            group = transit_groups.setdefault(
                mode, {"amount": 0.0, "segments": 0, "minutes": 0,
                       "details": [], "source_id": data.transport.get("source_id")}
            )
            group["amount"] += float(estimate["fare"]["amount"])
            group["segments"] += 1
            group["minutes"] += int(estimate["minutes"])
            group["details"].append({
                "from": estimate["from_name"],
                "to": estimate["to_name"],
                "minutes": estimate["minutes"],
                "amount": estimate["fare"]["amount"],
            })
    if not transit_groups:
        transit_groups["public"] = {"amount": 0.0, "segments": 0, "minutes": 0,
                                    "details": [], "source_id": data.transport.get("source_id")}
    for mode, group in transit_groups.items():
        label = "公共交通" if mode == "public" else "打车"
        lines.append({
            "id": f"transit_{mode}",
            "category": "local_transport",
            "label": f"市内交通 · {label}（{group['segments']} 段）",
            "quantity": group["segments"],
            "unit_amount": _money(group["amount"] / max(1, group["segments"])),
            "unit": "per_person" if mode == "public" else "per_group",
            "charge": "per_ride",
            "amount": _money(group["amount"]),
            "included": "local_transport" in ctx.included,
            "status": "estimated",
            "source_id": group.get("source_id"),
            "formula": f"{group['segments']} 段合计，按人数/车次与距离估算",
            "note": f"共约 {group['minutes']} 分钟",
            "details": group["details"],
        })

    # 5) 城际交通：往返人均
    intercity = ctx.origin.get("round_trip") or {}
    intercity_unit = float(intercity.get("amount", 0) or 0)
    intercity_amount = intercity_unit * ctx.travelers
    lines.append({
        "id": "intercity",
        "category": "intercity",
        "label": f"城际往返 · {ctx.origin['name']} → 大连",
        "quantity": ctx.travelers,
        "unit_amount": _money(intercity_unit),
        "unit": "per_person",
        "charge": "round_trip",
        "amount": _money(intercity_amount),
        "included": "intercity" in ctx.included,
        "status": ctx.origin.get("verification", "estimated"),
        "source_id": ctx.origin.get("source_id"),
        "formula": f"{ctx.travelers} 人 × ¥{intercity_unit:,.2f}/人（往返）",
        "note": ctx.origin.get("gateway_name", ""),
    })

    # 按类别排序
    order = {cat: i for i, cat in enumerate(CATEGORY_ORDER)}
    lines.sort(key=lambda line: (order.get(line["category"], 99), line["id"]))

    included_total = _money(sum(line["amount"] for line in lines if line["included"]))
    all_total = _money(sum(line["amount"] for line in lines))
    remaining = _money(ctx.budget_total - included_total)
    excluded_total = _money(sum(line["amount"] for line in lines if not line["included"]))
    categories: list[dict[str, Any]] = []
    for cat in CATEGORY_ORDER:
        cat_lines = [line for line in lines if line["category"] == cat]
        categories.append({
            "id": cat,
            "label": CATEGORY_LABELS[cat],
            "amount": _money(sum(line["amount"] for line in cat_lines)),
            "included": cat in ctx.included,
            "included_amount": _money(sum(line["amount"] for line in cat_lines if line["included"])),
        })

    if ctx.budget_basis == "per_person":
        scope = f"人均预算 ¥{ctx.budget_amount:,.2f} × {ctx.travelers} 人 = 全团上限 ¥{ctx.budget_total:,.2f}"
    else:
        scope = f"全团总预算 ¥{ctx.budget_total:,.2f}"

    return {
        "currency": data.catalog.get("currency", "CNY"),
        "currency_symbol": data.catalog.get("currency_symbol", "¥"),
        "budget_amount": _money(ctx.budget_amount),
        "budget_basis": ctx.budget_basis,
        "budget_basis_label": "全团总预算" if ctx.budget_basis == "total" else "人均预算",
        "budget_total": _money(ctx.budget_total),
        "scope_note": scope,
        "included_categories": sorted(ctx.included, key=lambda c: order.get(c, 99)),
        "included_total": included_total,
        "excluded_total": excluded_total,
        "all_total": all_total,
        "per_person_included": _money(included_total / max(1, ctx.travelers)),
        "per_person_all": _money(all_total / max(1, ctx.travelers)),
        "remaining": remaining,
        "shortfall": _money(max(0.0, included_total - ctx.budget_total)),
        "budget_ok": remaining >= -0.01,
        "categories": categories,
        "lines": lines,
        "rooms": ctx.rooms,
        "nights": ctx.nights,
        "meal_counts": meal_counts,
        "note": "只把用户勾选的费用类别计入预算合计；未勾选类别仍列出，便于看清总花费。",
    }


def costs_for_plan(request: dict[str, Any], plan: dict[str, Any],
                   data: TravelData) -> dict[str, Any]:
    ctx = prepare_request(request, data)
    return calculate_costs(ctx, plan, data)


# ---------------------------------------------------------------------------
# 行程校验
# ---------------------------------------------------------------------------


def validate_plan(plan: Any, data: TravelData) -> Report:
    """对已编译的 plan 做全量检查，并把复算费用放入 report.costs。"""
    report = Report()
    if not isinstance(plan, dict):
        report.add("plan_missing", "error", "没有可校验的行程方案。", "plan")
        report.add_check("plan_schema", "方案结构", "fail", "没有可校验的行程方案。")
        return report

    raw = plan.get("request")
    request_report = validate_request(raw, data)
    report.merge(request_report, prefix="request_")
    if not request_report.ok:
        report.add_check("plan_blocked", "方案校验前置条件", "fail",
                         "出行需求本身未通过校验，无法继续检查行程。")
        return report
    try:
        ctx = prepare_request(raw, data)
    except RequestValidationError:
        report.add_check("plan_blocked", "方案校验前置条件", "fail",
                         "出行需求无法转换为计算上下文。")
        return report

    days = plan.get("days")
    # --- 结构 ---
    start = len(report.issues)
    if not isinstance(days, list) or not days:
        report.add("plan_days_missing", "error", "方案没有按天组织行程。", "days")
        days = []
    seen_dates: set[str] = set()
    for idx, day in enumerate(days, start=1):
        if not isinstance(day, dict):
            report.add("plan_day_invalid", "error", f"第 {idx} 天不是有效的行程对象。", "days")
            continue
        if not day.get("items"):
            report.add("plan_day_empty", "error", f"第 {idx} 天没有任何安排。", "days")
        day_date = _parse_date(day.get("date"))
        if day_date is None:
            report.add("plan_day_date", "error", f"第 {idx} 天缺少有效日期。", "days")
        elif day["date"] in seen_dates:
            report.add("plan_day_duplicate", "error", f"日期 {day['date']} 重复出现。", "days")
        else:
            seen_dates.add(day["date"])
    report.check_since(start, "plan_schema", "方案结构",
                       f"共 {len(days)} 天，每天均有具体安排。")

    start = len(report.issues)
    expected_dates = [d.isoformat() for d in ctx.dates]
    actual_dates = [day.get("date") for day in days if isinstance(day, dict)]
    if actual_dates != expected_dates:
        missing = sorted(set(expected_dates) - set(map(str, actual_dates)))
        extra = sorted(set(map(str, actual_dates)) - set(expected_dates))
        detail = "行程日期必须与请求中的日期逐日一致。"
        if missing:
            detail += f" 缺少：{', '.join(missing)}。"
        if extra:
            detail += f" 多出：{', '.join(extra)}。"
        report.add("plan_dates_mismatch", "error", detail, "days")
    report.check_since(start, "plan_dates", "日期对应",
                       "行程日期与请求逐日一致。")

    # --- 结构/时间/开放/交通/到达离开 ---
    start = len(report.issues)
    time_errors = 0
    opening_errors = 0
    transit_errors = 0
    logistics_errors = 0
    for day_index, day in enumerate(days, start=1):
        if not isinstance(day, dict):
            continue
        day_date = _parse_date(day.get("date")) or (ctx.dates[day_index - 1]
                                                    if day_index - 1 < len(ctx.dates) else None)
        if day_date is None:
            continue
        items = day.get("items") or []
        if day_index == 1 and items:
            first_start = _parse_time(items[0].get("start")) if isinstance(items[0], dict) else None
            if first_start is not None and first_start < ctx.arrival:
                report.add("before_arrival", "error",
                           f"第一天第一项 {_fmt_time(first_start)} 开始，早于到达时间 "
                           f"{_fmt_time(ctx.arrival)}。", "items",
                           "请从到达时间开始安排接驳。")
                logistics_errors += 1
        if items and ctx.day_start_times.get(day_index):
            first_start = _parse_time(items[0].get("start")) if isinstance(items[0], dict) else None
            requested = ctx.day_start_times[day_index]
            if first_start is not None and first_start < requested:
                report.add("before_requested_start", "error",
                           f"第 {day_index} 天 {_fmt_time(first_start)} 就开始，早于要求的 "
                           f"{_fmt_time(requested)} 出发时间。", "items",
                           "请把当天第一项及后续安排整体后移。")
                logistics_errors += 1
        last_end = -1
        cursor: str | None = None
        if day_index == 1 and not ctx.origin.get("is_local"):
            cursor = ctx.origin.get("gateway_node")
        elif day_index == 1:
            cursor = ctx.hotel.get("node_id")
        else:
            cursor = ctx.hotel.get("node_id")
        prev_item: dict | None = None
        attraction_count = 0
        seen_pois: set[str] = set()
        day_last_end = -1
        for item_index, item in enumerate(items):
            if not isinstance(item, dict):
                report.add("item_invalid", "error",
                           f"第 {day_index} 天第 {item_index + 1} 项不是有效对象。", "items")
                continue
            item_type = item.get("type")
            item_start = _parse_time(item.get("start"))
            item_end = _parse_time(item.get("end"))
            if item_start is None or item_end is None:
                report.add("item_time_invalid", "error",
                           f"第 {day_index} 天第 {item_index + 1} 项缺少有效起止时间。", "items")
                continue
            if item_end < item_start:
                report.add("item_time_reverse", "error",
                           f"第 {day_index} 天第 {item_index + 1} 项结束时间早于开始时间。",
                           "items")
                time_errors += 1
            if last_end >= 0 and item_start < last_end:
                report.add("time_overlap", "error",
                           f"第 {day_index} 天存在时间重叠：{_fmt_time(item_start)} 早于上一项结束 "
                           f"{_fmt_time(last_end)}。", "items")
                time_errors += 1
            last_end = max(last_end, item_end)
            day_last_end = max(day_last_end, item_end)

            if item_type == "attraction":
                attraction_count += 1
                poi_id = str(item.get("poi_id"))
                poi = data.attraction(poi_id)
                if poi is None:
                    report.add("poi_unknown_in_plan", "error",
                               f"第 {day_index} 天安排了数据中不存在的景点：{poi_id}。", "items")
                    continue
                if cursor and cursor != poi_id:
                    report.add("missing_transit", "error",
                               f"从「{data.nodes.get(cursor, {}).get('name', cursor)}」到"
                               f"「{poi['name']}」之间缺少交通衔接。", "items")
                    transit_errors += 1
                if prev_item and prev_item.get("type") == "transit" and prev_item.get("to") != poi_id:
                    report.add("transit_wrong_target", "error",
                               f"交通衔接到达地点与「{poi['name']}」不一致。", "items")
                    transit_errors += 1
                cursor = poi_id
                opening = opening_for(poi, day_date)
                if not opening.get("is_open"):
                    report.add("poi_closed", "error",
                               f"「{poi['name']}」在 {day_date.isoformat()} 不可安排："
                               f"{opening.get('reason', '闭馆')}。", "items",
                               "请更换日期或删除该景点后重排。")
                    opening_errors += 1
                else:
                    open_min = int(opening["open_minutes"])
                    close_min = int(opening["close_minutes"])
                    last_entry = opening.get("last_entry_minutes")
                    if item_start < open_min:
                        report.add("before_opening", "error",
                                   f"「{poi['name']}」{_fmt_time(item_start)} 到达，早于开放时间 "
                                   f"{opening['open']}。", "items")
                        opening_errors += 1
                    if item_end > close_min:
                        report.add("after_closing", "error",
                                   f"「{poi['name']}」安排在 {_fmt_time(item_end)} 结束，超过闭馆时间 "
                                   f"{opening['close']}。", "items")
                        opening_errors += 1
                    if last_entry is not None and item_start > int(last_entry):
                        report.add("after_last_entry", "error",
                                   f"「{poi['name']}」{_fmt_time(item_start)} 才入场，晚于最后入场时间 "
                                   f"{opening.get('last_entry')}。", "items")
                        opening_errors += 1
                duration = item_end - item_start
                visit = poi.get("visit") or {}
                min_duration = int(visit.get("min_minutes", 0))
                max_duration = int(visit.get("max_minutes", 24 * 60))
                if duration < min_duration:
                    report.add("stay_short", "warning",
                               f"「{poi['name']}」只安排 {duration} 分钟，短于建议下限 "
                               f"{min_duration} 分钟。", "items")
                if duration > max_duration:
                    report.add("stay_long", "warning",
                               f"「{poi['name']}」安排 {duration} 分钟，长于建议上限 "
                               f"{max_duration} 分钟。", "items")
                if poi_id in seen_pois:
                    report.add("poi_duplicate", "warning",
                               f"第 {day_index} 天重复安排了「{poi['name']}」。", "items")
                seen_pois.add(poi_id)
            elif item_type == "transit":
                from_node = str(item.get("from"))
                to_node = str(item.get("to"))
                if from_node not in data.nodes or to_node not in data.nodes:
                    report.add("transit_node_unknown", "error",
                               f"交通段包含未知节点：{from_node} → {to_node}。", "items")
                    transit_errors += 1
                    continue
                if cursor and cursor != from_node:
                    report.add("transit_chain", "error",
                               f"交通衔接断开：上一地点为 {cursor}，本段却从 {from_node} 出发。",
                               "items")
                    transit_errors += 1
                try:
                    expected = _transit_option(from_node, to_node, ctx.travelers,
                                               str(item.get("mode") or "public"), data)
                except ValueError as exc:
                    report.add("transit_estimate_error", "error", str(exc), "items")
                    transit_errors += 1
                    continue
                scheduled = item_end - item_start
                if scheduled + 2 < int(expected["minutes"]):
                    report.add("transit_too_short", "error",
                               f"{expected['from_name']} → {expected['to_name']} 只留 "
                               f"{scheduled} 分钟，按当前参数至少需要 {expected['minutes']} 分钟。",
                               "items")
                    time_errors += 1
                    transit_errors += 1
                fare = item.get("fare") or {}
                stated = _to_float(fare.get("amount"))
                if stated is not None and abs(stated - float(expected["fare"]["amount"])) > 1:
                    report.add("transit_fare_mismatch", "warning",
                               f"{expected['from_name']} → {expected['to_name']} 的计划金额 "
                               f"¥{stated:.2f} 与复算金额 ¥{expected['fare']['amount']:.2f} 不一致。",
                               "items")
                cursor = to_node
                prev_item = item
                continue
            else:
                report.add("item_type_unknown", "warning",
                           f"第 {day_index} 天存在未知类型安排：{item_type}。", "items")
            prev_item = item

        # 当天的收尾位置
        if day_index < len(days):
            if cursor != ctx.hotel.get("node_id"):
                report.add("not_return_hotel", "error",
                           f"第 {day_index} 天结束时不在住宿地，缺少返回酒店的交通或安排。",
                           "items")
                logistics_errors += 1
                transit_errors += 1
        else:
            if not ctx.origin.get("is_local"):
                gateway = ctx.origin.get("gateway_node")
                if cursor != gateway:
                    report.add("not_return_gateway", "error",
                               f"最后一天结束时没有到达 {ctx.origin.get('gateway_name')}，"
                               "无法衔接返程。", "items")
                    logistics_errors += 1
                    transit_errors += 1
                else:
                    available = ctx.departure - int(
                        data.transport.get("planning", {}).get("departure_station_buffer_minutes", 90)
                    )
                    if day_last_end > available:
                        report.add("departure_too_late", "error",
                                   f"最后一项 {_fmt_time(day_last_end)} 才到"
                                   f"{ctx.origin.get('gateway_name')}，距离 { _fmt_time(ctx.departure) } "
                                   f"离开不足 90 分钟进站缓冲。", "items",
                                   "请减少最后一天的景点或提前离开时间。")
                        logistics_errors += 1
            else:
                if cursor != ctx.hotel.get("node_id"):
                    report.add("local_end_unclear", "warning",
                               "本地行程最后一天没有回到住宿地，请确认返程安排。", "items")

        if attraction_count > int(ctx.pace.get("max_attractions_per_day", 99)):
            report.add("pace_over", "warning",
                       f"第 {day_index} 天安排了 {attraction_count} 个景点，超过「"
                       f"{ctx.pace.get('label', '')}」节奏建议的 "
                       f"{ctx.pace.get('max_attractions_per_day')} 个。", "items",
                       "可以减少一个景点或改成更紧凑的节奏。")
        pace_end = _parse_time(ctx.pace.get("day_end"))
        if pace_end and day_last_end > pace_end:
            report.add("day_too_long", "warning",
                       f"第 {day_index} 天到 {_fmt_time(day_last_end)} 才结束，超过所选节奏的"
                       f"建议结束时间 {ctx.pace.get('day_end')}。", "items")

    report.add_check(
        "plan_time", "时间先后",
        "fail" if time_errors else "pass",
        f"发现 {time_errors} 处时间顺序/重叠问题。" if time_errors
        else "所有安排首尾相接，没有时间重叠。",
    )
    report.add_check(
        "plan_opening", "开放时间",
        "fail" if opening_errors else "pass",
        f"发现 {opening_errors} 处开放时间冲突。" if opening_errors
        else "所有景点都在开放时段内，且未超过最后入场时间。",
    )
    report.add_check(
        "plan_transit", "交通衔接",
        "fail" if transit_errors else "pass",
        f"发现 {transit_errors} 处交通衔接问题。" if transit_errors
        else "景点之间及往返住宿/车站均有交通段，耗时满足估算。",
    )
    report.add_check(
        "plan_logistics", "到达与离开",
        "fail" if logistics_errors else "pass",
        f"发现 {logistics_errors} 处到达/返程衔接问题。" if logistics_errors
        else "第一天从到达时刻开始，最后一天预留了返程进站缓冲。",
    )

    # --- 必去/避开/节奏 ---
    start = len(report.issues)
    visited: list[str] = []
    for day in days:
        for item in (day.get("items") or []) if isinstance(day, dict) else []:
            if item.get("type") == "attraction" and item.get("poi_id"):
                visited.append(str(item["poi_id"]))
    visited_set = set(visited)
    for poi_id in ctx.must_visit:
        if poi_id not in visited_set:
            name = data.attraction(poi_id)["name"] if data.attraction(poi_id) else poi_id
            report.add("must_missing", "error", f"必去景点「{name}」没有出现在行程中。",
                       "must_visit", "请重新安排该景点，或先取消必去条件。")
    for poi_id in ctx.avoid:
        if poi_id in visited_set:
            name = data.attraction(poi_id)["name"] if data.attraction(poi_id) else poi_id
            report.add("avoid_violated", "error", f"行程安排了已避开的景点「{name}」。",
                       "avoid", "请删除该景点并重新安排。")
    for poi_id in ctx.closed_poi_ids:
        if poi_id in visited_set:
            name = data.attraction(poi_id)["name"] if data.attraction(poi_id) else poi_id
            report.add("closed_violated", "error", f"行程安排了标记为闭馆/不可用的「{name}」。",
                       "closed_poi_ids")
    report.check_since(start, "plan_constraints", "必去与避开",
                       f"必去 {len(ctx.must_visit)} 个全部在行程中，避开与闭馆景点未出现。")

    pace_issues = [i for i in report.issues if i.code == "pace_over"]
    report.add_check(
        "plan_pace", "每日节奏",
        "warn" if pace_issues else "pass",
        pace_issues[0].message if pace_issues else "每天景点数量符合所选节奏。",
    )

    # --- 预算 ---
    start = len(report.issues)
    costs = calculate_costs(ctx, plan, data)
    report.costs = costs
    if not costs["budget_ok"]:
        report.add("budget_over", "error",
                   f"纳入预算的费用合计 ¥{costs['included_total']:,.2f}，超过"
                   f"预算上限 ¥{costs['budget_total']:,.2f}，超出 "
                   f"¥{costs['shortfall']:,.2f}。", "budget",
                   "可以提高预算、减少景点、降低住宿/餐饮档位，或取消某些必去条件。")
        report.unmet.append({
            "code": "budget_over",
            "message": f"预算不足 ¥{costs['shortfall']:,.2f}",
            "detail": f"当前纳入预算 ¥{costs['included_total']:,.2f} / 上限 ¥{costs['budget_total']:,.2f}",
        })
    report.check_since(start, "plan_budget", "预算口径",
                       f"纳入预算 ¥{costs['included_total']:,.2f} / 上限 "
                       f"¥{costs['budget_total']:,.2f}，剩余 ¥{costs['remaining']:,.2f}。")

    # --- 数据来源与时效 ---
    start = len(report.issues)
    pending_messages: list[str] = []
    for poi_id in dict.fromkeys(visited):
        poi = data.attraction(poi_id)
        if not poi:
            continue
        source = data.source(str(poi.get("source_id")))
        if source is None:
            report.add("source_missing", "warning",
                       f"「{poi['name']}」缺少来源记录。", "source_id")
        if data.valid_until and any(d > data.valid_until for d in ctx.dates):
            report.add("data_expired_plan", "error",
                       "行程日期超出教学数据适用期，不能把结果当作可用方案。", "dates")
        for msg in poi.get("pending") or []:
            pending_messages.append(f"{poi['name']}：{msg}")
    for msg in ctx.hotel.get("pending") or []:
        pending_messages.append(f"{ctx.hotel['name']}：{msg}")
    for msg in ctx.origin.get("pending") or []:
        pending_messages.append(f"{ctx.origin['name']}：{msg}")
    if pending_messages:
        report.add("pending_info", "info",
                   f"有 {len(pending_messages)} 条信息需要在出行前确认。", "pending",
                   "可在方案页的“待确认”区域查看。")
    report.check_since(start, "plan_sources", "数据来源与时效",
                       "所有景点都有来源记录，行程日期在数据适用期内。")

    # 把待确认信息挂在报告上，app 会取用
    report.pending = pending_messages  # type: ignore[attr-defined]
    if report.errors:
        report.add_check("plan_final", "综合结论", "fail",
                         f"发现 {len(report.errors)} 个未通过项，方案不能确认。")
    elif report.warnings:
        report.add_check("plan_final", "综合结论", "warn",
                         f"硬性约束通过，但有 {len(report.warnings)} 个提醒。")
    else:
        report.add_check("plan_final", "综合结论", "pass",
                         "预算、时间、开放、交通、必去/避开与数据时效全部通过。")
    return report


def evaluate_plan(plan: dict[str, Any], data: TravelData) -> dict[str, Any]:
    report = validate_plan(plan, data)
    return {
        "report": report.to_dict(),
        "costs": report.costs or {},
        "ok": report.ok,
    }


# ---------------------------------------------------------------------------
# 不可行条件与取舍
# ---------------------------------------------------------------------------


def _meal_days_proxy(raw: dict[str, Any], data: TravelData) -> int:
    try:
        ctx = prepare_request(raw, data)
        return ctx.meal_counts()["lunch"] + ctx.meal_counts()["dinner"]
    except RequestValidationError:
        return 0


def estimate_minimum_budget(raw: dict[str, Any], data: TravelData) -> dict[str, Any]:
    """估算在请求包含的费用类别下的理论下界。

    这是“下界”而不是最终报价：它只计必去景点门票、必要住宿（选用最便宜档位）、
    基础餐饮、城际交通；市内交通按 0 处理。用来快速发现明显不可能满足的预算。
    """
    try:
        ctx = prepare_request(raw, data)
    except RequestValidationError as exc:
        return {"amount": None, "components": [], "error": "请求未通过校验",
                "report": exc.report.to_dict()}
    components: list[dict[str, Any]] = []
    if "tickets" in ctx.included:
        for poi_id in ctx.must_visit:
            poi = data.attraction(poi_id)
            if not poi:
                continue
            ticket = poi.get("ticket") or {}
            amount = float(ticket.get("amount", 0) or 0)
            quantity = ctx.travelers if ticket.get("unit") == "per_person" else 1
            components.append({
                "label": f"必去 · {poi['name']}门票",
                "amount": _money(amount * quantity),
                "detail": f"{quantity} × ¥{amount:,.2f}",
            })
    if "lodging" in ctx.included and ctx.nights > 0:
        cheapest = min(data.hotels.values(), key=lambda h: float(h["price"]["amount"]))
        rooms = _ceil_div(ctx.travelers, int(cheapest.get("max_guests_per_room", 2)))
        amount = float(cheapest["price"]["amount"]) * rooms * ctx.nights
        components.append({
            "label": f"必要住宿 · {cheapest['name']}",
            "amount": _money(amount),
            "detail": f"{rooms} 间 × {ctx.nights} 晚（已选最低档）",
        })
    if "meals" in ctx.included:
        cheapest_dining = min(data.dining.values(),
                              key=lambda t: float(t.get("lunch", 0)) + float(t.get("dinner", 0)))
        counts = ctx.meal_counts()
        amount = (
            float(cheapest_dining.get("lunch", 0)) * counts["lunch"]
            + float(cheapest_dining.get("dinner", 0)) * counts["dinner"]
        ) * ctx.travelers
        if amount > 0:
            components.append({
                "label": f"基础餐饮 · {cheapest_dining['label']}",
                "amount": _money(amount),
                "detail": f"{ctx.travelers} 人 × {counts['lunch'] + counts['dinner']} 餐（最低档）",
            })
    if "intercity" in ctx.included:
        amount = float(ctx.origin["round_trip"]["amount"]) * ctx.travelers
        components.append({
            "label": f"城际往返 · {ctx.origin['name']}",
            "amount": _money(amount),
            "detail": f"{ctx.travelers} 人 × ¥{ctx.origin['round_trip']['amount']:,}/人",
        })
    amount = _money(sum(c["amount"] for c in components))
    shortfall = _money(max(0.0, amount - ctx.budget_total))
    return {
        "amount": amount,
        "budget_total": ctx.budget_total,
        "shortfall": shortfall,
        "components": components,
        "note": "这是理论下界，未包含市内交通、可选景点和档位升级；实际方案通常高于此数。",
        "suggested_budget": int(math.ceil(amount / 10.0) * 10) if amount else ctx.budget_total,
        "budget_basis": ctx.budget_basis,
        "travelers": ctx.travelers,
    }


def find_unmet_conditions(raw: dict[str, Any], data: TravelData) -> list[dict[str, Any]]:
    """在不生成 plan 的情况下，提前找出明确不可行的条件。"""
    report = validate_request(raw, data)
    unmet: list[dict[str, Any]] = []
    for issue in report.errors:
        unmet.append({
            "code": issue.code,
            "message": issue.message,
            "suggestion": issue.suggestion,
        })
    if report.ok:
        ctx = prepare_request(raw, data)
        for poi_id in ctx.must_visit:
            poi = data.attraction(poi_id)
            if not poi:
                continue
            if not any(opening_for(poi, d)["is_open"] for d in ctx.dates):
                unmet.append({
                    "code": "must_unavailable",
                    "message": f"必去景点「{poi['name']}」在行程日期内闭馆/不可用。",
                    "suggestion": "更换日期、取消闭馆标记或移除该必去景点。",
                })
        minimum = estimate_minimum_budget(raw, data)
        if minimum.get("amount") is not None and minimum["amount"] > ctx.budget_total + 0.01:
            unmet.append({
                "code": "budget_below_minimum",
                "message": (
                    f"按当前勾选的费用类别，最低必要费用就需要 ¥{minimum['amount']:,.2f}，"
                    f"已超过预算上限 ¥{ctx.budget_total:,.2f}。"
                ),
                "suggestion": f"把预算至少提高到 ¥{minimum['suggested_budget']:,}，"
                              "或减少必去景点/降低档位。",
                "minimum": minimum,
            })
    return unmet


def apply_offline_flip(raw: dict[str, Any], plan: dict[str, Any],
                       data: TravelData) -> tuple[dict[str, Any], dict[str, Any]]:
    """内部测试辅助：把方案预算改为 1 元，验证预算校验会失败。"""
    changed_request = json.loads(json.dumps(raw, ensure_ascii=False))
    changed_request["budget"]["amount"] = 1
    changed_plan = json.loads(json.dumps(plan, ensure_ascii=False))
    changed_plan["request"] = changed_request
    return changed_plan, evaluate_plan(changed_plan, data)


# ---------------------------------------------------------------------------
# 自测
# ---------------------------------------------------------------------------


def _build_self_test_plan(data: TravelData) -> dict[str, Any]:
    """构造一个可人工复算的两日方案，用来测试校验器。"""
    with (DATA_DIR / "sample_requests.json").open("r", encoding="utf-8") as fh:
        raw = json.load(fh)["samples"][0]["request"]
    ctx = prepare_request(raw, data)
    hotel_node = str(ctx.hotel["node_id"])
    gateway = str(ctx.origin.get("gateway_node") or hotel_node)
    mode = "taxi"

    def transit(day: dict, start: int, from_node: str, to_node: str) -> int:
        estimate = _transit_option(from_node, to_node, ctx.travelers, mode, data)
        end = start + int(estimate["minutes"])
        day["items"].append({
            "type": "transit",
            "from": from_node,
            "to": to_node,
            "from_name": estimate["from_name"],
            "to_name": estimate["to_name"],
            "mode": estimate["mode"],
            "start": _fmt_time(start),
            "end": _fmt_time(end),
            "minutes": estimate["minutes"],
            "distance_km": estimate["distance_km"],
            "fare": estimate["fare"],
            "status": "estimated",
            "source_id": data.transport.get("source_id"),
        })
        return end

    def attraction(day: dict, start: int, poi_id: str) -> int:
        poi = data.attraction(poi_id)
        assert poi
        duration = int(poi["visit"]["recommended_minutes"])
        end = start + duration
        day["items"].append({
            "type": "attraction",
            "poi_id": poi_id,
            "name": poi["name"],
            "start": _fmt_time(start),
            "end": _fmt_time(end),
            "minutes": duration,
            "status": poi.get("verification", "estimated"),
            "source_id": poi.get("source_id"),
            "ticket": poi.get("ticket"),
            "opening": opening_for(poi, _parse_date(day["date"])),
        })
        return end

    # 第一天：到达 -> 酒店（20 分钟整理）-> 星海广场 -> 自然博物馆 -> 酒店
    day1 = {"date": ctx.dates[0].isoformat(), "theme": "抵达与星海",
            "reason": "第一天以到达和海边散步为主，避免安排过满。", "items": []}
    t = ctx.arrival
    t = transit(day1, t, gateway, hotel_node)
    t += 20
    t = transit(day1, t, hotel_node, "xinghai_square")
    t = attraction(day1, t, "xinghai_square")
    t = transit(day1, t, "xinghai_square", "natural_history_museum")
    t = attraction(day1, t, "natural_history_museum")
    t = transit(day1, t, "natural_history_museum", hotel_node)
    day1["start"] = _fmt_time(ctx.arrival)
    day1["end"] = _fmt_time(t)

    # 第二天：老虎滩 -> 俄罗斯风情街 -> 大连北站
    day2 = {"date": ctx.dates[1].isoformat(), "theme": "老虎滩与城市街区",
            "reason": "必去的老虎滩放在上午，返程前安排一个离车站近的短景点。", "items": []}
    t = ctx.start_for_day(2)
    t = transit(day2, t, hotel_node, "laohutan")
    t = attraction(day2, t, "laohutan")
    t = transit(day2, t, "laohutan", "russo_street")
    t = attraction(day2, t, "russo_street")
    t = transit(day2, t, "russo_street", gateway)
    day2["start"] = _fmt_time(ctx.start_for_day(2))
    day2["end"] = _fmt_time(t)

    return {
        "plan_id": "selftest-plan",
        "title": "大连两日 · 看海与城市漫步",
        "summary": "用于 validator 自测的固定方案。",
        "source": "selftest",
        "request": raw,
        "days": [day1, day2],
        "assumptions": ["早餐由酒店包含", "餐饮只做预算估算，不锁定餐厅"],
        "pending": ["景区预约与房态需出行前确认"],
        "status": "draft",
        "created_at": "2026-10-01T09:00:00+08:00",
    }


def run_self_test() -> int:
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass
    print("=" * 72)
    print("validator.py 自测 · 大连 AI 出行规划")
    print("=" * 72)
    data = TravelData.from_dir()
    plan = _build_self_test_plan(data)
    raw = plan["request"]
    checks: list[tuple[str, bool, str]] = []

    def assert_case(name: str, condition: bool, detail: str = "") -> None:
        checks.append((name, bool(condition), detail))
        print(("PASS " if condition else "FAIL ") + name + (f" · {detail}" if detail else ""))

    result = evaluate_plan(plan, data)
    report = result["report"]
    assert_case("正常方案通过硬性约束", result["ok"],
                f"{report['error_count']} 个错误 / {report['warning_count']} 个提醒")
    if not result["ok"]:
        for issue in report["issues"]:
            if issue["level"] == "error":
                print("   -", issue["message"])
    costs = result["costs"]
    assert_case("费用已换算为全团口径", costs["included_total"] > 0,
                f"纳入预算 ¥{costs['included_total']:,.2f} / 上限 ¥{costs['budget_total']:,.2f}")
    assert_case("住宿按房间×晚数换算", costs["rooms"] == 1 and costs["nights"] == 1,
                f"{costs['rooms']} 间 × {costs['nights']} 晚")

    # 1. 预算不足
    low_plan = json.loads(json.dumps(plan, ensure_ascii=False))
    low_plan["request"]["budget"]["amount"] = 300
    low_result = evaluate_plan(low_plan, data)
    assert_case("预算过低被拦截", not low_result["ok"] and any(
        i["code"] == "budget_over" for i in low_result["report"]["issues"]),
        f"超支 ¥{low_result['costs']['shortfall']:,.2f}")

    # 2. 预算口径：人均预算 × 人数
    per_plan = json.loads(json.dumps(plan, ensure_ascii=False))
    per_plan["request"]["budget"] = {"amount": 1800, "basis": "per_person"}
    per_result = evaluate_plan(per_plan, data)
    assert_case("人均预算被换算成全团上限", per_result["costs"]["budget_total"] == 3600,
                f"¥{per_result['costs']['budget_total']:,.2f}")

    # 3. 必去缺失
    missing_plan = json.loads(json.dumps(plan, ensure_ascii=False))
    for day in missing_plan["days"]:
        day["items"] = [i for i in day["items"]
                        if not (i.get("type") == "attraction" and i.get("poi_id") == "laohutan")]
    missing_result = evaluate_plan(missing_plan, data)
    assert_case("必去景点缺失被拦截", any(
        i["code"] == "must_missing" for i in missing_result["report"]["issues"]), "")

    # 4. 避开景点
    avoid_plan = json.loads(json.dumps(plan, ensure_ascii=False))
    avoid_plan["request"]["avoid"] = ["laohutan"]
    avoid_plan["request"]["must_visit"] = ["xinghai_square"]
    avoid_result = evaluate_plan(avoid_plan, data)
    assert_case("避开景点被拦截", any(
        i["code"] == "avoid_violated" for i in avoid_result["report"]["issues"]), "")

    # 5. 时间重叠
    overlap_plan = json.loads(json.dumps(plan, ensure_ascii=False))
    first_attr = next(i for i in overlap_plan["days"][0]["items"]
                      if i["type"] == "attraction")
    first_attr["end"] = first_attr["start"]
    overlap_result = evaluate_plan(overlap_plan, data)
    assert_case("时间重叠被拦截", any(
        i["code"] in ("time_overlap", "before_opening", "stay_short")
        for i in overlap_result["report"]["issues"]), "")

    # 6. 交通时间不足
    transit_plan = json.loads(json.dumps(plan, ensure_ascii=False))
    first_transit = next(i for i in transit_plan["days"][0]["items"]
                         if i["type"] == "transit")
    first_transit["end"] = first_transit["start"]
    transit_result = evaluate_plan(transit_plan, data)
    assert_case("交通衔接不足被拦截", any(
        i["code"] in ("transit_too_short", "time_overlap")
        for i in transit_result["report"]["issues"]), "")

    # 7. 周一闭馆
    monday = date(2026, 11, 9)
    closed = opening_for(data.attraction("natural_history_museum"), monday)
    assert_case("周一闭馆判断正确", closed["is_open"] is False, closed.get("reason", ""))

    # 8. 最低预算下界
    conflict_raw = json.loads(json.dumps(raw, ensure_ascii=False))
    conflict_raw["origin_id"] = "dalian_local"
    conflict_raw["budget"] = {"amount": 300, "basis": "total"}
    conflict_raw["included_categories"] = ["tickets"]
    minimum = estimate_minimum_budget(conflict_raw, data)
    assert_case("必去门票下界为 440 元", minimum["amount"] == 440,
                f"下界 ¥{minimum['amount']:,.2f}，缺口 ¥{minimum['shortfall']:,.2f}")
    unmet = find_unmet_conditions(conflict_raw, data)
    assert_case("明确列出预算未满足条件", any(
        u["code"] == "budget_below_minimum" for u in unmet), "")

    # 9. 预算包含类别：未选城际则不计入预算合计
    category_plan = json.loads(json.dumps(plan, ensure_ascii=False))
    category_plan["request"]["included_categories"] = ["tickets"]
    category_result = evaluate_plan(category_plan, data)
    assert_case("未勾选费用不计入预算合计", category_result["costs"]["included_total"] <
                category_result["costs"]["all_total"],
                f"纳入 ¥{category_result['costs']['included_total']:,.2f} / 全部 "
                f"¥{category_result['costs']['all_total']:,.2f}")

    passed = sum(1 for _, ok, _ in checks if ok)
    print("-" * 72)
    print(f"结果：{passed}/{len(checks)} 项通过")
    return 0 if passed == len(checks) else 1


if __name__ == "__main__":
    raise SystemExit(run_self_test())
