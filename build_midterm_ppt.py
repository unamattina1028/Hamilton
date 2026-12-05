from __future__ import annotations

from pathlib import Path

from PIL import Image
from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.shapes import MSO_CONNECTOR, MSO_SHAPE
from pptx.enum.text import MSO_ANCHOR, PP_ALIGN
from pptx.util import Inches, Pt

ROOT = Path(__file__).resolve().parent
ASSETS = ROOT / "assets" / "ppt"
OUT = ROOT / "行迹_AI出行规划_中期汇报.pptx"

# ---- palette ---------------------------------------------------------------
DARK = RGBColor(0x0B, 0x2B, 0x31)
DEEP = RGBColor(0x0F, 0x3E, 0x42)
TEAL = RGBColor(0x0F, 0x6B, 0x68)
TEAL_LIGHT = RGBColor(0x5E, 0xA9, 0x9D)
MINT = RGBColor(0xDF, 0xF0, 0xE7)
MINT_2 = RGBColor(0xEE, 0xF8, 0xF2)
CREAM = RGBColor(0xF7, 0xF2, 0xE8)
PAPER = RGBColor(0xFF, 0xFD, 0xF8)
INK = RGBColor(0x17, 0x33, 0x3A)
MUTED = RGBColor(0x60, 0x76, 0x7B)
LINE = RGBColor(0xD8, 0xE6, 0xDF)
CORAL = RGBColor(0xE4, 0x71, 0x57)
CORAL_SOFT = RGBColor(0xFB, 0xE8, 0xE1)
GOLD = RGBColor(0xC7, 0x9A, 0x5B)
GOLD_SOFT = RGBColor(0xF5, 0xEA, 0xD6)
WHITE = RGBColor(0xFF, 0xFF, 0xFF)
SHADOW = RGBColor(0xEA, 0xE3, 0xD7)

FONT = "Microsoft YaHei"
MONO = "Consolas"
W, H = 13.333, 7.5

prs = Presentation()
prs.slide_width = Inches(W)
prs.slide_height = Inches(H)
BLANK = prs.slide_layouts[6]


def rgb(value: RGBColor) -> str:
    return str(value)


def bg(slide, color=CREAM):
    shape = slide.shapes.add_shape(MSO_SHAPE.RECTANGLE, 0, 0, prs.slide_width, prs.slide_height)
    shape.fill.solid()
    shape.fill.fore_color.rgb = color
    shape.line.fill.background()
    shape.shadow.inherit = False
    return shape


def rect(slide, x, y, w, h, fill=PAPER, line=LINE, radius=True, lw=0.8, shape_type=None):
    st = shape_type or (MSO_SHAPE.ROUNDED_RECTANGLE if radius else MSO_SHAPE.RECTANGLE)
    shape = slide.shapes.add_shape(st, Inches(x), Inches(y), Inches(w), Inches(h))
    if fill is None:
        shape.fill.background()
    else:
        shape.fill.solid()
        shape.fill.fore_color.rgb = fill
    if line is None:
        shape.line.fill.background()
    else:
        shape.line.color.rgb = line
        shape.line.width = Pt(lw)
    shape.shadow.inherit = False
    return shape


def tx(slide, text, x, y, w, h, size=16, color=INK, bold=False, align=PP_ALIGN.LEFT,
       font=FONT, line=1.0, anchor=MSO_ANCHOR.TOP, space_after=0, italic=False):
    shape = slide.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(h))
    tf = shape.text_frame
    tf.word_wrap = True
    tf.margin_left = 0
    tf.margin_right = 0
    tf.margin_top = 0
    tf.margin_bottom = 0
    tf.vertical_anchor = anchor
    lines = str(text).split("\n")
    for i, raw in enumerate(lines):
        p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
        p.alignment = align
        p.space_before = Pt(0)
        p.space_after = Pt(space_after)
        p.line_spacing = line
        run = p.add_run()
        run.text = raw
        run.font.name = font
        run.font.size = Pt(size)
        run.font.bold = bold
        run.font.italic = italic
        run.font.color.rgb = color
    return shape


def chip(slide, text, x, y, w, h, fill=MINT, color=TEAL, size=9.5, bold=True, line=None):
    rect(slide, x, y, w, h, fill=fill, line=line, lw=0.6)
    tx(slide, text, x + 0.04, y + 0.015, w - 0.08, h - 0.03, size=size, color=color,
       bold=bold, align=PP_ALIGN.CENTER, anchor=MSO_ANCHOR.MIDDLE)


def header(slide, section, title, subtitle="", num=""):
    # small section tag
    tx(slide, section, 0.72, 0.42, 6.5, 0.28, size=10.5, color=TEAL, bold=True)
    line = slide.shapes.add_shape(MSO_SHAPE.RECTANGLE, Inches(0.6), Inches(0.76), Inches(0.055), Inches(0.30))
    line.fill.solid()
    line.fill.fore_color.rgb = CORAL
    line.line.fill.background()
    line.shadow.inherit = False
    tx(slide, title, 0.72, 0.82, 11.8, 0.62, size=26, color=INK, bold=True)
    if subtitle:
        tx(slide, subtitle, 0.74, 1.39, 11.9, 0.30, size=11.2, color=MUTED)


def footer(slide, page, label="行迹 · 中期汇报 · 2026.11.30"):
    line = slide.shapes.add_shape(MSO_SHAPE.RECTANGLE, Inches(0.6), Inches(7.16), Inches(12.1), Inches(0.008))
    line.fill.solid()
    line.fill.fore_color.rgb = LINE
    line.line.fill.background()
    line.shadow.inherit = False
    tx(slide, label, 0.62, 7.22, 8.5, 0.16, size=8.5, color=MUTED)
    tx(slide, f"{page:02d} / 11", 11.6, 7.22, 1.1, 0.16, size=8.5, color=MUTED, align=PP_ALIGN.RIGHT)


def down_arrow(slide, x, y, w=0.28, h=0.22, color=CORAL):
    shape = slide.shapes.add_shape(MSO_SHAPE.DOWN_ARROW, Inches(x), Inches(y), Inches(w), Inches(h))
    shape.fill.solid()
    shape.fill.fore_color.rgb = color
    shape.line.fill.background()
    shape.shadow.inherit = False


def right_arrow(slide, x, y, w=0.30, h=0.20, color=CORAL):
    shape = slide.shapes.add_shape(MSO_SHAPE.RIGHT_ARROW, Inches(x), Inches(y), Inches(w), Inches(h))
    shape.fill.solid()
    shape.fill.fore_color.rgb = color
    shape.line.fill.background()
    shape.shadow.inherit = False


def line(slide, x1, y1, x2, y2, color=LINE, width=1.2, dash=False):
    conn = slide.shapes.add_connector(MSO_CONNECTOR.STRAIGHT, Inches(x1), Inches(y1), Inches(x2), Inches(y2))
    conn.line.color.rgb = color
    conn.line.width = Pt(width)
    if dash:
        conn.line.dash_style = 4
    return conn


