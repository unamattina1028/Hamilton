"""Shared Streamlit theme CSS."""

from __future__ import annotations

import streamlit as st

THEME_CSS = r"""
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
.hero {display:flex; align-items:center; gap:28px; justify-content:space-between;}
.hero.compact {display:block;}
.hero-copy {position:relative; z-index:2; flex:1 1 auto; min-width:0;}
.hero-gallery {
  position:relative; z-index:2; flex:0 0 38%; max-width:430px; height:272px;
  display:grid; grid-template-columns:repeat(3, 1fr); grid-template-rows:1.18fr 1fr;
  gap:7px;
}
.hero-photo {position:relative; overflow:hidden; border-radius:14px; background:#123f42; box-shadow:0 14px 26px rgba(0,0,0,.18);}
.hero-photo.wide {grid-column:1 / 4; grid-row:1;}
.hero-photo img {width:100%; height:100%; object-fit:cover; display:block; transition:transform .5s ease;}
.hero-photo:hover img {transform:scale(1.04);}
.hero-photo:after {content:""; position:absolute; inset:0; background:linear-gradient(180deg,transparent 50%,rgba(2,20,23,.68)); pointer-events:none;}
.hero-photo span {position:absolute; left:9px; bottom:7px; z-index:2; color:#fff; font-size:.68rem; font-weight:700; letter-spacing:.02em; text-shadow:0 1px 4px rgba(0,0,0,.5);}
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
.weather-grid {display:grid;grid-template-columns:repeat(auto-fit,minmax(150px,1fr));gap:10px;margin:8px 0 12px;}
.weather-card {background:linear-gradient(180deg,#f8fcf8,#edf6f1);border:1px solid #d9e9df;border-radius:16px;padding:12px 14px;}
.weather-day {font-size:.68rem;letter-spacing:.12em;color:#6b8484;font-weight:800;}
.weather-icon {font-size:1.5rem;margin-top:4px;}
.weather-main {font-weight:800;color:#183e42;margin-top:2px;}
.weather-meta {font-size:.72rem;color:#6b8182;margin-top:3px;}
.weather-alert {border-left:4px solid #d99a4e;background:#fff9ee;border-radius:0 12px 12px 0;padding:10px 13px;margin:8px 0;font-size:.78rem;color:#75512b;}
.budget-bars {margin-top:8px;}
.budget-bar-row {display:flex;align-items:center;gap:10px;margin:7px 0;font-size:.76rem;}
.budget-bar-label {width:82px;flex:0 0 82px;color:#496366;}
.budget-bar-track {flex:1;height:9px;background:#e8f0eb;border-radius:99px;overflow:hidden;}
.budget-bar-track span {display:block;height:100%;border-radius:99px;}
.budget-bar-amount {width:82px;flex:0 0 82px;text-align:right;font-weight:800;color:#17333a;}
.route-legend-row {display:flex;gap:8px;flex-wrap:wrap;margin-top:9px;}
.route-legend {display:inline-flex;align-items:center;gap:6px;background:#f4f8f4;border:1px solid #dce9e1;border-radius:999px;padding:4px 9px;font-size:.72rem;color:#526b6d;}
.route-legend i {width:9px;height:9px;border-radius:50%;display:inline-block;}
.attraction-legend {display:flex;align-items:center;gap:6px;flex-wrap:wrap;background:#f5faf7;border:1px solid #d8e9df;border-radius:14px;padding:9px 11px;margin:10px 0 3px;}
.attraction-legend .legend-label {font-size:.7rem;letter-spacing:.1em;color:#54716e;font-weight:800;margin-right:3px;}
.attraction-chip {display:inline-flex;align-items:center;gap:5px;background:#fffefa;border:1px solid #dbe9e1;border-radius:999px;padding:3px 8px;font-size:.72rem;color:#345653;}
.attraction-chip b {display:inline-flex;align-items:center;justify-content:center;width:16px;height:16px;border-radius:50%;background:#0f6b68;color:#fff;font-size:.62rem;}
.calendar-fallback {display:flex;align-items:center;justify-content:center;gap:7px;flex-wrap:wrap;margin:7px 0 3px;}
.calendar-fallback a {font-size:.67rem;color:#0f6b68;text-decoration:underline;text-underline-offset:2px;}
.calendar-fallback a.primary-fallback {
  display:inline-block;background:#0f6b68;color:#fff;text-decoration:none;
  border-radius:8px;padding:6px 10px;font-weight:700;
  box-shadow:0 4px 10px rgba(15,107,104,.16);
}
.calendar-fallback a.primary-fallback:hover {background:#0b5753;}
.calendar-fallback .sep {color:#a1b4ae;font-size:.65rem;}
.calendar-url {margin-top:2px;text-align:center;color:#758b86;font-size:.62rem;line-height:1.45;}
.calendar-url code {background:#eef7f1;border:1px solid #dbe9e1;border-radius:5px;padding:1px 4px;color:#155c56;font-size:.6rem;}
.compare-table th:first-child, .compare-table td:first-child {width:110px;}
.compare-table td.best {background:#e8f6ed;color:#176a4c;font-weight:800;}
.compare-final {background:linear-gradient(135deg,#eef7f1,#fffaf0);border:1px solid #d4e8dc;border-radius:16px;padding:14px 16px;margin:4px 0 10px;}
.confirm-state {background:linear-gradient(135deg,#edf8f1,#fffdf7);border:1px solid #cfe8da;border-radius:14px;padding:12px 14px;margin:8px 0 10px;}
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
  .plan-steps {grid-template-columns:1fr; gap:8px; margin:20px 0 2px;}
  .plan-arrow {display:none;}
  .plan-step small {font-size:.64rem;}
  [data-testid="stVerticalBlockBorderWrapper"] {padding:17px 16px 15px; border-radius:18px;}
  .metrics {grid-template-columns: repeat(2, minmax(0,1fr));}
  .check-grid {grid-template-columns: 1fr;}
  .hero {padding:22px; display:block;}
  .hero h1 {font-size:1.65rem;}
  .hero-gallery {max-width:none; width:100%; height:230px; margin-top:16px;}
  .stop-time {width:64px; flex-basis:64px;}
}
"""


