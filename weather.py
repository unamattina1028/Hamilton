"""Small Open-Meteo adapter for the trip weather panel.

No API key is required. Forecasts are only available for a limited horizon;
the caller must show "forecast unavailable" instead of inventing values.
"""
from __future__ import annotations

from datetime import date
from typing import Any

import requests

DALIAN_LAT = 38.914
DALIAN_LON = 121.614
OPEN_METEO_URL = "https://api.open-meteo.com/v1/forecast"

WEATHER_TEXT = {
    0: "晴",
    1: "大部晴朗",
    2: "多云",
    3: "阴",
    45: "有雾",
    48: "雾凇",
    51: "毛毛雨",
    53: "小雨",
    55: "较强毛毛雨",
    56: "冻毛毛雨",
    57: "强冻毛毛雨",
    61: "小雨",
    63: "中雨",
    65: "大雨",
    66: "冻雨",
    67: "强冻雨",
    71: "小雪",
    73: "中雪",
    75: "大雪",
    77: "米雪",
    80: "阵雨",
    81: "较强阵雨",
    82: "强阵雨",
    85: "阵雪",
    86: "强阵雪",
    95: "雷阵雨",
    96: "雷阵雨伴冰雹",
    99: "强雷阵雨伴冰雹",
}

WEATHER_ICON = {
    0: "☀️", 1: "🌤️", 2: "⛅", 3: "☁️", 45: "🌫️", 48: "🌫️",
    51: "🌦️", 53: "🌦️", 55: "🌧️", 56: "🌧️", 57: "🌧️",
    61: "🌦️", 63: "🌧️", 65: "🌧️", 66: "🌧️", 67: "🌧️",
    71: "🌨️", 73: "🌨️", 75: "❄️", 77: "🌨️",
    80: "🌦️", 81: "🌧️", 82: "🌧️", 85: "🌨️", 86: "❄️",
    95: "⛈️", 96: "⛈️", 99: "⛈️",
}

RAIN_CODES = {51, 53, 55, 56, 57, 61, 63, 65, 66, 67, 80, 81, 82, 95, 96, 99}


def is_rainy(code: int | None, precipitation: float | None = None) -> bool:
    if code in RAIN_CODES:
        return True
    return precipitation is not None and precipitation >= 50


def weather_label(code: int | None) -> str:
    return WEATHER_TEXT.get(int(code or 0), "天气未知")


def weather_icon(code: int | None) -> str:
    return WEATHER_ICON.get(int(code or 0), "🌡️")


def fetch_forecast(dates: list[str]) -> dict[str, Any]:
    """Fetch a daily forecast for the supplied ISO dates."""
    clean = sorted({d for d in dates if d})
    if not clean:
        return {"ok": False, "error": "没有可查询的日期", "days": {}}
    try:
        response = requests.get(
            OPEN_METEO_URL,
            params={
                "latitude": DALIAN_LAT,
                "longitude": DALIAN_LON,
                "daily": "weather_code,temperature_2m_max,temperature_2m_min,precipitation_probability_max",
                "timezone": "Asia/Shanghai",
                "start_date": clean[0],
                "end_date": clean[-1],
            },
            timeout=12,
        )
        response.raise_for_status()
        payload = response.json()
    except (requests.RequestException, ValueError) as exc:
        return {"ok": False, "error": f"天气服务暂不可用：{exc}", "days": {}}

    daily = payload.get("daily") or {}
    times = daily.get("time") or []
    days: dict[str, dict[str, Any]] = {}
    for i, day in enumerate(times):
        try:
            code = int((daily.get("weather_code") or [None] * len(times))[i])
        except (IndexError, TypeError, ValueError):
            code = None
        try:
            high = float((daily.get("temperature_2m_max") or [None] * len(times))[i])
            low = float((daily.get("temperature_2m_min") or [None] * len(times))[i])
        except (IndexError, TypeError, ValueError):
            high = low = None
        try:
            precipitation = float(
                (daily.get("precipitation_probability_max") or [None] * len(times))[i]
            )
        except (IndexError, TypeError, ValueError):
            precipitation = None
        days[day] = {
            "date": day,
            "code": code,
            "label": weather_label(code),
            "icon": weather_icon(code),
            "high": high,
            "low": low,
            "precipitation": precipitation,
            "rainy": is_rainy(code, precipitation),
        }
    if not days:
        return {"ok": False, "error": "天气服务没有返回可用数据", "days": {}}
    return {"ok": True, "error": "", "days": days}


def city_forecast_window_ok(start: date, end: date) -> bool:
    """Open-Meteo's daily forecast horizon is deliberately conservative."""
    today = date.today()
    return start <= end and (start - today).days <= 15 and (end - today).days <= 15