def picture_fit(slide, path, x, y, w, h, pad=0.0):
    path = Path(path)
    if not path.exists():
        rect(slide, x, y, w, h, fill=MINT_2, line=LINE)
        tx(slide, path.name, x + 0.1, y + h / 2 - 0.1, w - 0.2, 0.2, size=9, color=MUTED, align=PP_ALIGN.CENTER)
        return
    iw, ih = Image.open(path).size
    avail_w, avail_h = w - 2 * pad, h - 2 * pad
    scale = min(avail_w / iw, avail_h / ih)
    dw, dh = iw * scale, ih * scale
    px = x + (w - dw) / 2
    py = y + (h - dh) / 2
    slide.shapes.add_picture(str(path), Inches(px), Inches(py), width=Inches(dw), height=Inches(dh))


def image_card(slide, path, x, y, w, h, caption="", caption_color=INK):
    rect(slide, x, y, w, h + 0.27, fill=PAPER, line=LINE, lw=0.7)
    picture_fit(slide, path, x + 0.05, y + 0.05, w - 0.10, h - 0.10, pad=0)
    if caption:
        tx(slide, caption, x + 0.08, y + h + 0.06, w - 0.16, 0.18, size=8.6, color=caption_color, bold=True)


def note(slide, text):
    slide.notes_slide.notes_text_frame.text = text


# ===========================================================================
# 1. COVER
# ===========================================================================
s = prs.slides.add_slide(BLANK)
bg(s, DARK)

# subtle rings / route marks
for i, (x, y, d, c) in enumerate([
    (9.9, -1.2, 4.1, RGBColor(0x16, 0x4B, 0x4C)),
    (10.6, -0.6, 3.1, RGBColor(0x1B, 0x5A, 0x58)),
    (11.25, 0.0, 2.1, RGBColor(0x20, 0x6B, 0x66)),
]):
    o = s.shapes.add_shape(MSO_SHAPE.OVAL, Inches(x), Inches(y), Inches(d), Inches(d))
    o.fill.background()
    o.line.color.rgb = c
    o.line.width = Pt(0.8)
    o.shadow.inherit = False
route = s.shapes.add_shape(MSO_SHAPE.ARC, Inches(9.6), Inches(4.2), Inches(3.2), Inches(2.0))
route.fill.background()
route.line.color.rgb = RGBColor(0x45, 0x8B, 0x82)
route.line.width = Pt(1.0)
route.shadow.inherit = False
dot = s.shapes.add_shape(MSO_SHAPE.OVAL, Inches(11.95), Inches(4.53), Inches(0.13), Inches(0.13))
dot.fill.solid()
dot.fill.fore_color.rgb = CORAL
dot.line.fill.background()
dot.shadow.inherit = False

tx(s, "2026 · 计算思维与 Python 语言 · 项目实践 · 主题 5", 0.72, 0.50, 8.8, 0.30, size=10.5, color=RGBColor(0x9A, 0xC8, 0xBC), bold=True)
tx(s, "行迹", 0.68, 1.18, 5.2, 0.95, size=54, color=WHITE, bold=True)
tx(s, "AI 出行规划与行程调整助手", 0.72, 2.15, 8.2, 0.55, size=24, color=RGBColor(0xF5, 0xE9, 0xD3), bold=False)
tx(s, "让预算、时间、开放与交通约束，都能被逐项核对。", 0.74, 2.90, 9.3, 0.36, size=14, color=RGBColor(0xC9, 0xDE, 0xD4))
tx(s, "中 期 汇 报", 0.74, 3.60, 4.8, 0.28, size=11, color=CORAL, bold=True)

# completion card
rect(s, 9.62, 2.55, 2.95, 1.55, fill=RGBColor(0x10, 0x3A, 0x3D), line=RGBColor(0x2A, 0x65, 0x60), lw=0.8)
tx(s, "当前完成度", 9.82, 2.72, 1.6, 0.22, size=9, color=RGBColor(0x9E, 0xC7, 0xBB), bold=True)
tx(s, "90%", 9.78, 2.96, 1.5, 0.58, size=32, color=WHITE, bold=True)
tx(s, "主流程可运行", 11.25, 3.16, 1.15, 0.22, size=8.5, color=RGBColor(0xE5, 0xEF, 0xE8))
rect(s, 9.82, 3.62, 2.55, 0.10, fill=RGBColor(0x2A, 0x55, 0x53), line=None, radius=False)
rect(s, 9.82, 3.62, 2.30, 0.10, fill=CORAL, line=None, radius=False)
tx(s, "已完成主流程 · 剩余：线上同步 / 真实服务 / 试用", 9.82, 3.82, 2.55, 0.18, size=7.8, color=RGBColor(0xA9, 0xC8, 0xBF))

# metadata
meta_y = 5.62
line(s, 0.72, meta_y - 0.20, 12.15, meta_y - 0.20, color=RGBColor(0x2A, 0x55, 0x53), width=0.8)
items = [
    ("组  别", "第 5 组"),
    ("组  员", "吴天航 · 徐飞翔 · 肖健飞"),
    ("指导教师", "王宇新"),
    ("汇报日期", "2026.11.30"),
]
xs = [0.74, 2.45, 6.70, 9.75]
for (k, v), x in zip(items, xs):
    tx(s, k, x, meta_y, 1.5, 0.20, size=8.5, color=RGBColor(0x8D, 0xB7, 0xAC), bold=True)
    tx(s, v, x, meta_y + 0.26, 2.55 if k == "组  员" else 2.0, 0.30, size=11.5, color=WHITE)
tx(s, "学号：________ / ________ / ________（提交前补全）", 2.45, 6.93, 6.8, 0.18, size=8.2, color=RGBColor(0x9C, 0xBD, 0xB3))
tx(s, "教学样例数据 · 非实时 · 不构成预订依据", 9.75, 6.93, 2.8, 0.18, size=8.2, color=RGBColor(0x9C, 0xBD, 0xB3), align=PP_ALIGN.RIGHT)
note(s, "各位老师好，我们是第5组。中期版本已经把核心闭环跑通：需求、方案、校验、调整、保存和导出都能实际操作，当前完成度约90%。接下来我会先讲系统解决什么问题，再现场演示，然后重点讲技术架构、技术栈和两个核心模块。")

# ===========================================================================
# 3. SYSTEM OVERVIEW
# ===========================================================================
s = prs.slides.add_slide(BLANK)
bg(s, CREAM)
header(s, "02  /  中期更新", "从开题原型，到可演示、可验收的中期版本",
       "这次不重复背景，只讲新增、验证和剩余风险。")

# left: user scenario
rect(s, 0.60, 1.82, 3.82, 2.62, fill=DARK, line=None)
tx(s, "开题 → 中期", 0.84, 2.02, 1.4, 0.22, size=9, color=RGBColor(0xA9, 0xC8, 0xBF), bold=True)
tx(s, "从“能生成”\n到“能演示、能验收”。", 0.84, 2.30, 3.15, 0.86, size=16.5, color=WHITE, bold=True, line=1.28)
tx(s, "用户：第一次去大连、预算有限的年轻人", 0.84, 3.30, 3.25, 0.22, size=8.2, color=RGBColor(0xC7, 0xDD, 0xD4))
tx(s, "开题：10 住宿 / 基础闭环", 0.84, 3.58, 3.25, 0.22, size=8.2, color=RGBColor(0xC7, 0xDD, 0xD4))
tx(s, "中期：154 住宿 / 10 区 / 35 图", 0.84, 3.86, 3.25, 0.22, size=8.2, color=RGBColor(0xF0, 0xB6, 0xA4), bold=True)