POLISH_CSS = r"""
/* ---- app shell & typography ------------------------------------------- */
html, body, [data-testid="stAppViewContainer"] {
  font-family: "Microsoft YaHei", "PingFang SC", "Noto Sans SC", sans-serif;
}
.block-container {max-width:1240px; padding-top:1.15rem; padding-bottom:3.4rem;}
h1, h2, h3 {color:var(--ink);}
h2 {letter-spacing:-.035em;}
p {color:#335256;}
[data-testid="stCaptionContainer"] p {color:#718683; font-size:.76rem; letter-spacing:.01em;}
hr {border-color:rgba(15,107,104,.12);}

/* ---- section heading --------------------------------------------------- */
.section-title {
  display:flex; align-items:flex-end; justify-content:space-between; gap:20px;
  border-bottom:1px solid rgba(15,107,104,.13); padding-bottom:.62rem;
  margin:1.7rem 0 .95rem;
}
.section-title h2 {
  font-family:"Noto Serif SC","Songti SC","SimSun",serif;
  font-size:1.34rem; line-height:1.25; display:flex; align-items:center; gap:10px;
}
.section-title h2:before {
  content:""; width:4px; height:23px; border-radius:99px;
  background:linear-gradient(180deg,var(--coral),#f0b18f); display:inline-block;
}
.section-title .hint {
  max-width:55%; text-align:right; color:#829390; font-size:.72rem;
  line-height:1.45; padding-bottom:2px;
}

/* ---- sidebar ----------------------------------------------------------- */
[data-testid="stSidebar"] {
  border-right:1px solid rgba(255,255,255,.06);
  box-shadow:10px 0 30px rgba(9,36,38,.08);
}
[data-testid="stSidebar"] [role="radiogroup"] {gap:5px;}
[data-testid="stSidebar"] [role="radiogroup"] label {
  padding:8px 10px; border-radius:12px; transition:all .18s ease;
}
[data-testid="stSidebar"] [role="radiogroup"] label:has(input:checked) {
  background:linear-gradient(110deg,#eaf6ef,#f7fbf8);
  border-color:#c7e4d8; box-shadow:0 5px 16px rgba(0,0,0,.12);
}
[data-testid="stSidebar"] [role="radiogroup"] label:has(input:checked) p {
  color:#0b4e4c !important; font-weight:750;
}
[data-testid="stSidebar"] [data-testid="stMarkdownContainer"] p {line-height:1.55;}

/* ---- buttons ----------------------------------------------------------- */
.stButton > button, .stDownloadButton > button {
  min-height:40px; border-radius:12px; border:1px solid #d5e4db;
  background:#fffdf8; color:#174c4a; font-weight:650; letter-spacing:.01em;
  box-shadow:0 2px 0 rgba(15,107,104,.03); transition:all .18s ease;
}
.stButton > button:hover, .stDownloadButton > button:hover {
  border-color:#9fcbbd; background:#f4fbf7; color:#0b5652;
  transform:translateY(-1px); box-shadow:0 7px 18px rgba(15,107,104,.12);
}
.stButton > button[kind="primary"], .stDownloadButton > button[kind="primary"] {
  border:0; color:#fff;
  background:linear-gradient(115deg,#0d5e5b,#138078);
  box-shadow:0 8px 18px rgba(15,107,104,.20);
}
.stButton > button[kind="primary"]:hover {
  color:#fff; background:linear-gradient(115deg,#0a4e4b,#0f6b68);
  box-shadow:0 11px 24px rgba(15,107,104,.26);
}
.stButton > button:focus-visible, .stDownloadButton > button:focus-visible {
  outline:2px solid #79bcae; outline-offset:2px;
}

/* ---- form controls ----------------------------------------------------- */
[data-testid="stWidgetLabel"] p {
  color:#34575a; font-size:.79rem; font-weight:700; letter-spacing:.01em;
}
[data-baseweb="input"], [data-baseweb="select"] > div, [data-baseweb="textarea"] {
  border-radius:12px !important; background:#fffdf8 !important;
  border-color:#d9e6df !important; transition:border-color .18s ease, box-shadow .18s ease;
}
[data-baseweb="input"]:focus-within, [data-baseweb="select"]:focus-within,
[data-baseweb="textarea"]:focus-within {
  border-color:#79bcae !important; box-shadow:0 0 0 3px rgba(15,107,104,.10) !important;
}
[data-baseweb="input"] input, [data-baseweb="select"] input,
[data-baseweb="textarea"] textarea {font-size:.86rem; color:#183c3f;}
[data-baseweb="tag"] {border-radius:8px !important; background:#eaf6ef !important; color:#155c56 !important;}
[data-baseweb="tag"] span {font-size:.72rem;}
[data-testid="stDateInput"] input, [data-testid="stTimeInput"] input {font-variant-numeric:tabular-nums;}

/* ---- tabs -------------------------------------------------------------- */
[data-testid="stTabs"] [data-baseweb="tab-list"] {
  gap:4px; padding:5px; border-radius:14px; background:#eef6f1;
  border:1px solid #dcebe3;
}
[data-testid="stTabs"] button[role="tab"] {
  height:36px; padding:0 16px; border-radius:10px; color:#597571;
  font-weight:650; font-size:.8rem; transition:all .16s ease;
}
[data-testid="stTabs"] button[role="tab"]:hover {background:rgba(255,255,255,.6); color:#0d5e5b;}
[data-testid="stTabs"] button[role="tab"][aria-selected="true"] {
  color:#0c5753; background:#fffdf8; box-shadow:0 3px 10px rgba(15,107,104,.10);
}
[data-testid="stTabs"] [data-baseweb="tab-highlight"] {display:none;}

/* ---- expanders, metrics, alerts --------------------------------------- */
[data-testid="stExpander"] {
  border:1px solid #dce9e2; border-radius:14px; background:#fffdf8;
  margin-bottom:9px; box-shadow:0 5px 16px rgba(15,70,64,.045); overflow:hidden;
}
[data-testid="stExpander"] summary {padding:10px 14px; font-weight:650; color:#264d4e;}
[data-testid="stExpander"] summary:hover {background:#f5fbf7;}
[data-testid="stMetric"] {
  background:#fffdf8; border:1px solid #dce9e2; border-radius:14px;
  padding:12px 14px; box-shadow:0 5px 16px rgba(15,70,64,.045);
}
[data-testid="stMetric"] label {color:#718783; font-size:.72rem; font-weight:700;}
[data-testid="stMetricValue"] {color:#123f42; font-size:1.28rem; font-weight:750;}
[data-testid="stAlert"] {
  border-radius:13px; border:1px solid #dce9e2; background:#fbfdf9;
  box-shadow:0 4px 14px rgba(15,70,64,.04);
}
[data-testid="stAlert"] p {font-size:.8rem;}

/* ---- custom cards ------------------------------------------------------ */
.card, .metrics, .check-grid {border-radius:16px;}
.metric {
  transition:transform .18s ease, box-shadow .18s ease, border-color .18s ease;
}
.metric:hover {
  transform:translateY(-2px); border-color:#bcded1;
  box-shadow:0 12px 26px rgba(15,70,64,.10);
}
.metric .num {letter-spacing:-.035em;}
.chip {transition:background .15s ease, transform .15s ease;}
.chip:hover {background:rgba(255,255,255,.18); transform:translateY(-1px);}
.day-card {border-radius:14px; box-shadow:0 4px 14px rgba(15,70,64,.035);}

/* ---- home sample actions ---------------------------------------------- */
.stButton > button[kind="secondary"] {background:rgba(255,253,248,.92);}
.stButton > button[kind="secondary"]:hover {background:#fff;}

.form-subhead {
  display:flex; align-items:center; gap:9px;
  margin:20px 0 7px; padding-top:13px;
  border-top:1px solid rgba(15,107,104,.10);
  color:#5d7c78; font-size:.67rem; font-weight:800; letter-spacing:.13em;
  text-transform:uppercase;
}
.form-subhead:before {
  content:""; width:6px; height:6px; border-radius:50%; background:var(--coral);
  box-shadow:0 0 0 3px rgba(228,113,87,.12);
}

.hero-cta {
  display:inline-flex; align-items:center; gap:9px; margin-top:15px;
  padding:9px 16px; border-radius:10px; text-decoration:none;
  color:#0d4543; background:#f3e7d3; font-size:.8rem; font-weight:800;
  border:1px solid rgba(255,255,255,.38);
  box-shadow:0 7px 18px rgba(0,0,0,.12);
  transition:transform .18s ease, box-shadow .18s ease, background .18s ease;
}
.hero-cta span {font-size:1rem; line-height:1; transition:transform .18s ease;}
.hero-cta:hover {background:#fff8e9; transform:translateY(-1px); box-shadow:0 10px 24px rgba(0,0,0,.18);}
.hero-cta:hover span {transform:translateY(2px);}

/* ---- homepage transition strip ---------------------------------------- */
.plan-steps {
  display:grid; grid-template-columns:1fr auto 1fr auto 1fr;
  align-items:center; gap:12px; max-width:880px;
  margin:26px auto 4px;
}
.plan-step {display:flex; align-items:center; gap:10px; min-width:0;}
.plan-step .num {
  display:inline-flex; flex:0 0 auto; align-items:center; justify-content:center;
  width:28px; height:28px; border-radius:9px; background:#e6f3ec;
  color:#0f6b68; font-size:.6rem; font-weight:800;
}
.plan-step b {display:block; color:#234a4b; font-size:.78rem; line-height:1.3;}
.plan-step small {display:block; color:#81938e; font-size:.65rem; line-height:1.35; margin-top:2px;}
.plan-arrow {color:#e47157; font-size:1rem; opacity:.8;}
#plan-form {scroll-margin-top:18px;}

/* ---- form card --------------------------------------------------------- */
.st-key-plan_form_card,
[data-testid="stVerticalBlockBorderWrapper"] {
  background:rgba(255,253,248,.90);
  border:1px solid #d9e7df !important;
  border-radius:22px;
  padding:22px 26px 20px;
  box-shadow:0 16px 38px rgba(15,70,64,.065);
}
.trust-band {
  display:flex; justify-content:space-between; gap:18px; flex-wrap:wrap;
  border-top:1px solid rgba(15,107,104,.11);
  margin:18px 2px 6px; padding-top:11px;
  color:#84948f; font-size:.64rem; letter-spacing:.02em;
}
.trust-band b {color:#52726e;}

/* ---- contrast fixes --------------------------------------------------- */
.stButton > button p, .stDownloadButton > button p,
[data-testid="stTabs"] button[role="tab"] p,
[data-testid="stSidebar"] .stButton > button p,
[data-testid="stSidebar"] .stDownloadButton > button p {
  color:inherit !important;
}
[data-testid="stSidebar"] p,
[data-testid="stSidebar"] [data-testid="stMarkdownContainer"] p,
[data-testid="stSidebar"] label p,
[data-testid="stSidebar"] [data-testid="stCaptionContainer"] p {
  color:#b9d5cc !important;
}
[data-testid="stSidebar"] [role="radiogroup"] label:has(input:checked) p {
  color:#0b4e4c !important; font-weight:750;
}
[data-testid="stSidebar"] .stButton > button,
[data-testid="stSidebar"] .stDownloadButton > button {
  background:rgba(255,255,255,.055) !important;
  border:1px solid rgba(255,255,255,.17) !important;
  color:#e8f5ef !important;
  box-shadow:none !important;
}
[data-testid="stSidebar"] .stButton > button:hover,
[data-testid="stSidebar"] .stDownloadButton > button:hover {
  background:rgba(255,255,255,.12) !important;
  border-color:rgba(255,255,255,.28) !important;
  color:#fff !important;
}
[data-testid="stSidebar"] [data-testid="stExpander"] {
  background:rgba(255,255,255,.035); border-color:rgba(255,255,255,.12);
  box-shadow:none;
}
[data-testid="stSidebar"] [data-testid="stExpander"] summary {color:#d8ece5;}
[data-testid="stSidebar"] [data-baseweb="input"] {
  background:rgba(255,255,255,.94) !important; border-color:rgba(255,255,255,.22) !important;
}
[data-testid="stSidebar"] [data-baseweb="input"] input {color:#17333a !important;}

/* ---- responsive ------------------------------------------------------- */
@media (max-width: 860px) {
  .block-container {padding-left:1rem; padding-right:1rem; padding-top:.7rem;}
  .section-title {align-items:flex-start; gap:10px;}
  .section-title .hint {max-width:48%; font-size:.68rem;}
  [data-testid="stTabs"] button[role="tab"] {padding:0 11px; font-size:.74rem;}
}
@media (max-width: 620px) {
  .section-title {display:block;}
  .section-title .hint {max-width:none; text-align:left; margin-top:5px;}
  .block-container {padding-left:.65rem; padding-right:.65rem;}
}
"""

def inject_theme() -> None:
    """Inject the app-wide visual theme once per page run."""
    st.markdown(f"<style>{THEME_CSS}{POLISH_CSS}</style>", unsafe_allow_html=True)
