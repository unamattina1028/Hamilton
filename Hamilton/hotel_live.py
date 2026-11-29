"""SerpApi Google Hotels adapter for optional live hotel prices/photos.

The rest of the app deliberately keeps the JSON teaching catalogue as a
fallback. Live results are never mixed into the fictional sample identities;
they are inserted as separate ``live_*`` records only when the user asks for
real-time results.
"""
from __future__ import annotations

import hashlib
import os
from datetime import date, datetime
from typing import Any

import requests

SERPAPI_ENDPOINT = "https://serpapi.com/search.json"


class LiveHotelError(RuntimeError):
    def __init__(self, message: str, status: int | None = None):
        self.status = status
        super().__init__(message)


def resolve_key(explicit: str | None = None) -> str:
    return str(explicit or os.getenv("SERPAPI_KEY", "") or "").strip()


def _num(value: Any) -> float | None:
    if value is None or value == "":
        return None
    try:
        return float(str(value).replace(",", "").replace("¥", "").replace("￥", ""))
    except (TypeError, ValueError):
        return None


def _images(property_data: dict) -> list[str]:
    out: list[str] = []
    for item in property_data.get("images") or []:
        if isinstance(item, dict):
            url = item.get("original_image") or item.get("thumbnail")
        else:
            url = item
        if isinstance(url, str) and url.startswith(("http://", "https://")) and url not in out:
            out.append(url)
    thumb = property_data.get("thumbnail")
    if isinstance(thumb, str) and thumb.startswith(("http://", "https://")) and thumb not in out:
        out.insert(0, thumb)
    return out[:5]


def _price(property_data: dict, nights: int) -> float | None:
    rate = property_data.get("rate_per_night") or {}
    amount = _num(rate.get("extracted_lowest"))
    if amount is None:
        amount = _num(rate.get("extracted_before_taxes_fees"))
    if amount is None:
        amount = _num(property_data.get("extracted_price"))
    if amount is None:
        total = _num((property_data.get("total_rate") or {}).get("extracted_lowest"))
        if total and nights > 0:
            amount = total / nights
    return amount


def _hotel_class(property_data: dict) -> tuple[str, str]:
    raw = property_data.get("hotel_class")
    try:
        stars = int(raw)
    except (TypeError, ValueError):
        stars = 0
    if 1 <= stars <= 5:
        return "live", f"{stars} 星"
    return "live", "实时酒店"


def normalize_property(
    property_data: dict,
    *,
    district: str,
    check_in: date,
    check_out: date,
    adults: int,
) -> dict | None:
    """Convert a Google Hotels property into the app's hotel record shape."""
    name = str(property_data.get("name") or "").strip()
    coords = property_data.get("gps_coordinates") or {}
    lat = coords.get("latitude")
    lon = coords.get("longitude")
    if not name or lat is None or lon is None:
        return None
    nights = max(1, (check_out - check_in).days)
    amount = _price(property_data, nights)
    if amount is None:
        return None

    token = str(property_data.get("property_token") or "")
    digest = hashlib.sha1(
        (token or f"{name}|{lat}|{lon}").encode("utf-8")
    ).hexdigest()[:12]
    hotel_id = f"live_{digest}"
    node_id = f"live_node_{digest}"
    level, level_label = _hotel_class(property_data)
    images = _images(property_data)
    address = property_data.get("address") or ""
    if isinstance(address, dict):
        address = ", ".join(str(v) for v in address.values() if v)
    facilities = [
        str(x) for x in (property_data.get("amenities") or [])[:10]
        if str(x).strip()
    ]
    essential = [
        str(x) for x in (property_data.get("essential_info") or [])[:4]
        if str(x).strip()
    ]
    reviews = property_data.get("reviews")
    try:
        review_count = int(reviews) if reviews is not None else 0
    except (TypeError, ValueError):
        review_count = 0
    rating = _num(property_data.get("overall_rating"))
    link = (
        property_data.get("link")
        or property_data.get("serpapi_property_details_link")
        or ""
    )
    fetched = datetime.now().isoformat(timespec="minutes")

    return {
        "id": hotel_id,
        "name": name,
        "level": level,
        "level_label": level_label,
        "district": district,
        "area": address or district,
        "node_id": node_id,
        "price": {
            "amount": round(amount, 2),
            "unit": "per_room_per_night",
            "charge": "per_night",
            "currency": "CNY",
        },
        "max_guests_per_room": max(2, min(4, int(adults))),
        "breakfast_included": False,
        "verification": "live",
        "source_id": "src_serpapi",
        "source_url": link,
        "pending": [
            "Google Hotels 实时报价，可能为税前价，具体房型、税费与取消政策以预订页为准"
        ],
        "facilities": facilities,
        "essential_info": essential,
        "rating": rating if rating is not None else 0,
        "review_count": review_count,
        "reviews": [],
        "image_keys": [],
        "image_urls": images,
        "thumbnail": images[0] if images else "",
        "description": str(property_data.get("description") or "").strip(),
        "location_note": "Google Hotels 实时结果",
        "live": True,
        "live_source": "Google Hotels via SerpApi",
        "price_checked_at": fetched,
        "check_in": check_in.isoformat(),
        "check_out": check_out.isoformat(),
        "nights": nights,
        "adults": int(adults),
        "google_hotels_link": link,
        "property_token": token,
        "node_coordinates": {"lat": float(lat), "lon": float(lon)},
    }


def search_live_hotels(
    *,
    api_key: str,
    district: str,
    check_in: date,
    check_out: date,
    adults: int,
    limit: int = 20,
) -> list[dict]:
    """Search Google Hotels through SerpApi and normalize results.

    The caller is responsible for showing the attribution/caveat in the UI.
    """
    key = resolve_key(api_key)
    if not key:
        raise LiveHotelError("未配置 SERPAPI_KEY，无法查询 Google Hotels。")
    if check_out <= check_in:
        raise LiveHotelError("退房日期必须晚于入住日期。")
    params = {
        "engine": "google_hotels",
        "q": f"大连 {district} 酒店" if district else "大连 酒店",
        "check_in_date": check_in.isoformat(),
        "check_out_date": check_out.isoformat(),
        "adults": max(1, min(int(adults), 8)),
        "currency": "CNY",
        "hl": "zh-cn",
        "gl": "cn",
        "sort_by": "3",
        "no_cache": "true",
        "api_key": key,
    }
    try:
        response = requests.get(SERPAPI_ENDPOINT, params=params, timeout=30)
    except requests.RequestException as exc:
        raise LiveHotelError(f"连接 SerpApi 失败：{exc}") from exc
    try:
        payload = response.json()
    except ValueError as exc:
        raise LiveHotelError(f"SerpApi 返回了非 JSON 内容（HTTP {response.status_code}）。",
                             response.status_code) from exc
    error = payload.get("error") if isinstance(payload, dict) else None
    if response.status_code >= 400 or error:
        message = error or f"SerpApi HTTP {response.status_code}"
        raise LiveHotelError(f"SerpApi 查询失败：{message}", response.status_code)
    properties = payload.get("properties") or payload.get("ads") or []
    out: list[dict] = []
    seen: set[str] = set()
    for item in properties:
        if not isinstance(item, dict):
            continue
        normalized = normalize_property(
            item, district=district, check_in=check_in, check_out=check_out,
            adults=adults,
        )
        if normalized and normalized["id"] not in seen:
            seen.add(normalized["id"])
            out.append(normalized)
        if len(out) >= limit:
            break
    return out