# middle: flow
rect(s, 4.72, 1.82, 4.10, 4.36, fill=PAPER, line=LINE)
tx(s, "主流程", 4.95, 2.01, 1.2, 0.22, size=9, color=TEAL, bold=True)
flow = [
    ("1", "填写需求", "日期 · 人数 · 预算口径 · 偏好 · 必去/避开"),
    ("2", "生成方案", "候选过滤 · AI 选点 · 编译具体时刻"),
    ("3", "全量检查", "费用 / 时间 / 开放 / 交通 / 必去"),
    ("4", "调整或确认", "一句话改条件 · 重排 · 差异 · 保存"),
]
for i, (n, title, desc) in enumerate(flow):
    y = 2.36 + i * 0.91
    circle = s.shapes.add_shape(MSO_SHAPE.OVAL, Inches(4.96), Inches(y), Inches(0.32), Inches(0.32))
    circle.fill.solid()
    circle.fill.fore_color.rgb = TEAL
    circle.line.fill.background()
    circle.shadow.inherit = False
    tx(s, n, 4.96, y + 0.03, 0.32, 0.18, size=9, color=WHITE, bold=True, align=PP_ALIGN.CENTER)
    tx(s, title, 5.42, y - 0.02, 1.4, 0.24, size=11.2, color=INK, bold=True)
    tx(s, desc, 5.42, y + 0.24, 3.10, 0.22, size=8.2, color=MUTED)
    if i < 3:
        line(s, 5.12, y + 0.36, 5.12, y + 0.80, color=LINE, width=0.9)

# right: implemented / pending / not doing
rect(s, 9.10, 1.82, 3.58, 2.05, fill=MINT_2, line=LINE)
tx(s, "已完成", 9.32, 2.00, 1.0, 0.22, size=9, color=TEAL, bold=True)
tx(s, "主流程 / AI / 校验\n154 酒店地图 / 13 景点详情 / 35 图\n对比确认 / 取消确认 / 天气路线 / 日历", 9.32, 2.28, 3.10, 1.20, size=8.8, color=INK, line=1.45)

rect(s, 9.10, 4.02, 3.58, 1.05, fill=GOLD_SOFT, line=RGBColor(0xE8, 0xD2, 0xB0))
tx(s, "进行中", 9.32, 4.18, 1.0, 0.20, size=9, color=RGBColor(0x8B, 0x63, 0x2F), bold=True)
tx(s, "线上同步 · 真实酒店 Key\n移动端适配 · 用户试用", 9.32, 4.43, 3.10, 0.52, size=8.8, color=RGBColor(0x6C, 0x50, 0x2F), line=1.3)

rect(s, 9.10, 5.20, 3.58, 0.96, fill=CORAL_SOFT, line=RGBColor(0xF1, 0xCB, 0xBD))
tx(s, "暂不做", 9.32, 5.34, 1.0, 0.20, size=9, color=RGBColor(0x9B, 0x45, 0x32), bold=True)
tx(s, "支付 / 订票 / 实时票务 / 多城市联程", 9.32, 5.59, 3.10, 0.22, size=8.8, color=RGBColor(0x7A, 0x45, 0x35))

# runtime strip
rect(s, 0.60, 6.34, 12.10, 0.56, fill=PAPER, line=LINE)
tx(s, "运行方式", 0.80, 6.49, 0.9, 0.20, size=8.4, color=TEAL, bold=True)
tx(s, "Python 3.14.7  ·  Streamlit 1.66.1  ·  JSON 数据  ·  `streamlit run app.py`  ·  DeepSeek / 地图 / 天气需联网", 1.72, 6.47, 10.75, 0.24, size=8.8, color=INK)
footer(s, 2)
note(s, "这一页不再重复开题时的背景，而是讲中期增量：开题是基础闭环，中期补上了 154 家住宿、10 个行政区、35 张景点图、地图、对比确认、取消确认、天气路线和日历。中间保留主流程，右边明确已完成、进行中和暂不做，避免把“原型”说成“产品”。")

# ===========================================================================
# 4. DEMO
# ===========================================================================
s = prs.slides.add_slide(BLANK)
bg(s, CREAM)
header(s, "03  /  系统演示", "三分钟演示：从需求到可确认方案",
       "建议现场顺序：正常样例 → 预算冲突 → 晚到调整 → 保存 / 下载日历。")

image_card(s, ASSETS / "home.png", 0.60, 1.78, 6.15, 4.62, "① 需求表单：日期、预算、必去 / 避开、景点详情")
image_card(s, ASSETS / "map.png", 7.02, 1.78, 5.65, 2.00, "② 地图选酒店：154 家样例，可按景点筛选")
image_card(s, ASSETS / "detail.png", 7.02, 4.30, 2.64, 2.02, "③ 景点详情：多张实景图 + 左右切换")
image_card(s, ASSETS / "saved.png", 9.92, 4.30, 2.75, 2.02, "④ 方案对比：确认最终方案")

# demo cue strip
rect(s, 0.60, 6.67, 12.10, 0.32, fill=DARK, line=None)
tx(s, "演示口令", 0.78, 6.74, 0.8, 0.16, size=8, color=CORAL, bold=True)
tx(s, "填写 → 地图 → 生成 → 检查 → 一句话调整 → 保存 / 确认 → 下载日历", 1.62, 6.73, 10.85, 0.18, size=8.7, color=WHITE)
footer(s, 3)
note(s, "现场演示控制在三分钟内。先打开需求表单，指出必去/避开和景点详情；再进地图，用按景点筛选展示酒店；然后生成一个正常样例，展示费用和校验；最后演示一次预算冲突或晚到调整，并保存/下载日历。若网络或API不稳定，直接切换本地示例规划。")

# ===========================================================================
# 5. ARCHITECTURE
# ===========================================================================
s = prs.slides.add_slide(BLANK)
bg(s, CREAM)
header(s, "04  /  技术架构", "四层接力：每个箭头都有数据结构，每个模块都有代码位置",
       "界面不拼价格，AI 不碰金额，校验器独立于 Streamlit。")

cols = [
    {
        "x": 0.58, "color": TEAL, "no": "01", "name": "交互层", "code": "app.py",
        "role": "页面与会话状态",
        "items": ["page_form", "page_plan", "page_adjust", "page_saved"],
        "inp": "用户表单 / 按钮 / 导航",
        "out": "request dict · 页面状态",
        "fail": "字段错误就地提示；不丢输入",
    },
    {
        "x": 3.62, "color": RGBColor(0x4F, 0x95, 0x8B), "no": "02", "name": "编排层", "code": "app.py",
        "role": "把请求变成可校验方案",
        "items": ["generate_plan", "compile_days", "_do_generate", "upsert_plan"],
        "inp": "request + 候选集",
        "out": "plan dict · days / costs",
        "fail": "重试 / 修复 / 本地示例 / 取舍",
    },
    {
        "x": 6.66, "color": GOLD, "no": "03", "name": "引擎层", "code": "AI.py + validator.py",
        "role": "提议与规则分开",
        "items": ["propose_itinerary", "parse_adjustment", "validate_plan", "calculate_costs"],
        "inp": "候选 / 请求 / 方案",
        "out": "selection JSON · report",
        "fail": "白名单拒绝；issue 带字段",
    },
    {
        "x": 9.70, "color": DEEP, "no": "04", "name": "存储层", "code": "data/ + assets/",
        "role": "教学数据与持久化",
        "items": ["attractions.json", "lodging.json", "saved_plans.json", "attraction_media.json"],
        "inp": "结构化 JSON",
        "out": "数据 / 方案 / 图片",
        "fail": "临时文件 + 原子替换",
    },
]

