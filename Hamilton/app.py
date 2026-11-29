"""行迹 · AI 出行规划与行程调整助手（Streamlit 入口）。

运行：
    streamlit run app.py

说明：
- AI 只提出按天景点顺序；费用、具体时刻、开放时间与交通衔接由 Python 编译和校验。
- 所有景点/价格/交通均为 data/*.json 中的教学样例，不是实时数据。
"""

from __future__ import annotations

import hmac
import html
import json
import math
import os
import uuid
from copy import deepcopy
from datetime import date, datetime, time, timedelta
from pathlib import Path
from typing import Any

import streamlit as st
import pydeck as pdk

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

st.markdown(
    """
<style>
:root {
  --ink: #17333a;
  --muted: #60767b;
  --teal: #0f6b68;
  --teal-dark: #0a4e4c;
  --coral: #e47157;
  --sand: #f5efe4;
  --paper: #fffdf8;
  --line: #dfe8e4;
  --ok: #1f7a5a;
  --warn: #b06a16;
  --bad: #b63b35;
}
html, body, [class*="css"] {
  font-family: "Noto Sans SC", "Microsoft YaHei", "PingFang SC", sans-serif;
}
.stApp {
  background:
    radial-gradient(1200px 500px at 5% -5%, rgba(15,107,104,.14), transparent 62%),
    radial-gradient(900px 450px at 100% 0%, rgba(228,113,87,.12), transparent 55%),
    #f8f5ed;
}
.block-container {max-width: 1180px; padding-top: 1.2rem; padding-bottom: 4rem;}
[data-testid="stSidebar"] {
  background: linear-gradient(180deg, #123a40 0%, #0c2c32 58%, #082225 100%);
  border-right: 1px solid rgba(255,255,255,.08);
}
[data-testid="stSidebar"] * {color: #eef7f3;}
[data-testid="stSidebar"] .stRadio label, [data-testid="stSidebar"] .stCaption {color: #d6e8e2 !important;}
[data-testid="stSidebar"] input {
  color: #17333a !important;
  background: #fffdf8 !important;
}
[data-testid="stSidebar"] .stButton>button {
  background: rgba(255,255,255,.10);
  color: #f4fbf8;
  border: 1px solid rgba(255,255,255,.18);
}
[data-testid="stSidebar"] .stButton>button:hover {
  background: rgba(255,255,255,.18);
  border-color: rgba(255,255,255,.35);
}
h1, h2, h3, h4 {color: var(--ink); letter-spacing: -.02em;}
p {color: #304b51;}
.hero {
  position: relative;
  overflow: hidden;
  border-radius: 26px;
  padding: 30px 34px 28px;
  background: linear-gradient(120deg, #113f43 0%, #0f6b68 54%, #177d74 100%);
  color: #f7fbf8;
  box-shadow: 0 18px 45px rgba(14,60,60,.20);
  margin-bottom: 1.3rem;
}
.hero:after {
  content: "";
  position: absolute;
  width: 320px; height: 320px; border-radius: 50%;
  right: -70px; top: -140px;
  background: radial-gradient(circle, rgba(255,255,255,.18), transparent 68%);
}
.hero .eyebrow {
  font-size: .73rem; letter-spacing: .20em; text-transform: uppercase;
  color: #bde0d8; font-weight: 700; margin-bottom: 8px;
}
.hero h1 {color: #fff; font-size: 2.15rem; line-height: 1.18; margin: 0 0 10px;}
.hero p {color: #d9eee8; margin: 0; max-width: 760px; line-height: 1.7; font-size: .95rem;}
.hero .chips {margin-top: 16px; display: flex; gap: 8px; flex-wrap: wrap;}
.chip {
  display: inline-block; padding: 5px 10px; border-radius: 999px;
  background: rgba(255,255,255,.12); border: 1px solid rgba(255,255,255,.18);
  color: #eaf7f2; font-size: .74rem; font-weight: 600;
}
.chip.dark {background: #edf5f0; color: #23514e; border-color: #d7e7df;}
.section-title {display:flex; align-items:flex-end; justify-content:space-between; margin: 1.2rem 0 .7rem;}
.section-title h2 {font-size: 1.32rem; margin: 0;}
.section-title .hint {font-size: .78rem; color: var(--muted);}
.card {
  background: var(--paper); border: 1px solid var(--line); border-radius: 18px;
  padding: 18px 20px; box-shadow: 0 7px 24px rgba(32,73,69,.05);
}
.card.soft {background: #f2f8f4; border-color: #d9ebe2;}
.card.warn {background: #fff8ec; border-color: #f0d9b5;}
.card.bad {background: #fff5f2; border-color: #efc9c2;}
.card.good {background: #f1f9f4; border-color: #cfe8da;}
.mini-label {font-size:.72rem; letter-spacing:.10em; color:var(--muted); text-transform:uppercase; font-weight:700;}
.metrics {display:grid; grid-template-columns: repeat(4, minmax(0,1fr)); gap:12px; margin: 12px 0 6px;}
.metric {
  background: var(--paper); border:1px solid var(--line); border-radius:16px; padding:13px 15px;
}
.metric .num {font-size:1.36rem; font-weight:800; color:var(--ink); margin-top:3px; line-height:1.2;}
.metric .sub {font-size:.73rem; color:var(--muted); margin-top:4px;}
.metric.good .num {color:var(--ok);} .metric.bad .num {color:var(--bad);} .metric.warn .num {color:var(--warn);}
.badge {
  display:inline-flex; align-items:center; gap:4px; padding:3px 8px; border-radius:999px;
  font-size:.68rem; font-weight:700; white-space:nowrap;
}
.badge.verified, .badge.pass, .badge.ok {background:#e4f5eb; color:#176a4c; border:1px solid #c5e7d4;}
.badge.estimated, .badge.warn {background:#fff2d9; color:#8b5a10; border:1px solid #ecd3a4;}
.badge.pending, .badge.fail, .badge.bad {background:#ffe8e2; color:#9c352d; border:1px solid #f0c2b8;}
.badge.info {background:#e7f1f7; color:#2b607a; border:1px solid #c9dfe9;}
.badge.local {background:#ece8f6; color:#53428a; border:1px solid #d9d1ec;}
.badge.ai {background:#e2f4ef; color:#0c645e; border:1px solid #bde4da;}
.day-card {
  background: var(--paper); border:1px solid var(--line); border-radius:20px;
  padding: 0; overflow:hidden; margin-bottom:18px; box-shadow:0 8px 26px rgba(32,73,69,.05);
}
.day-head {
  display:flex; align-items:center; gap:12px; flex-wrap:wrap;
  padding: 15px 20px; background: linear-gradient(90deg, #eef6f0, #f9f6ed);
  border-bottom:1px solid var(--line);
}
.day-head .daynum {
  background:var(--teal); color:#fff; border-radius:10px; padding:5px 9px;
  font-size:.72rem; font-weight:800; letter-spacing:.08em;
}
.day-head h3 {margin:0; font-size:1.04rem;}
.day-head .date {color:var(--muted); font-size:.78rem;}
.day-head .theme {margin-left:auto; font-size:.77rem; color:var(--teal-dark); font-weight:700;}
.day-reason {padding: 12px 20px 0; color:var(--muted); font-size:.82rem; line-height:1.65;}
.timeline {padding: 8px 20px 16px;}
.stop-row {display:flex; gap:13px; padding: 12px 0; border-bottom:1px dashed #e4ebe7;}
.stop-row:last-child {border-bottom:0;}
.stop-time {width:79px; flex:0 0 79px; color:var(--teal-dark); font-weight:800; font-size:.83rem; padding-top:2px;}
.stop-time span {display:block; color:var(--muted); font-size:.69rem; font-weight:500; margin-top:2px;}
.stop-body {flex:1; min-width:0;}
.stop-body h4 {margin:0 0 4px; font-size:.95rem; display:flex; align-items:center; gap:8px; flex-wrap:wrap;}
.stop-body p {margin:0; font-size:.78rem; color:var(--muted); line-height:1.6;}
.stop-meta {margin-top:6px; display:flex; gap:12px; flex-wrap:wrap; font-size:.71rem; color:#5f7578;}
.transit-row {
  display:flex; align-items:center; gap:8px; margin: 1px 0 1px 2px; padding: 5px 9px;
  color:#6a7f81; font-size:.72rem; background:#f6f7f2; border-radius:9px;
}
.transit-row .arrow {color:#9fb4ae;}
.transit-row .money {margin-left:auto; color:#6a7f81;}
.day-foot {padding: 0 20px 14px; font-size:.72rem; color:var(--muted);}
.cost-table {width:100%; border-collapse:collapse; font-size:.78rem;}
.cost-table th {
  text-align:left; color:var(--muted); font-size:.68rem; text-transform:uppercase;
  letter-spacing:.08em; border-bottom:1px solid var(--line); padding:8px 7px;
}
.cost-table td {border-bottom:1px dashed #e5ebe7; padding:9px 7px; vertical-align:top; color:#314d52;}
.cost-table td.amount {text-align:right; font-weight:800; color:var(--ink); white-space:nowrap;}
.cost-table tr.total td {border-top:2px solid #cfded7; border-bottom:0; padding-top:11px; font-weight:800;}
.cost-table tr.excluded td {opacity:.72;}
.cost-table .formula {color:#7b8d8d; font-size:.7rem; margin-top:2px;}
.check-grid {display:grid; grid-template-columns: repeat(2, minmax(0,1fr)); gap:9px;}
.check-item {border:1px solid var(--line); border-radius:12px; padding:10px 12px; background:#fffdf8;}
.check-item .head {display:flex; justify-content:space-between; gap:8px; align-items:center;}
.check-item .name {font-weight:750; font-size:.8rem; color:var(--ink);}
.check-item .detail {font-size:.72rem; color:var(--muted); margin-top:5px; line-height:1.55;}
.issue {
  border-left:4px solid #d9e2dc; padding: 9px 12px; margin:7px 0; border-radius:0 10px 10px 0;
  background:#fbfbf7; font-size:.78rem; color:#3d565a;
}
.issue.error {border-left-color:var(--bad); background:#fff5f2;}
.issue.warning {border-left-color:var(--warn); background:#fff9ef;}
.issue.info {border-left-color:#4f8fa8; background:#f1f8fb;}
.issue b {color:var(--ink);}
.source-table {width:100%; border-collapse:collapse; font-size:.75rem;}
.source-table th {text-align:left; color:var(--muted); font-size:.67rem; border-bottom:1px solid var(--line); padding:7px;}
.source-table td {border-bottom:1px dashed #e5ebe7; padding:9px 7px; vertical-align:top;}
.empty {
  border:1px dashed #c6d8d0; border-radius:20px; padding:38px 24px; text-align:center;
  background:rgba(255,253,248,.7);
}
.empty h3 {margin:0 0 6px;} .empty p {margin:0; color:var(--muted); font-size:.85rem;}
.tradeoff {
  background:#fffdf6; border:1px solid #ecd9b8; border-radius:14px; padding:12px 14px; margin:8px 0;
}
.tradeoff b {color:#6e4a13;} .tradeoff p {margin:3px 0 0; font-size:.76rem; color:#7c6544;}
.small-note {font-size:.72rem; color:var(--muted); line-height:1.65;}
.divider-soft {height:1px; background:linear-gradient(90deg, transparent, #dbe6df, transparent); margin:18px 0;}
.stButton>button {
  border-radius: 10px; border:1px solid #c9dcd3; font-weight:700;
}
.stButton>button[kind="primary"] {
  background: var(--teal); color:#fff; border-color:var(--teal);
}
.stButton>button[kind="primary"]:hover {background:var(--teal-dark); border-color:var(--teal-dark);}
.stDownloadButton>button {border-radius:10px;}
div[data-testid="stForm"] {
  background: rgba(255,253,248,.72); border:1px solid var(--line); border-radius:22px;
  padding: 18px 20px 10px;
}

/* ---- 2026 visual refresh ---- */
.stApp {
  background:
    radial-gradient(1100px 520px at 4% -8%, rgba(15,107,104,.15), transparent 64%),
    radial-gradient(900px 460px at 102% 4%, rgba(228,113,87,.12), transparent 58%),
    linear-gradient(180deg, #faf7ef 0%, #f5f0e4 58%, #f8f4ea 100%);
}
.block-container {max-width: 1220px; padding-top: 1.35rem;}
h1, h2, h3 {letter-spacing: -.025em;}
h1, h2, .hero h1 {font-family: "Noto Serif SC", "Songti SC", "SimSun", serif;}
p {line-height: 1.72;}
.hero {
  border-radius: 28px;
  padding: 34px 38px 30px;
  background:
    radial-gradient(560px 260px at 88% 0%, rgba(255,255,255,.13), transparent 68%),
    linear-gradient(125deg, #0b3439 0%, #0f5c5a 52%, #17877d 100%);
  box-shadow: 0 24px 58px rgba(11,55,55,.22);
  border: 1px solid rgba(255,255,255,.10);
}
.hero:before {
  content: ""; position: absolute; inset: 0; pointer-events: none;
  background:
    repeating-linear-gradient(115deg, rgba(255,255,255,.035) 0 1px, transparent 1px 18px),
    radial-gradient(420px 240px at 8% 115%, rgba(228,113,87,.20), transparent 65%);
}
.hero:after {
  width: 430px; height: 430px; right: -130px; top: -230px;
  background: radial-gradient(circle, rgba(244,199,154,.22), transparent 66%);
}
.hero .eyebrow {color:#f0c9b5; letter-spacing:.24em; margin-bottom:10px;}
.hero h1 {font-size:2.28rem; text-shadow:0 2px 16px rgba(0,0,0,.10);}
.hero .chip {backdrop-filter: blur(8px); background:rgba(255,255,255,.10);}
.section-title {
  border-bottom:1px solid rgba(15,107,104,.13);
  padding-bottom:.55rem; margin:1.35rem 0 .8rem;
}
.section-title h2 {font-size:1.34rem; display:flex; align-items:center; gap:10px;}
.section-title h2:before {
  content:""; width:5px; height:23px; border-radius:99px;
  background:linear-gradient(180deg,var(--coral),#f0b18f); display:inline-block;
}
.section-title .hint {padding-bottom:2px;}
.card {border-radius:20px; box-shadow:0 10px 30px rgba(32,73,69,.06);}
.card:hover {box-shadow:0 14px 36px rgba(32,73,69,.09);}
.metric {
  border-radius:16px; border-top:3px solid rgba(15,107,104,.22);
  background:linear-gradient(180deg,#fffefa,#fbf8f0);
  box-shadow:0 6px 18px rgba(32,73,69,.04);
}
.metric.good {border-top-color:#4f9b78;} .metric.bad {border-top-color:#c26a5e;} .metric.warn {border-top-color:#c28a42;}
.day-card {border-radius:22px; box-shadow:0 12px 34px rgba(32,73,69,.06);}
.day-head {background:linear-gradient(90deg,#eef7f1,#fbf8f0 72%);}
.stButton>button {
  border-radius:12px; padding:.48rem .95rem; min-height:2.45rem;
  transition: transform .15s ease, box-shadow .15s ease, background .15s ease, border-color .15s ease;
}
.stButton>button:hover {transform:translateY(-1px); box-shadow:0 8px 18px rgba(20,73,68,.12);}
.stButton>button[kind="primary"] {
  background:linear-gradient(135deg,#0f6b68,#16857d); border:0;
  box-shadow:0 8px 20px rgba(15,107,104,.24);
}
.stButton>button[kind="primary"]:hover {background:linear-gradient(135deg,#0b5755,#106f68);}
button[kind="primaryFormSubmit"] {
  background:linear-gradient(135deg,#0f6b68,#16857d) !important;
  color:#fff !important; border:0 !important;
  box-shadow:0 8px 20px rgba(15,107,104,.24);
}
button[kind="primaryFormSubmit"]:hover {background:linear-gradient(135deg,#0b5755,#106f68) !important;}
button[kind="primaryFormSubmit"] p, button[kind="primaryFormSubmit"] span,
button[kind="primaryFormSubmit"] div {color:#fff !important;}
button[kind="secondaryFormSubmit"] {border-radius:12px !important; border-color:#cfe0d7 !important;}
div[data-testid="stForm"] {
  background:linear-gradient(180deg,rgba(255,254,250,.96),rgba(253,250,242,.90));
  border:1px solid rgba(15,107,104,.14);
  border-radius:24px; padding:22px 24px 14px;
  box-shadow:0 18px 50px rgba(32,73,69,.08);
}
div[data-testid="stForm"] h2 {font-size:1.17rem; padding-bottom:8px; border-bottom:1px dashed #dbe7df;}
div[data-baseweb="input"], div[data-baseweb="select"] > div, div[data-baseweb="textarea"] {
  border-radius:12px !important; border-color:#d8e5de !important; background:#fffefa !important;
}
div[data-baseweb="input"]:focus-within, div[data-baseweb="select"] > div:focus-within, div[data-baseweb="textarea"]:focus-within {
  border-color:#0f6b68 !important; box-shadow:0 0 0 3px rgba(15,107,104,.12) !important;
}
div[data-testid="stWidgetLabel"] p {font-weight:600; color:#345156;}
.stCaption, [data-testid="stCaptionContainer"] {color:#6d8183;}
div[data-testid="stDeckGlJsonChart"] {
  border-radius:22px; overflow:hidden; border:1px solid rgba(15,107,104,.16);
  box-shadow:0 18px 45px rgba(23,73,68,.12); background:#eaf4f1;
}
div[data-testid="stDeckGlJsonChart"] > div {border-radius:22px;}
.stImage img {border-radius:14px;}
[data-testid="stExpander"] {border-radius:14px; border-color:#dbe7df;}
.access-wrap {
  max-width: 760px; margin: 8vh auto 0; padding: 42px 44px;
  border-radius: 28px; color: #f6fbf8;
  background:
    radial-gradient(520px 260px at 92% 0%, rgba(255,255,255,.14), transparent 68%),
    linear-gradient(125deg,#0b3439,#0f6b68 62%,#17877d);
  box-shadow: 0 26px 70px rgba(11,55,55,.24);
  position: relative; overflow: hidden;
}
.access-wrap:after {
  content:""; position:absolute; width:360px; height:360px; right:-120px; bottom:-190px;
  border-radius:50%; background:radial-gradient(circle,rgba(228,113,87,.23),transparent 67%);
}
.access-kicker {color:#f0c9b5;font-size:.72rem;letter-spacing:.24em;font-weight:800;}
.access-wrap h1 {color:#fff;font-size:2.25rem;line-height:1.25;margin:16px 0 12px;}
.access-wrap h1 em {font-style:normal;color:#ffd9c9;}
.access-wrap p {color:#d9eee8;max-width:620px;line-height:1.75;margin:0;}
.access-wrap + div {max-width:760px;margin:14px auto 0;}
.st-key-map_detail, .st-key-live_detail {
  background:linear-gradient(180deg,rgba(255,254,250,.98),rgba(252,248,239,.94));
  border:1px solid rgba(15,107,104,.14);
  border-radius:24px; padding:20px 22px 16px;
  box-shadow:0 16px 42px rgba(32,73,69,.08);
  margin-top:16px;
}
.st-key-map_detail .card-anchor, .st-key-live_detail .card-anchor {display:none;}
.st-key-map_detail h3, .st-key-live_detail h3 {font-size:1.55rem; margin-top:2px;}
.st-key-map_detail div[data-testid="stMetric"], .st-key-live_detail div[data-testid="stMetric"] {
  background:#f4f8f4; border:1px solid #e0ebe4; border-radius:14px; padding:10px 12px;
}
[data-testid="stSidebar"] [role="radiogroup"] {gap:.38rem;}
[data-testid="stSidebar"] [role="radiogroup"] label {
  border:1px solid rgba(255,255,255,.10); background:rgba(255,255,255,.045);
  border-radius:12px; padding:9px 11px; transition:all .15s ease;
}
[data-testid="stSidebar"] [role="radiogroup"] label:hover {background:rgba(255,255,255,.10); transform:translateX(2px);}
[data-testid="stSidebar"] [role="radiogroup"] label:has(input:checked) {
  background:#eaf6ef; border-color:#cbe6d9; box-shadow:0 4px 14px rgba(0,0,0,.10);
}
[data-testid="stSidebar"] [role="radiogroup"] label:has(input:checked) * {color:#0c4f4d !important;}
[data-testid="stSidebar"] [role="radiogroup"] label > div:first-child {display:none;}
[data-testid="stSidebar"] [role="radiogroup"] label p {font-weight:650; font-size:.86rem;}
@media (max-width: 860px) {
  .metrics {grid-template-columns: repeat(2, minmax(0,1fr));}
  .check-grid {grid-template-columns: 1fr;}
  .hero {padding:22px;}
  .hero h1 {font-size:1.65rem;}
  .stop-time {width:64px; flex-basis:64px;}
}
</style>
""",
    unsafe_allow_html=True,
)


