"""Generate a standards-friendly .ics calendar for a saved plan.

The app is offline-first: this module has no Streamlit or network dependency.
Events use stable UIDs, UTC timestamps and folded lines so repeated imports do
not create a duplicate event set in common calendar clients.
"""

from __future__ import annotations

from datetime import date, datetime, time, timedelta, timezone
from typing import Any
from zoneinfo import ZoneInfo

TZ = ZoneInfo("Asia/Shanghai")
LOCAL_DOMAIN = "xingji.local"


def _escape(value: Any) -> str:
    text = str(value or "")
    return (
        text.replace("\\", "\\\\")
        .replace(";", "\\;")
        .replace(",", "\\,")
        .replace("\r\n", "\\n")
        .replace("\n", "\\n")
        .replace("\r", "\\n")
    )


def _fold(line: str) -> str:
    """Fold a logical iCalendar line at 75 octets (UTF-8 safe)."""
    if len(line.encode("utf-8")) <= 75:
        return line
    chunks: list[str] = []
    current = ""
    for char in line:
        if len((current + char).encode("utf-8")) > 75:
            chunks.append(current)
            current = " " + char
        else:
            current += char
    chunks.append(current)
    return "\r\n".join(chunks)


def _date(value: Any) -> date | None:
    try:
        return date.fromisoformat(str(value)[:10])
    except (TypeError, ValueError):
        return None


def _clock(value: Any) -> time | None:
    try:
        return time.fromisoformat(str(value))
    except (TypeError, ValueError):
        return None