for i, c in enumerate(cols):
    x = c["x"]
    rect(s, x, 1.76, 2.75, 3.82, fill=PAPER, line=LINE)
    rect(s, x, 1.76, 2.75, 0.44, fill=c["color"], line=None, radius=False)
    tx(s, f'{c["no"]}  {c["name"]}', x + 0.14, 1.85, 2.1, 0.22, size=9.5, color=WHITE, bold=True)
    tx(s, c["code"], x + 0.14, 2.30, 2.45, 0.20, size=8.0, color=c["color"], font=MONO, bold=True)
    tx(s, c["role"], x + 0.14, 2.55, 2.45, 0.24, size=10.8, color=INK, bold=True)
    for j, item in enumerate(c["items"]):
        ty = 2.92 + j * 0.27
        tx(s, "·", x + 0.16, ty, 0.12, 0.18, size=10, color=c["color"], bold=True)
        tx(s, item, x + 0.30, ty - 0.01, 2.28, 0.20, size=8.2, color=INK, font=MONO)
    line(s, x + 0.14, 4.05, x + 2.60, 4.05, color=LINE, width=0.7)
    tx(s, "IN", x + 0.14, 4.13, 0.28, 0.16, size=7.2, color=MUTED, bold=True)
    tx(s, c["inp"], x + 0.46, 4.13, 2.16, 0.18, size=7.5, color=MUTED)
    tx(s, "OUT", x + 0.14, 4.38, 0.35, 0.16, size=7.2, color=MUTED, bold=True)
    tx(s, c["out"], x + 0.50, 4.38, 2.10, 0.18, size=7.5, color=INK, bold=True)
    tx(s, "FAIL", x + 0.14, 4.68, 0.38, 0.16, size=7.2, color=CORAL, bold=True)
    tx(s, c["fail"], x + 0.52, 4.68, 2.08, 0.32, size=7.2, color=MUTED)

# arrows between columns
for i in range(3):
    x = cols[i]["x"] + 2.77
    right_arrow(s, x, 3.33, 0.26, 0.20, color=CORAL)
labels = ["request", "candidate\nselection", "plan + report"]
for i, label in enumerate(labels):
    x = cols[i]["x"] + 2.78
    tx(s, label, x - 0.10, 3.05, 0.52, 0.24, size=6.8, color=CORAL, align=PP_ALIGN.CENTER, line=0.9)

# bottom chain
tx(s, "一条完整调用链", 0.60, 5.78, 1.5, 0.22, size=9, color=MUTED, bold=True)
steps = [("1", "表单"), ("2", "候选过滤"), ("3", "AI 选点"), ("4", "编译时刻"), ("5", "复算校验"), ("6", "渲染 / 保存")]
for i, (n, label) in enumerate(steps):
    x = 0.62 + i * 2.02
    rect(s, x, 6.05, 1.72, 0.44, fill=MINT_2 if i % 2 == 0 else PAPER, line=LINE)
    tx(s, n, x + 0.12, 6.16, 0.18, 0.16, size=8, color=CORAL, bold=True)
    tx(s, label, x + 0.36, 6.14, 1.25, 0.20, size=8.8, color=INK, bold=True)
    if i < 5:
        right_arrow(s, x + 1.75, 6.20, 0.18, 0.12, color=CORAL)

# callout
rect(s, 0.60, 6.62, 12.10, 0.38, fill=DARK, line=None)
tx(s, "边界", 0.78, 6.71, 0.42, 0.16, size=7.8, color=CORAL, bold=True)
tx(s, "AI 只载荷「景点 ID / 顺序 / 主题」；金额、时刻、可行性全部由 Python 产生。", 1.28, 6.70, 11.10, 0.18, size=8.7, color=WHITE)
footer(s, 4)
note(s, "这一页对应报告里的总体架构图。四层从左到右：交互层收集请求，编排层编译行程，引擎层由 AI 和 validator 分工，存储层保存 JSON。每个模块下面都标了代码位置、输入、输出和失败方式。最关键的一句话是底部：AI 只传 ID、顺序和主题，金额和时刻不进入模型。")

# ===========================================================================
# 6. CALL CHAIN
# ===========================================================================
s = prs.slides.add_slide(BLANK)
bg(s, CREAM)
header(s, "04  /  技术架构", "一条完整调用链：从 request 到可保存的 plan",
       "每一步都说明输入、输出和失败怎么传，不让异常在层间消失。")

chain = [
    ("01", "page_form", "收集条件", 'request = {\n  dates, travelers,\n  budget, must/avoid\n}', "字段级校验；缺失即提示"),
    ("02", "candidates_for", "过滤候选", 'candidates =\n[13 个景点 brief]\n剔除 avoid / closed / 日期不可用', "无候选：明确拒绝，不调用 AI"),
    ("03", "AI.propose_itinerary", "AI 选点", '{"days":[{"date":...,\n "stops":[{"poi_id":...}]}]}', "DeepSeekError；结构/白名单拒绝"),
    ("04", "compile_days", "编译时刻", 'days[].items[]\nstart / end / transit\nstay / buffer', "PlanCompileError；先移除可选"),
    ("05", "validate_plan", "复算校验", 'costs + report\nissues[] / checks[]\nok / suggestions', "error 阻止确认；warning 提示"),
    ("06", "page_plan", "渲染与保存", 'UI + saved_plans.json\n+ .ics 日历', "OSError 提示；不覆盖旧方案"),
]
for i, (n, fn, title, shape, error) in enumerate(chain):
    col = i % 3
    row = i // 3
    x = 0.58 + col * 4.10
    y = 1.80 + row * 2.44
    rect(s, x, y, 3.82, 2.10, fill=PAPER, line=LINE)
    rect(s, x, y, 0.08, 2.10, fill=CORAL if i in (0, 5) else TEAL if i in (1, 4) else GOLD, line=None, radius=False)
    tx(s, n, x + 0.20, y + 0.14, 0.30, 0.18, size=8, color=CORAL, bold=True)
    tx(s, title, x + 0.52, y + 0.12, 1.98, 0.24, size=12.2, color=INK, bold=True)
    tx(s, fn, x + 0.20, y + 0.44, 3.35, 0.18, size=8.4, color=TEAL, font=MONO, bold=True)
    rect(s, x + 0.18, y + 0.70, 3.42, 0.72, fill=DARK, line=None)
    tx(s, shape, x + 0.28, y + 0.77, 3.25, 0.60, size=6.9, color=RGBColor(0xD8, 0xEE, 0xE4), font=MONO, line=1.0)
    tx(s, "异常 / 处理", x + 0.20, y + 1.53, 0.78, 0.16, size=6.8, color=CORAL, bold=True)
    tx(s, error, x + 0.96, y + 1.52, 2.70, 0.30, size=7.4, color=MUTED)

# arrows in chain, snake: 1->2->3, 3->4 down, 4->5->6
for i in range(2):
    right_arrow(s, 0.58 + i * 4.10 + 3.84, 2.66, 0.22, 0.16, color=CORAL)