# ---------------------------------------------------------------------------
# 数据与状态
# ---------------------------------------------------------------------------


@st.cache_resource(show_spinner=False)
def load_travel_data() -> TravelData:
    return TravelData.from_dir(DATA_DIR)


def read_json(path: Path) -> dict:
    with path.open("r", encoding="utf-8") as fh:
        return json.load(fh)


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


def load_saved_store() -> dict:
    if not SAVED_FILE.exists():
        return {"schema_version": "1.0", "updated_at": None, "plans": []}
    data = read_json(SAVED_FILE)
    if not isinstance(data, dict) or not isinstance(data.get("plans"), list):
        raise ValueError("saved_plans.json 结构不正确")
    return data


def save_saved_store(store: dict) -> None:
    store["updated_at"] = datetime.now().astimezone().isoformat(timespec="seconds")
    tmp = SAVED_FILE.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(store, ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(tmp, SAVED_FILE)


def upsert_plan(plan: dict) -> None:
    store = load_saved_store()
    plans = [p for p in store["plans"] if p.get("plan_id") != plan.get("plan_id")]
    plans.insert(0, deepcopy(plan))
    store["plans"] = plans[:30]
    save_saved_store(store)


def delete_saved_plan(plan_id: str) -> None:
    store = load_saved_store()
    store["plans"] = [p for p in store["plans"] if p.get("plan_id") != plan_id]
    save_saved_store(store)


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


def _hero(compact: bool = False) -> None:
    if compact:
        st.markdown(
            """
<div class="hero" style="padding:20px 26px;">
  <div class="eyebrow">AI × PYTHON · 项目实践 · 主题 5</div>
  <h1 style="font-size:1.55rem;margin-bottom:6px;">行迹 <em style="font-style:normal;color:#ffd9c9;">AI 出行规划</em></h1>
  <p style="font-size:.84rem;">把预算、日期和偏好变成一份能被逐项检查的行程。</p>
</div>
""",
            unsafe_allow_html=True,
        )
        return
    st.markdown(
        """
<div class="hero">
  <div class="eyebrow">AI × PYTHON · 项目实践 · 主题 5</div>
  <h1>把一次出行，<br><em style="font-style:normal;color:#ffd9c9;">排成能核对的一天一天。</em></h1>
  <p>填写日期、人数、预算和偏好，DeepSeek 提议景点顺序；Python 统一费用口径，检查时间、开放、交通和硬性限制。预算变了、晚到了、景点闭馆了，都可以用一句话调整，并重新核对全部条件。</p>
  <div class="chips">
    <span class="chip">预算与偏好</span>
    <span class="chip">约束检查</span>
    <span class="chip">行程重排</span>
    <span class="chip">教学样例 · 非实时</span>
  </div>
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


def render_daily(plan: dict, data: TravelData) -> None:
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
    for attraction in data.attractions.values():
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
            "lat": lat,
            "lon": lon,
            "label_lat": lat - 0.0022,
            "label": attraction.get("name", ""),
            "color": color,
            "tier_label": "候选景点",
            "price_label": "候选景点",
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
        "当前 36 家教学样例是虚构酒店，不能给它们配真实价格或真实照片。"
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
        and (not search or any(search in str(h.get(k, "")) for k in
                               ("name", "district", "area", "level_label", "description"))
             or any(search in str(x) for x in h.get("facilities", [])))
    ]
    if not filtered:
        st.warning("当前筛选条件下没有住宿，请放宽搜索、行政区、档次或价格。")
        return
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
    attraction_layer = pdk.Layer(
        "ScatterplotLayer",
        id="attractions",
        data=attraction_rows,
        get_position=["lon", "lat"],
        get_radius=90,
        radius_min_pixels=4,
        radius_max_pixels=10,
        get_fill_color="color",
        get_line_color=[255, 255, 255],
        line_width_min_pixels=1,
        stroked=True,
        filled=True,
        pickable=True,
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

    map_layers = [scatter, attraction_layer]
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

    selected = data.hotels.get(str(current_id))
    if not selected:
        return

    with st.container(key="map_detail"):
        st.markdown('<div class="card-anchor"></div>', unsafe_allow_html=True)
        st.caption("彩色圆点为酒店，彩色点为候选景点（蓝=海景、绿=自然、棕=人文、橙=亲子）；点击酒店标记查看详情。36 家同时显示时默认隐藏价格标签，打开上方开关可显示。底图为 OpenFreeMap Bright 彩色路网/POI 地图。")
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


def page_form(data: TravelData) -> None:
    if st.session_state.get("show_hotel_map"):
        page_hotel_map(data)
        return
    _hero()
    st.markdown(
        '<div class="metrics">'
        '<div class="metric"><div class="mini-label">STAYS</div>'
        f'<div class="num">{len(data.hotels)}</div>'
        '<div class="sub">住宿样例 · 覆盖 10 个行政区</div></div>'
        '<div class="metric"><div class="mini-label">PLACES</div>'
        f'<div class="num">{len(data.attractions)}</div>'
        '<div class="sub">候选景点 · 开放时间与门票</div></div>'
        '<div class="metric"><div class="mini-label">ORIGINS</div>'
        f'<div class="num">{len(data.origins)}</div>'
        '<div class="sub">出发城市 · 城际往返估算</div></div>'
        '<div class="metric good"><div class="mini-label">CHECKS</div>'
        '<div class="num">13/13</div>'
        '<div class="sub">校验器自测通过</div></div>'
        '</div>',
        unsafe_allow_html=True,
    )
    samples = load_samples()
    st.markdown(
        '<div class="card soft"><b>先选择一种演示起点</b>'
        '<div class="small-note" style="margin-top:4px;">样例会把条件填入表单；冲突样例用于演示“不悄悄忽略预算”。</div></div>',
        unsafe_allow_html=True,
    )
    cols = st.columns(len(samples) if samples else 1)
    for idx, sample in enumerate(samples):
        with cols[idx % len(cols)]:
            if st.button(sample.get("label", "载入样例"), key=f"sample_{sample.get('id', idx)}",
                         use_container_width=True):
                reset_for_request(sample["request"], NAV_FORM)
                st.toast(f"已载入：{sample.get('label')}")
                st.rerun()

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

    with st.form(f"request_form_{nonce}"):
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

        hotel_ids = list(data.hotels)
        hotel_labels = {k: f"{v.get('district', '')} · {v['name']} · ¥{v['price']['amount']}/间/晚" for k, v in data.hotels.items()}
        c1, c2 = st.columns([4.1, 1.15])
        with c1:
            hotel_id = st.selectbox(
                "住宿档位", options=hotel_ids,
                index=hotel_ids.index(request.get("hotel_id")) if request.get("hotel_id") in hotel_ids else 0,
                format_func=lambda x: hotel_labels[x],
                help="36 个教学样例，覆盖大连 10 个行政区；价格按每间每晚计，房间数按人数换算。",
            )
        with c2:
            st.markdown('<div style="height: 1.72rem;"></div>', unsafe_allow_html=True)
            map_clicked = st.form_submit_button(
                "地图选酒店", use_container_width=True,
                help="在大连地图上按价格/档次找酒店，查看设施图片与评价",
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
            must_visit = st.multiselect(
                "必去景点（硬性）", options=poi_ids,
                default=[p for p in request.get("must_visit", []) if p in poi_ids],
                format_func=lambda x: poi_labels.get(x, x),
            )
        with c2:
            avoid = st.multiselect(
                "不想去 / 避开", options=poi_ids,
                default=[p for p in request.get("avoid", []) if p in poi_ids],
                format_func=lambda x: poi_labels.get(x, x),
            )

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

        submitted = st.form_submit_button("生成行程并复核约束", type="primary", use_container_width=True)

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

    tabs = st.tabs(["每日行程", "费用明细", "约束检查", "数据来源", "待确认"])
    with tabs[0]:
        render_daily(plan, data)
    with tabs[1]:
        render_costs(plan)
    with tabs[2]:
        render_checks(plan)
    with tabs[3]:
        render_sources(plan, data)
    with tabs[4]:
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
    c1, c2, c3, c4 = st.columns([1.3, 1, 1, 1])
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
            use_container_width=True,
        )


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


def page_adjust(data: TravelData) -> None:
    _hero(compact=True)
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
                    key=f"download_{plan.get('plan_id')}",
                    use_container_width=True,
                )
            with c3:
                if st.button("删除", key=f"delete_{plan.get('plan_id')}", use_container_width=True):
                    st.session_state.delete_confirm_id = plan.get("plan_id")
            with c4:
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