def _utc_stamp(value: Any, fallback: datetime | None = None) -> str:
    raw = str(value or "").strip()
    if raw:
        try:
            parsed = datetime.fromisoformat(raw)
            if parsed.tzinfo is None:
                parsed = parsed.replace(tzinfo=TZ)
            return parsed.astimezone(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
        except ValueError:
            pass
    return (fallback or datetime.now(timezone.utc)).astimezone(timezone.utc).strftime("%Y%m%dT%H%M%SZ")


def _event(
    *,
    uid: str,
    stamp: str,
    start: datetime | date,
    end: datetime | date,
    summary: str,
    description: str,
    location: str,
    all_day: bool = False,
    status: str = "CONFIRMED",
    transparent: bool = False,
    categories: str = "行迹",
) -> list[str]:
    if all_day:
        assert isinstance(start, date) and not isinstance(start, datetime)
        assert isinstance(end, date) and not isinstance(end, datetime)
        start_line = f"DTSTART;VALUE=DATE:{start.strftime('%Y%m%d')}"
        end_line = f"DTEND;VALUE=DATE:{end.strftime('%Y%m%d')}"
    else:
        assert isinstance(start, datetime) and isinstance(end, datetime)
        start_line = f"DTSTART:{start.astimezone(timezone.utc).strftime('%Y%m%dT%H%M%SZ')}"
        end_line = f"DTEND:{end.astimezone(timezone.utc).strftime('%Y%m%dT%H%M%SZ')}"
    lines = [
        "BEGIN:VEVENT",
        f"UID:{uid}",
        f"DTSTAMP:{stamp}",
        start_line,
        end_line,
        f"SUMMARY:{_escape(summary)}",
        f"DESCRIPTION:{_escape(description)}",
        f"LOCATION:{_escape(location)}",
        f"CATEGORIES:{_escape(categories)}",
        f"STATUS:{status}",
        "TRANSP:TRANSPARENT" if transparent else "TRANSP:OPAQUE",
        "END:VEVENT",
    ]
    return lines


def _hotel_name(plan: dict) -> str:
    """Infer the teaching hotel name from the compiled transit rows."""
    for day in plan.get("days") or []:
        for item in day.get("items") or []:
            if item.get("type") != "transit":
                continue
            for field in ("to_name", "from_name"):
                name = str(item.get(field) or "").strip()
                if "酒店" in name:
                    return name
    return "住宿（教学样例）"


def build_plan_ics(
    plan: dict,
    *,
    include_transit: bool = True,
    include_hotel: bool = True,
) -> str:
    """Build an .ics with attractions, arrival/departure and the hotel stay.

    Args:
        plan: Compiled plan dict.
        include_transit: Include only the first arrival and final departure.
        include_hotel: Include one all-day hotel-stay event.
    """
    plan_id = str(plan.get("plan_id") or "plan")
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    modified = _utc_stamp(plan.get("updated_at") or plan.get("confirmed_at"))
    status = "CONFIRMED" if plan.get("status") == "confirmed" else "TENTATIVE"
    title = str(plan.get("title") or "行迹行程")
    lines: list[str] = [
        "BEGIN:VCALENDAR",
        "VERSION:2.0",
        "PRODID:-//Xingji//AI Travel Planner//CN",
        "CALSCALE:GREGORIAN",
        "METHOD:PUBLISH",
        f"X-WR-CALNAME:{_escape(title)}",
        "X-WR-TIMEZONE:Asia/Shanghai",
        f"X-WR-CALDESC:{_escape('行迹 AI 出行规划 · 教学样例行程')}",
    ]

    # Attraction visits -----------------------------------------------------
    for day in plan.get("days") or []:
        date_text = str(day.get("date") or "")
        day_date = _date(date_text)
        if not day_date:
            continue
        for idx, item in enumerate(day.get("items") or []):
            if item.get("type") != "attraction":
                continue
            start_clock = _clock(item.get("start"))
            end_clock = _clock(item.get("end"))
            if not start_clock or not end_clock:
                continue
            start = datetime.combine(day_date, start_clock).replace(tzinfo=TZ)
            end = datetime.combine(day_date, end_clock).replace(tzinfo=TZ)
            if end <= start:
                continue
            ticket = (item.get("ticket") or {}).get("amount", 0)
            opening = item.get("opening") or {}
            description = (
                f"行迹行程 · DAY {day.get('day_index', '')} {day.get('theme', '')}\n"
                f"门票：¥{float(ticket or 0):,.2f}\n"
                f"开放：{opening.get('open', '—')}–{opening.get('close', '—')}\n"
                "所有价格与开放时间均为教学样例，请出行前复核。"
            )
            lines.extend(
                _event(
                    uid=f"{plan_id}-{day_date.isoformat()}-attraction-{item.get('poi_id') or idx}@{LOCAL_DOMAIN}",
                    stamp=stamp,
                    start=start,
                    end=end,
                    summary=f"DAY {day.get('day_index', '')} · {item.get('name', '')}",
                    description=description,
                    location=str(item.get("name") or ""),
                    status=status,
                    categories="行迹,景点",
                )
            )
            # stable but harmless metadata
            lines[-3:-3] = [f"LAST-MODIFIED:{modified}", "SEQUENCE:0"]

    # Arrival / departure ---------------------------------------------------
    if include_transit:
        for day in plan.get("days") or []:
            day_date = _date(day.get("date"))
            if not day_date:
                continue
            for idx, item in enumerate(day.get("items") or []):
                if item.get("type") != "transit" or item.get("purpose") not in {"arrival", "departure"}:
                    continue
                start_clock = _clock(item.get("start"))
                end_clock = _clock(item.get("end"))
                if not start_clock or not end_clock:
                    continue
                start = datetime.combine(day_date, start_clock).replace(tzinfo=TZ)
                end = datetime.combine(day_date, end_clock).replace(tzinfo=TZ)
                if end <= start:
                    continue
                label = "到达" if item.get("purpose") == "arrival" else "返程"
                summary = f"{label} · {item.get('from_name', '')} → {item.get('to_name', '')}"
                fare = (item.get("fare") or {}).get("amount", 0)
                description = (
                    f"行迹行程 · {label}\n"
                    f"方式：{item.get('mode', '')} · 约 {int(item.get('minutes', 0) or 0)} 分钟\n"
                    f"交通费：¥{float(fare or 0):,.2f}\n"
                    "教学样例，请以实际车次/航班为准。"
                )
                lines.extend(
                    _event(
                        uid=f"{plan_id}-{day_date.isoformat()}-transit-{item.get('purpose')}-{idx}@{LOCAL_DOMAIN}",
                        stamp=stamp,
                        start=start,
                        end=end,
                        summary=summary,
                        description=description,
                        location=f"{item.get('from_name', '')} → {item.get('to_name', '')}",
                        status=status,
                        categories="行迹,交通",
                    )
                )
                lines[-3:-3] = [f"LAST-MODIFIED:{modified}", "SEQUENCE:0"]

    # Hotel stay (all-day, transparent) ------------------------------------
    if include_hotel:
        start_date = _date((plan.get("request") or {}).get("start_date"))
        end_date = _date((plan.get("request") or {}).get("end_date"))
        if start_date and end_date and end_date >= start_date:
            hotel = _hotel_name(plan)
            lines.extend(
                _event(
                    uid=f"{plan_id}-hotel@{LOCAL_DOMAIN}",
                    stamp=stamp,
                    start=start_date,
                    end=end_date + timedelta(days=1),
                    summary=f"住宿 · {hotel}",
                    description=f"行迹行程 · {title}\n入住 {start_date.isoformat()}，退房 {end_date.isoformat()}。\n教学样例，非真实房态。",
                    location=hotel,
                    all_day=True,
                    status=status,
                    transparent=True,
                    categories="行迹,住宿",
                )
            )
            lines[-3:-3] = [f"LAST-MODIFIED:{modified}", "SEQUENCE:0"]

    lines.append("END:VCALENDAR")
    return "\r\n".join(_fold(line) for line in lines) + "\r\n"


def build_compatible_ics(plan: dict) -> str:
    """Minimal .ics for importers that reject advanced properties.

    Attractions only, no METHOD/X-WR/CATEGORIES/TRANSP/SEQUENCE and no
    all-day hotel event. This is intentionally conservative.
    """
    plan_id = str(plan.get("plan_id") or "plan")
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    lines = [
        "BEGIN:VCALENDAR",
        "VERSION:2.0",
        "PRODID:-//Xingji//AI Travel Planner//CN",
        "CALSCALE:GREGORIAN",
    ]
    for day in plan.get("days") or []:
        day_date = _date(day.get("date"))
        if not day_date:
            continue
        for idx, item in enumerate(day.get("items") or []):
            if item.get("type") != "attraction":
                continue
            start_clock = _clock(item.get("start"))
            end_clock = _clock(item.get("end"))
            if not start_clock or not end_clock:
                continue
            start = datetime.combine(day_date, start_clock).replace(tzinfo=TZ)
            end = datetime.combine(day_date, end_clock).replace(tzinfo=TZ)
            if end <= start:
                continue
            lines.extend([
                "BEGIN:VEVENT",
                f"UID:{plan_id}-{day_date.isoformat()}-compat-{item.get('poi_id') or idx}@{LOCAL_DOMAIN}",
                f"DTSTAMP:{stamp}",
                f"DTSTART:{start.astimezone(timezone.utc).strftime('%Y%m%dT%H%M%SZ')}",
                f"DTEND:{end.astimezone(timezone.utc).strftime('%Y%m%dT%H%M%SZ')}",
                f"SUMMARY:{_escape('DAY ' + str(day.get('day_index', '')) + ' · ' + str(item.get('name', '')))}",
                f"LOCATION:{_escape(item.get('name', ''))}",
                "END:VEVENT",
            ])
    lines.append("END:VCALENDAR")
    crlf = chr(13) + chr(10)
    return crlf.join(_fold(line) for line in lines) + crlf


def compatibility_filename(plan: dict) -> str:
    return f"xingji_calendar_compat_{plan.get('plan_id') or 'plan'}.ics"


def calendar_filename(plan: dict) -> str:
    return f"xingji_calendar_{plan.get('plan_id') or 'plan'}.ics"