for i in range(1, 2):
    right_arrow(s, 0.58 + i * 4.10 + 3.84, 5.12, 0.22, 0.16, color=CORAL)

# exception bus
rect(s, 0.58, 6.62, 12.12, 0.40, fill=CORAL_SOFT, line=RGBColor(0xF1, 0xCB, 0xBD))
tx(s, "异常总线", 0.78, 6.71, 0.76, 0.18, size=7.8, color=RGBColor(0x9B, 0x45, 0x32), bold=True)
tx(s, "DeepSeekError → 重试 / 本地示例   ·   PlanCompileError → 修复 / 取舍   ·   RequestValidationError → 字段定位   ·   DataError → 阻止继续", 1.62, 6.70, 10.82, 0.18, size=7.7, color=RGBColor(0x7A, 0x45, 0x35))
footer(s, 5)
note(s, "这一页对应报告里的数据流图和异常传递。六步分别是表单、候选过滤、AI、编译、校验、渲染保存。每一张卡片都写了数据形态和失败处理。下面的异常总线说明：失败不会被吞掉，要么重试，要么给字段级错误，要么明确进入取舍。")

# ===========================================================================
# 7. TECH STACK
# ===========================================================================
s = prs.slides.add_slide(BLANK)
bg(s, CREAM)
header(s, "05  /  技术栈更新", "版本升级与新增组件：只保留闭环所需的东西",
       "与开题相比，新增地图、天气、景点图片和自定义景点组件；核心仍是 Python + Streamlit。")

rows = [
    ("语言", "Python 3.14.7", "规则、数据、校验、编排", "app.py / validator.py / AI.py", "标准库覆盖日期、金额、JSON；课程主线"),
    ("界面", "Streamlit 1.66.1", "单页 Web、会话状态、导航", "app.py · page_* / sidebar", "Python 原生、开发快、适合课堂演示"),
    ("地图", "PyDeck 0.9.3 + MapLibre\nOpenFreeMap Bright", "酒店/景点图层、路线地图", "page_hotel_map / render_route_map", "图层与选区能力强；底图免 token"),
    ("网络", "Requests 2.34.2", "DeepSeek / Open-Meteo / SerpApi", "AI.py / weather.py / hotel_live.py", "超时、重试、错误码可控"),
    ("智能", "DeepSeek Chat Completions", "选点、分天、调整解析", "AI.py · propose_itinerary", "语义组织强；JSON 契约；成本低"),
    ("规则", "标准库 + validator.py", "费用、时间、开放、交通", "validator.py · validate_plan", "独立复算、可单测、不依赖界面"),
    ("存储", "JSON 文件 + 原子写", "13 景点 / 154 酒店 / 32 出发地 / 21 来源", "data/*.json / saved_plans.json", "可读、可审、零数据库；教学规模"),
    ("外部", "Open-Meteo / Wikimedia\nSerpApi（可选）", "天气 / 景点图 / 实时酒店", "weather.py / assets/attractions / hotel_live.py", "失败可降级；Key 只放 secrets"),
]

tbl_x, tbl_y, tbl_w = 0.58, 1.78, 12.14
col_widths = [0.95, 2.55, 2.55, 3.15, 2.94]
row_h = [0.38] + [0.48] * len(rows)
table_shape = s.shapes.add_table(len(rows) + 1, len(col_widths), Inches(tbl_x), Inches(tbl_y), Inches(tbl_w), Inches(sum(row_h)))
table = table_shape.table
for i, w in enumerate(col_widths):
    table.columns[i].width = Inches(w)
for i, h in enumerate(row_h):
    table.rows[i].height = Inches(h)
headers = ["层次", "组件 / 版本", "用途", "调用位置", "选型理由"]
for j, head in enumerate(headers):
    cell = table.cell(0, j)
    cell.text = head
    cell.fill.solid()
    cell.fill.fore_color.rgb = DARK
    cell.margin_left = Inches(0.08)
    cell.margin_right = Inches(0.06)
    cell.margin_top = Inches(0.04)
    cell.margin_bottom = Inches(0.02)
    p = cell.text_frame.paragraphs[0]
    p.font.name = FONT
    p.font.size = Pt(8.4)
    p.font.bold = True
    p.font.color.rgb = WHITE

for i, row in enumerate(rows, 1):
    for j, value in enumerate(row):
        cell = table.cell(i, j)
        cell.text = value
        cell.fill.solid()
        cell.fill.fore_color.rgb = PAPER if i % 2 else MINT_2
        cell.margin_left = Inches(0.08)
        cell.margin_right = Inches(0.06)
        cell.margin_top = Inches(0.03)
        cell.margin_bottom = Inches(0.02)
        tf = cell.text_frame
        tf.word_wrap = True
        for p in tf.paragraphs:
            p.font.name = FONT
            p.font.size = Pt(7.8)
            p.font.color.rgb = INK if j != 0 else TEAL
            p.font.bold = j == 0

rect(s, 0.60, 6.28, 12.10, 0.72, fill=PAPER, line=LINE)
tx(s, "依赖清单", 0.80, 6.36, 0.86, 0.16, size=7.8, color=TEAL, bold=True)
tx(s, "requirements.txt：streamlit / requests / pydeck  ·  密钥：.streamlit/secrets.toml  ·  无需数据库、GPU、前端构建链", 1.74, 6.35, 10.75, 0.18, size=7.8, color=INK)
tx(s, "代码结构", 0.80, 6.60, 0.86, 0.16, size=7.8, color=TEAL, bold=True)
tx(s, "Hamilton/  ├ app.py  ├ AI.py  ├ validator.py  ├ weather.py  ├ hotel_live.py  ├ data/*.json  ├ components/attraction_picker  └ assets/", 1.74, 6.59, 10.75, 0.18, size=7.2, color=MUTED)
footer(s, 6)
note(s, "这一页只讲与开题不同的部分：Python 从 3.10 升到 3.14.7，Streamlit 固定到 1.66.1，新增 PyDeck/OpenFreeMap 地图、Open-Meteo 天气、Wikimedia 景点图和自定义景点选择组件。表格仍然保留用途、调用位置和选型理由，方便老师核对代码。")

# ===========================================================================
# 8. AI MODULE
# ===========================================================================
s = prs.slides.add_slide(BLANK)
bg(s, CREAM)
header(s, "06  /  核心模块 1", "AI 只做提议：选点、分天、主题，不碰金额",
       "模型输出先过结构校验和白名单，再进入编译；不可靠的输出不能污染预算结论。")

# left process
rect(s, 0.60, 1.82, 5.55, 4.45, fill=PAPER, line=LINE)
tx(s, "输入 / 处理 / 输出", 0.84, 2.00, 2.2, 0.22, size=9, color=TEAL, bold=True)
items = [
    ("输入", "request_brief + 13 个候选景点 + 日期可用性 + 上次方案 / 校验反馈"),
    ("调用", "AI.py::propose_itinerary → DeepSeekClient.chat_json；60s 超时；失败重试"),
    ("结构", "_validate_itinerary_payload：日期逐日一致、stops 非空、poi_id 白名单、duration 可解析"),
    ("输出", "feasible / days / stops / theme / reason / assumptions / pending；不含价格与最终时刻"),
]
for i, (k, v) in enumerate(items):
    y = 2.38 + i * 0.91
    chip(s, k, 0.84, y, 0.55, 0.22, fill=MINT if k != "输出" else GOLD_SOFT, color=TEAL if k != "输出" else RGBColor(0x8B, 0x63, 0x2F), size=7.8)
    tx(s, v, 1.50, y - 0.02, 4.38, 0.72, size=8.6, color=INK, line=1.25)

