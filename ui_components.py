"""Small UI rendering primitives shared by all Streamlit pages."""

from __future__ import annotations

import base64
import html
from datetime import date
from pathlib import Path
from typing import Any

import streamlit as st

from validator import WEEKDAY_LABELS

ROOT = Path(__file__).resolve().parent


def esc(value: Any) -> str:
    return html.escape(str(value if value is not None else ""))


def money(value: Any) -> str:
    try:
        return f"¥{float(value):,.2f}"
    except (TypeError, ValueError):
        return "—"


def _status_badge(status: str) -> str:
    labels = {"verified": "已核对", "estimated": "估算", "pending": "待确认",
              "pass": "通过", "warn": "注意", "fail": "未通过", "info": "说明"}
    cls = status if status in ("verified", "estimated", "pending") else {
        "pass": "pass", "warn": "warn", "fail": "fail", "info": "info"
    }.get(status, "info")
    return f'<span class="badge {cls}">{labels.get(status, esc(status))}</span>'


def _cn_date(iso_value: str) -> str:
    try:
        d = date.fromisoformat(iso_value)
        return f"{d.month}月{d.day}日 · {WEEKDAY_LABELS[d.weekday()]}"
    except (ValueError, TypeError):
        return str(iso_value)


@st.cache_data(show_spinner=False)
def _hero_photo_data() -> dict[str, str]:
    files = {
        "night": ROOT / "assets" / "hero" / "xinghai_night.jpg",
        "bridge": ROOT / "assets" / "hero" / "xinghai_bridge.jpg",
        "venice": ROOT / "assets" / "hero" / "venice.jpg",
        "binhai": ROOT / "assets" / "hero" / "binhai.jpg",
    }
    out = {}
    for key, path in files.items():
        try:
            out[key] = "data:image/jpeg;base64," + base64.b64encode(path.read_bytes()).decode("ascii")
        except OSError:
            continue
    return out


def _hero(compact: bool = False) -> None:
    if compact:
        st.markdown(
            """
<div class="hero compact" style="padding:20px 26px;">
  <div class="eyebrow">AI × PYTHON · 项目实践 · 主题 5</div>
  <h1 style="font-size:1.55rem;margin-bottom:6px;">行迹 <em style="font-style:normal;color:#ffd9c9;">AI 出行规划</em></h1>
  <p style="font-size:.84rem;">把预算、日期和偏好变成一份能被逐项检查的行程。</p>
</div>
""",
            unsafe_allow_html=True,
        )
        return
    photos = _hero_photo_data()
    gallery = ""
    if photos:
        gallery = f"""
  <div class="hero-gallery" aria-label="大连景点实景">
    <div class="hero-photo wide"><img src="{photos.get('night', '')}" alt="星海广场夜景" loading="lazy" /><span>星海广场夜景</span></div>
    <div class="hero-photo"><img src="{photos.get('bridge', '')}" alt="星海湾大桥" loading="lazy" /><span>星海湾大桥</span></div>
    <div class="hero-photo"><img src="{photos.get('venice', '')}" alt="东港水城" loading="lazy" /><span>东港水城</span></div>
    <div class="hero-photo"><img src="{photos.get('binhai', '')}" alt="滨海路" loading="lazy" /><span>滨海路</span></div>
  </div>"""
    st.markdown(
        f"""
<div class="hero">
  <div class="hero-copy">
    <div class="eyebrow">AI × PYTHON · 项目实践 · 主题 5</div>
    <h1>AI出行规划</h1>
    <div class="chips">
      <span class="chip">预算与偏好</span>
      <span class="chip">约束检查</span>
      <span class="chip">行程重排</span>
      <span class="chip">教学样例 · 非实时</span>
    </div>
    <a class="hero-cta" href="#plan-form">开始规划 <span>↓</span></a>
  </div>{gallery}
</div>
""",
        unsafe_allow_html=True,
    )


def _section(title: str, hint: str = "") -> None:
    st.markdown(
        f'<div class="section-title"><h2>{esc(title)}</h2>'
        f'<span class="hint">{esc(hint)}</span></div>',
        unsafe_allow_html=True,
    )