# code box
rect(s, 6.42, 1.82, 6.32, 3.88, fill=DARK, line=None)
tx(s, "AI OUTPUT  /  JSON CONTRACT", 6.66, 2.02, 3.2, 0.20, size=7.8, color=CORAL, bold=True)
code = '''{
  "feasible": true,
  "days": [
    {"date": "2026-11-30",
     "theme": "海边慢行",
     "stops": [
       {"poi_id": "xinghai_square"},
       {"poi_id": "laohutan"}
     ]}
  ],
  "assumptions": ["..."],
  "pending": ["..."]
}'''
tx(s, code, 6.66, 2.32, 5.82, 2.72, size=8.7, color=RGBColor(0xD8, 0xEE, 0xE4), font=MONO, line=1.12)
tx(s, "拒绝：编造 id / 日期漂移 / 空 stops / 非 JSON / 写出金额", 6.66, 5.12, 5.80, 0.22, size=8.2, color=RGBColor(0xF0, 0xB6, 0xA4))

# bottom flow
rect(s, 0.60, 6.42, 12.12, 0.46, fill=MINT_2, line=LINE)
tx(s, "失败路径", 0.80, 6.53, 0.75, 0.18, size=8, color=CORAL, bold=True)
tx(s, "无 Key → 本地示例    ·    429/超时 → 保留旧方案 + 重试    ·    连续两次结构失败 → 明确失败，不生成“差不多”的方案", 1.62, 6.52, 10.85, 0.20, size=8.2, color=INK)
footer(s, 7)
note(s, "第一个核心模块是 AI。它的职责被刻意收窄：只输出 feasible、days、stops、theme、reason、assumptions、pending，不输出价格和最终时刻。右侧是 JSON 契约，左侧是输入、调用、结构校验和输出。模型一旦编造 ID、日期漂移或写出金额，系统直接拒绝，不会进入费用计算。")

# ===========================================================================
# 9. VALIDATOR MODULE
# ===========================================================================
s = prs.slides.add_slide(BLANK)
bg(s, CREAM)
header(s, "06  /  核心模块 2", "Python 定账：费用、时刻、开放与交通必须可复算",
       "validator.py 不依赖 Streamlit，也不访问网络；可以单独运行、单独测试。")

# left formulas
rect(s, 0.60, 1.80, 5.60, 4.02, fill=PAPER, line=LINE)
tx(s, "统一费用口径", 0.84, 1.98, 2.2, 0.22, size=9, color=TEAL, bold=True)
formulas = [
    ("门票", "单价 × 人数（或 1）× 次数", "per_person / per_group"),
    ("住宿", "单价 × ceil(人数 ÷ 每间可住) × 晚数", "per_room_per_night"),
    ("餐饮", "单价 × 人数 × 餐次", "per_person_per_meal"),
    ("市内交通", "单价 × 人数（或车次）× 段数", "per_person / per_group"),
    ("城际交通", "单价 × 人数 × 往返次数", "per_person, round_trip"),
]
for i, (name, formula, unit) in enumerate(formulas):
    y = 2.34 + i * 0.70
    tx(s, name, 0.84, y, 0.85, 0.20, size=9.2, color=INK, bold=True)
    tx(s, formula, 1.70, y - 0.01, 3.10, 0.20, size=8.2, color=INK)
    tx(s, unit, 1.70, y + 0.20, 2.55, 0.16, size=6.9, color=MUTED, font=MONO)
tx(s, "预算为“人均”时：先 × 人数换成全团上限，再与纳入预算合计比较。", 0.84, 5.52, 5.08, 0.22, size=7.4, color=CORAL)

# right checks
rect(s, 6.48, 1.80, 6.24, 3.28, fill=PAPER, line=LINE)
tx(s, "全量校验 / 13 项内置自测", 6.72, 1.98, 2.8, 0.22, size=9, color=TEAL, bold=True)
checks = [
    ("预算", "纳入合计 ≤ 全团上限；区分包含 / 未包含"),
    ("时间", "先后、重叠、到达 / 离开、返程缓冲"),
    ("开放", "周几、最后入场、闭馆 / 不可用日期"),
    ("交通", "逐段耗时、接驳、打车 / 公交 / 混合"),
    ("硬条件", "必去不能少；避开 / 闭馆不能出现"),
    ("数据", "来源、适用期、核验状态、缺失字段"),
]
for i, (k, v) in enumerate(checks):
    col = i % 2
    row = i // 2
    x = 6.72 + col * 2.92
    y = 2.36 + row * 0.82
    chip(s, k, x, y, 0.50, 0.20, fill=MINT, color=TEAL, size=7.4)
    tx(s, v, x + 0.56, y - 0.02, 2.22, 0.56, size=7.5, color=INK, line=1.12)

# bottom: failure handling
rect(s, 0.60, 6.56, 12.12, 0.38, fill=CORAL_SOFT, line=RGBColor(0xF1, 0xCB, 0xBD))
tx(s, "无解时", 0.80, 6.65, 0.58, 0.18, size=8, color=RGBColor(0x9B, 0x45, 0x32), bold=True)
tx(s, "render_infeasible 列出缺口 + 取舍：提高预算 / 换经济住宿 / 移除必去 / 降低餐饮 / 缩短行程；不生成“差不多”的方案。", 1.42, 6.64, 11.00, 0.18, size=8.0, color=RGBColor(0x7A, 0x45, 0x35))

# code path strip
rect(s, 0.60, 6.00, 12.12, 0.46, fill=DARK, line=None)
tx(s, "代码路径", 0.80, 6.11, 0.66, 0.18, size=7.6, color=CORAL, bold=True)
tx(s, "validator.py::validate_request → calculate_costs → validate_plan → evaluate_plan；报告含 error / warning / info 和字段定位。", 1.55, 6.10, 10.90, 0.18, size=7.9, color=WHITE)
footer(s, 8)
note(s, "第二个核心模块是 validator。左边是五类费用的统一换算公式，右边是六类检查。关键点是：预算口径先统一成全团，再比较；必去不能少，避开和闭馆不能出现；每条问题都带字段和建议。底部是失败处理：无解时列出缺口和取舍，不生成一个看似成功的方案。")

# ===========================================================================
# 10. DATA
# ===========================================================================
s = prs.slides.add_slide(BLANK)
bg(s, CREAM)
header(s, "07  /  数据与存储", "小规模、可追溯、可复核：JSON 不是临时文件",
       "每条记录带来源、适用期和核验状态；读取、校验、保存都有明确边界。")

# stats
stats = [("13", "候选景点"), ("154", "住宿样例"), ("32", "出发地"), ("21", "来源记录")]
for i, (n, label) in enumerate(stats):
    x = 0.60 + i * 1.72
    tx(s, n, x, 1.78, 0.90, 0.34, size=20, color=TEAL, bold=True)
    tx(s, label, x, 2.12, 1.05, 0.18, size=8.0, color=MUTED)

# file table
rows = [
    ("attractions.json", "13 个景点 + 开放 / 门票 / 坐标 / 来源", "选点与校验"),
    ("lodging.json", "154 个住宿样例，覆盖 10 个行政区", "住宿选择 / 房间数"),
    ("transport.json", "169 个交通节点 + 耗时 / 费用参数", "市内接驳"),
    ("origins.json", "32 个出发地 + 城际往返", "预算与到达"),
    ("sources.json", "21 条来源 + 整理日期 / 适用期", "可追溯"),
    ("saved_plans.json", "用户方案 + 请求 + 校验 + 状态", "保存 / 对比 / 确认"),
]
tbl = s.shapes.add_table(len(rows) + 1, 3, Inches(0.60), Inches(2.52), Inches(6.55), Inches(3.48)).table
for i, w in enumerate([1.55, 3.65, 1.35]):
    tbl.columns[i].width = Inches(w)
for i in range(len(rows) + 1):
    tbl.rows[i].height = Inches(0.40 if i == 0 else 0.46)
for j, head in enumerate(["文件", "内容", "用途"]):
    cell = tbl.cell(0, j)
    cell.text = head
    cell.fill.solid()
    cell.fill.fore_color.rgb = DARK
    cell.margin_left = Inches(0.07)
    cell.margin_right = Inches(0.05)
    p = cell.text_frame.paragraphs[0]
    p.font.name = FONT
    p.font.size = Pt(8.2)
    p.font.bold = True
    p.font.color.rgb = WHITE
for i, row in enumerate(rows, 1):
    for j, value in enumerate(row):
        cell = tbl.cell(i, j)
        cell.text = value
        cell.fill.solid()
        cell.fill.fore_color.rgb = PAPER if i % 2 else MINT_2
        cell.margin_left = Inches(0.07)
        cell.margin_right = Inches(0.05)
        cell.margin_top = Inches(0.03)
        p = cell.text_frame.paragraphs[0]
        p.font.name = FONT
        p.font.size = Pt(7.2)
        p.font.color.rgb = TEAL if j == 0 else INK
        p.font.bold = j == 0

tx(s, "另有 169 个交通节点 · 35 张景点图片 · 4 个已保存方案", 0.60, 5.84, 6.55, 0.20, size=7.4, color=MUTED)

# ER-ish diagram
rect(s, 7.46, 2.10, 5.28, 4.62, fill=PAPER, line=LINE)
tx(s, "请求 → 方案 → 校验：一条可持久化的链", 7.68, 2.28, 4.8, 0.22, size=8.8, color=TEAL, bold=True)
boxes = {
    "Request": (7.78, 2.66, 1.48, 0.54),
    "Plan": (9.78, 2.66, 1.48, 0.54),
    "Day": (9.78, 3.62, 1.48, 0.54),
    "Stop": (9.78, 4.58, 1.48, 0.54),
    "Attraction": (7.78, 4.58, 1.48, 0.54),
    "Hotel / Origin": (7.78, 3.62, 1.48, 0.54),
}
for name, (x, y, w, h) in boxes.items():
    rect(s, x, y, w, h, fill=MINT_2, line=LINE, lw=0.7)
    tx(s, name, x + 0.05, y + 0.15, w - 0.10, 0.22, size=7.2, color=INK, bold=True, align=PP_ALIGN.CENTER)
# connectors
line(s, 9.26, 2.93, 9.78, 2.93, color=TEAL, width=1.0)
line(s, 10.52, 3.20, 10.52, 3.62, color=TEAL, width=1.0)
line(s, 10.52, 4.16, 10.52, 4.58, color=TEAL, width=1.0)
line(s, 9.78, 4.85, 9.26, 4.85, color=TEAL, width=1.0)
line(s, 8.52, 3.20, 8.52, 3.62, color=TEAL, width=1.0)
line(s, 9.26, 2.93, 9.78, 2.93, color=TEAL, width=1.0)
tx(s, "1", 9.45, 2.74, 0.16, 0.14, size=6.2, color=CORAL, bold=True)
tx(s, "N", 10.58, 3.34, 0.16, 0.14, size=6.2, color=CORAL, bold=True)
tx(s, "N", 10.58, 4.30, 0.16, 0.14, size=6.2, color=CORAL, bold=True)

# bottom notes
tx(s, "存储选择", 7.68, 5.46, 0.8, 0.18, size=7.8, color=TEAL, bold=True)
tx(s, "没有数据库：可读、可 diff、可课程评审；写入用临时文件 + 原子替换；不覆盖损坏文件。", 8.54, 5.45, 3.92, 0.40, size=7.4, color=MUTED, line=1.2)
tx(s, "数据不是“真房价”：酒店 / 餐饮为虚拟教学样例；来源与待确认项在方案页明确展示。", 7.68, 5.95, 4.80, 0.40, size=7.4, color=MUTED, line=1.2)

footer(s, 9)
note(s, "数据这一页先给规模：13 个景点、154 个住宿、32 个出发地、21 条来源、169 个交通节点、35 张景点图片。左边是 JSON 文件清单，右边是简化的 E-R 链：请求生成方案，方案包含天、天包含 stop，stop 指向景点；请求还关联酒店和出发地。最后强调 JSON 的可审性和原子写。")

# ===========================================================================
# 11. TESTS
# ===========================================================================
s = prs.slides.add_slide(BLANK)
bg(s, CREAM)
header(s, "08  /  测试与验证", "能演示，也能在命令行复现",
       "规则自测、场景测试、界面加载和外部服务失败分开验证。")

metrics = [("13/13", "validator 自测"), ("0", "页面加载异常"), ("154", "酒店下拉覆盖"), ("35", "景点图片链接"), ("3", "边界场景组")]
for i, (n, label) in enumerate(metrics):
    x = 0.60 + i * 2.45
    rect(s, x, 1.78, 2.20, 0.78, fill=PAPER, line=LINE)
    tx(s, n, x + 0.13, 1.88, 1.05, 0.32, size=17, color=TEAL if i < 4 else CORAL, bold=True)
    tx(s, label, x + 0.13, 2.23, 1.70, 0.18, size=7.4, color=MUTED)

rows = [
    ("规则自测", "validator.py 内置 13 项", "13/13 通过", "通过"),
    ("正常样例", "北京 2 人 / 总预算 4200 / 2 天", "生成两日方案，费用与约束通过", "通过"),
    ("预算冲突", "必去门票 440 元，门票预算 300 元", "缺口 140 元 + 取舍建议，不生成成功", "通过"),
    ("晚到调整", "第二天 10:30 出发", "第二天首项后移，重新全量校验", "通过"),
    ("闭馆 / 避开", "必去与避开重叠 / 闭馆", "请求拒绝或自动移除，不静默通过", "通过"),
    ("脏数据 / 缺失", "缺失 source / 非法 JSON / 文件不可读", "明确错误，不覆盖旧文件", "通过"),
    ("界面加载", "AppTest 直接运行 app.py", "0 个页面异常", "通过"),
]
table = s.shapes.add_table(len(rows) + 1, 4, Inches(0.60), Inches(2.82), Inches(8.10), Inches(3.48)).table
for i, w in enumerate([1.20, 2.65, 3.30, 0.95]):
    table.columns[i].width = Inches(w)
for i in range(len(rows) + 1):
    table.rows[i].height = Inches(0.38 if i == 0 else 0.43)
for j, head in enumerate(["类型", "输入 / 用例", "预期 / 观察", "结果"]):
    cell = table.cell(0, j)
    cell.text = head
    cell.fill.solid()
    cell.fill.fore_color.rgb = DARK
    cell.margin_left = Inches(0.07)
    p = cell.text_frame.paragraphs[0]
    p.font.name = FONT
    p.font.size = Pt(8.0)
    p.font.bold = True
    p.font.color.rgb = WHITE
for i, row in enumerate(rows, 1):
    for j, value in enumerate(row):
        cell = table.cell(i, j)
        cell.text = value
        cell.fill.solid()
        cell.fill.fore_color.rgb = PAPER if i % 2 else MINT_2
        cell.margin_left = Inches(0.07)
        cell.margin_right = Inches(0.04)
        p = cell.text_frame.paragraphs[0]
        p.font.name = FONT
        p.font.size = Pt(7.15)
        p.font.color.rgb = TEAL if j == 0 or j == 3 else INK
        p.font.bold = j == 3

# right side: edge cases
rect(s, 8.95, 2.82, 3.75, 3.48, fill=DARK, line=None)
tx(s, "边界条件", 9.18, 3.02, 1.2, 0.22, size=9, color=CORAL, bold=True)
edges = [
    ("空数据", "无候选 → 不调用 AI；无方案 → 明确提示"),
    ("脏数据", "非法 JSON / 缺来源 → 阻止继续，保留旧文件"),
    ("超规模", "1–7 天 / 1–8 人 / 13 景点边界由字段和校验限制"),
    ("服务不可用", "超时 / 429 / 401 → 重试、保留旧方案、本地示例"),
]
for i, (k, v) in enumerate(edges):
    y = 3.40 + i * 0.70
    chip(s, k, 9.18, y, 0.66, 0.22, fill=RGBColor(0x24, 0x55, 0x53), color=RGBColor(0xE6, 0xF0, 0xE8), size=7.0)
    tx(s, v, 9.92, y - 0.02, 2.48, 0.54, size=7.2, color=RGBColor(0xCB, 0xDF, 0xD6), line=1.15)
tx(s, "测试证据是命令，不是截图。", 9.18, 6.06, 2.8, 0.20, size=7.6, color=RGBColor(0xF0, 0xB6, 0xA4), bold=True)

footer(s, 10)
note(s, "测试这一页按四层讲：规则自测、场景测试、界面加载、外部服务失败。左上角 13/13 是 validator 内置自测，0 是 AppTest 页面异常，154 和 35 是当前数据规模。右边是边界条件：空数据、脏数据、超规模和外部服务不可用。测试结果都可以通过命令复现，不是只截一张成功图。")

# ===========================================================================
# 12. TEAM & PROGRESS
# ===========================================================================
s = prs.slides.add_slide(BLANK)
bg(s, CREAM)
header(s, "09  /  中期进度", "中期进度：90% 已完成，剩下的是交付打磨",
       "分工不变，重点从“做功能”转向“补证据、补降级、补试用”。")

members = [
    ("A", "吴天航", "需求 / 数据 / 界面", ["✓ 表单 / 154 住宿 / 地图 / 35 图", "→ 试用反馈与移动端适配", "交付：数据与界面证据"]),
    ("B", "徐飞翔", "AI / 编排 / 状态", ["✓ 契约 / 重试 / 保存 / 确认", "→ 真实酒店 Key 与降级", "交付：AI 调用与失败记录"]),
    ("C", "肖健飞", "校验 / 测试 / 文档", ["✓ 13/13 / 场景 / 报告", "→ 最终测试证据 / 答辩", "交付：validator 与回归结果"]),
]
for i, (tag, name, role, deliverables) in enumerate(members):
    x = 0.58 + i * 4.08
    rect(s, x, 1.82, 3.82, 3.02, fill=PAPER, line=LINE)
    rect(s, x, 1.82, 0.08, 3.02, fill=TEAL if i == 0 else GOLD if i == 1 else CORAL, line=None, radius=False)
    tx(s, tag, x + 0.24, 2.00, 0.30, 0.20, size=8, color=CORAL, bold=True)
    tx(s, name, x + 0.54, 1.98, 1.2, 0.28, size=15, color=INK, bold=True)
    tx(s, role, x + 0.24, 2.38, 3.20, 0.22, size=8.4, color=TEAL, bold=True)
    for j, d in enumerate(deliverables):
        tx(s, "·", x + 0.26, 2.80 + j * 0.42, 0.10, 0.18, size=9, color=CORAL, bold=True)
        tx(s, d, x + 0.42, 2.78 + j * 0.42, 3.00, 0.36, size=7.5, color=MUTED, line=1.1)

# progress bar
rect(s, 0.60, 5.12, 12.10, 0.12, fill=RGBColor(0xE5, 0xEC, 0xE6), line=None, radius=False)
rect(s, 0.60, 5.12, 10.89, 0.12, fill=CORAL, line=None, radius=False)
tx(s, "当前完成度 90%", 0.60, 5.30, 2.2, 0.22, size=8.4, color=CORAL, bold=True)
tx(s, "剩余 10%：线上同步 · 真实酒店 Key / 降级 · 用户试用 · 移动端 · 最终材料", 3.10, 5.30, 9.35, 0.22, size=8.2, color=MUTED)

# timeline
tx(s, "里程碑", 0.60, 5.78, 0.70, 0.20, size=8.2, color=TEAL, bold=True)
milestones = [
    ("11/02", "开题", False), ("11/09", "MVP", False), ("11/16", "校验 / 调整", False),
    ("11/23", "地图 / 保存", False), ("11/30", "中期", True), ("12/07", "试用 / 交付", False),
]
line(s, 0.72, 6.20, 12.55, 6.20, color=LINE, width=1.5)
for i, (date_s, label, current) in enumerate(milestones):
    x = 0.70 + i * 2.10
    o = s.shapes.add_shape(MSO_SHAPE.OVAL, Inches(x), Inches(6.07), Inches(0.26), Inches(0.26))
    o.fill.solid()
    o.fill.fore_color.rgb = CORAL if current else TEAL
    o.line.color.rgb = PAPER
    o.line.width = Pt(1.5)
    o.shadow.inherit = False
    tx(s, date_s, x - 0.12, 6.36, 0.62, 0.16, size=7.2, color=CORAL if current else MUTED, bold=current)
    tx(s, label, x - 0.28, 6.53, 0.95, 0.16, size=7.2, color=INK if current else MUTED, bold=current)

# callout
rect(s, 0.60, 6.94, 12.10, 0.24, fill=RGBColor(0xEF, 0xF6, 0xF1), line=None)
tx(s, "下一步不是继续堆功能，而是把失败案例、真实服务降级和交付材料补到可验收。", 0.78, 6.99, 11.70, 0.16, size=7.4, color=TEAL)
footer(s, 11)
note(s, "这一页不是重复开题时的分工表，而是讲中期状态：三个人职责不变，但每个人的卡片都区分了已完成和进行中。整体从 11 月 2 日开题推进到 11 月 30 日中期，完成度约 90%；剩余 10% 集中在线上同步、真实酒店服务和降级、用户试用、移动端和最终材料。")

prs.save(OUT)
print(f"saved {OUT} slides={len(prs.slides)}")
