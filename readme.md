# 行迹 · AI 出行规划与行程调整助手

> 计算思维与 Python 语言 · 项目实践 · 第 5 个主题  
> **Streamlit + DeepSeek API + Python 约束/费用校验 + JSON 教学数据**

一个能填写出行需求、生成每日行程、检查时间与费用、并接受自然语言调整的出行应用。  
每次调整后重新核对全部约束，保存方案，并明确列出尚需确认的信息。

**重要说明：本项目所有景点、价格、开放时间、交通耗时与房态均为教学样例，不是实时数据，不构成预订依据。** 出行前必须以景区、酒店、铁路/航空和地图服务的官方信息为准。

---

## 1. 先看它解决什么

普通 AI 旅行回答常见三个问题：

1. 看起来合理，但没有算过总价；
2. 景点顺序和开放时间、交通耗时对不上；
3. 用户改了一个条件后，只改了局部，整天的安排悄悄失效。

「行迹」把职责拆开：

| 角色 | 负责什么 | 不负责什么 |
|---|---|---|
| DeepSeek | 从候选景点中选点、按天组织顺序、给主题与理由、解析自然语言调整 | 不决定价格、不决定最终时刻、不宣布预算通过 |
| Python | 根据景点 ID 查数据、算交通、编译具体时刻、换算费用、检查全部约束、生成差异 | 不编造景点 |
| 用户 | 确认预算口径、硬性限制、调整取舍、最终确认方案 | — |

这样即使模型返回了不存在的景点或错误的价格，也不会进入最终预算结论。

---

## 2. 核心功能

### 2.1 填写需求

- 出行日期：1–7 天
- 人数：1–8 人
- 出发地：大连本地 + 4 个直辖市 + 27 个省会/首府，共 32 个选项
- 预算：全团总预算或人均预算
- 预算包含：门票、住宿、餐饮、市内交通、城际交通（多选）
- 偏好：看海、自然、人文、亲子、美食、夜景、摄影、不赶路
- 节奏：轻松 / 适中 / 紧凑
- 住宿、餐饮、市内交通档位
- 地图选酒店：154 个教学住宿样例，覆盖大连 10 个行政区，每个行政区至少 12 家、每个景点周边至少 5 家；景点使用白色描边编号标记，可按景点筛选附近住宿；地图使用彩色道路/POI 底图、矢量地貌和候选景点标记，可按行政区筛选，点选后查看设施示意图与虚拟教学评价（地图底图需联网，图片和评价均为教学样例）
- 实时酒店（可选）：配置 `SERPAPI_KEY` 后，可从 Google Hotels 查询真实酒店价格、评分和真实图片；实时结果与虚构样例分开，不会混用
- 每日路线地图：按天显示颜色、景点顺序和交通路径
- 天气与雨天备选：Open-Meteo 天气预报、降雨提示和室内替代建议
- 方案对比：最多 3 个保存方案并排比较费用、交通时间、景点数与校验状态；对比后可直接确认“最终方案”
- 调整与确认页可载入已保存的确认方案，并对已确认方案执行“取消确认”，恢复为草稿而不删除方案
- 导出：JSON、日历 `.ics`（完整版含景点 + 到达/返程 + 住宿；兼容版仅景点，便于 Windows 日历/Outlook 导入）和预算构成图
- 必去景点、避开景点（13 个候选景点）
- 景点详情：必去/避开的下拉选项中每一项都有“查看详情”，展示介绍、门票、开放信息、待确认项和 2–3 张 Wikimedia Commons 实景图片，可用左右按钮切换
- 景点详情：选择任意候选景点，查看介绍、门票、开放信息、待确认项与 Wikimedia Commons 实景图片
- 第一天到达时间、最后一天离开时间
- 补充说明
- 三个演示样例：正常两日、预算冲突、第二天晚出发

缺少关键条件时在表单内逐项提示；日期范围、人数范围即时检查。

### 2.2 生成方案

- DeepSeek 从 `data/attractions.json` 的候选景点里选点并按天排序。
- Python 编译具体时刻：
  - 第一天从到达时间 + 车站/机场到住宿的接驳开始；
  - 景点之间插入交通段；
  - 根据开放时间等待开门，拒绝超过闭馆/最后入场；
  - 最后一天预留 90 分钟返程进站缓冲；
  - 时间放不下时，优先移除**可选**景点，必去景点不会被悄悄删除。
- 费用统一换算为全团口径：
  - 门票：`per_person` / `per_group` × 次数；
  - 住宿：房间数（`ceil(人数/每间可住)`）× 晚数 × 每间每晚；
  - 餐饮：人 × 餐次；
  - 市内交通：逐段按人数/车次与距离估算；
  - 城际交通：往返人均 × 人数。
- 只把用户勾选的费用类别计入“纳入预算合计”；未勾选类别仍展示。
- 校验预算、时间先后、开放/最后入场、交通衔接、必去/避开、节奏、数据时效。
- 区分“已核对 / 估算 / 待确认”，并列出待确认信息。

### 2.3 自然语言调整

支持例如：

- `把总预算降到 2600 元`
- `第二天 10:30 再出发`
- `老虎滩闭馆，换一个`
- `不去旅顺博物馆`
- `加上星海广场作为必去`
- `预算减少 300 元`
- `人均预算 2500`

流程：

1. DeepSeek 把自然语言解析成结构化变更补丁（白名单字段）；
2. 展示“原值 → 新值”，用户确认；
3. 合并请求，未提到的条件保持不变；
4. 重新选点、编译、计算、全量校验；
5. 展示调整原因、景点增删、预算变化与复查结果。

如果 AI 未配置或解析失败，可以使用本地规则解析常见明确说法。AI 调用失败时保留输入和旧方案，并提供重试。

### 2.4 不可行时说明取舍

例如“两人必去老虎滩，门票纳入总预算 300 元”：

- 老虎滩教学门票 220 元/人 × 2 = 440 元；
- 最低门票已经超过 300 元；
- 不会生成“看起来成功”的方案；
- 页面列出未满足条件、预算下界、缺口，并给出：
  - 提高预算到最低必要金额；
  - 移除某个必去景点；
  - 换经济住宿；
  - 降低餐饮档位；
  - 缩短行程。

### 2.5 保存与恢复

- 保存到 `data/saved_plans.json`（JSON）。
- 采用临时文件 + 原子替换，写入失败不会破坏原文件。
- 可载入恢复、删除、下载单个方案 JSON。
- 恢复时会按当前数据重新校验，而不是直接相信旧结论。
- 文件缺失/损坏/写入失败有明确提示。

---

## 3. 项目结构

```text
Hamilton/
├── app.py                       Streamlit 入口、页面、导航与状态编排
├── planner_core.py              行程生成、选点、时刻编译与修复（无 Streamlit 依赖）
├── calendar_export.py           ICS 导出：景点 + 到达/返程 + 住宿，稳定 UID / 折行
├── plan_store.py                已保存方案的原子 JSON 读写
├── ui_theme.py                  全局主题 CSS
├── ui_components.py             Hero、通用 HTML 渲染与格式化
├── AI.py                        DeepSeek 客户端、行程提议 Prompt、调整解析与白名单过滤
├── hotel_live.py                SerpApi Google Hotels 实时酒店适配器
├── components/attraction_picker/ 自定义景点多选组件（每项带查看详情）
├── weather.py                   Open-Meteo 天气适配器
├── validator.py                 费用换算、时间/开放/交通/预算/必去校验、自测
├── PROJECT_PLAN.md              项目计划与验收标准
├── requirements.txt             Python 依赖
├── tests/test_calendar_export.py .ics 导出回归测试
├── readme.md                    本文件
├── .gitignore
├── .streamlit/
│   ├── config.toml              主题配置
│   └── secrets.toml.example     密钥配置示例（不含真实 Key）
├── assets/hotels/             酒店设施示意图（8 张）
├── assets/attractions/        景点实景图（每个景点 2–3 张，Wikimedia Commons）
├── assets/hero/               首页主题图（星海广场夜景 / 星海湾大桥 / 东港水城 / 滨海路，用户提供素材）
└── data/
    ├── catalog.json             目的地、偏好标签、节奏、预算类别、数据政策
    ├── attractions.json         13 个景点：开放时间、最后入场、门票、时长、来源
    ├── attraction_media.json    景点实景图片列表、原图页与来源说明
    ├── transport.json           交通节点坐标、公共交通/打车参数、接驳缓冲
    ├── origins.json             32 个出发地的城际往返费用/耗时
    ├── lodging.json             154 个住宿样例（覆盖 10 个行政区，含设施、评价与地图信息）
    ├── dining.json              3 个餐饮档位
    ├── sources.json             来源清单、整理日期、适用期、状态
    ├── sample_requests.json     正常/冲突/晚出发样例
    └── saved_plans.json         用户保存方案（初始为空）
```

`app.py` 只保留入口、页面和 Streamlit 状态；规划算法在 `planner_core.py`，日历导出在 `calendar_export.py`，保存读写在 `plan_store.py`。所有业务数据都在 `data/*.json` 中；酒店设施示意图在 `assets/hotels/`。地图底图使用 OpenFreeMap Bright 彩色路网/POI 风格，直接使用矢量绿地、水系和地形底图，不再叠加低分辨率静态图片。`app.py` 不硬编码价格、开放时间或交通耗时。

---

## 4. 快速启动

### 4.1 环境

- Python 3.10+（本项目语法与 validator 自测在 Python 3.14 上检查）
- 可访问 `https://api.deepseek.com` 的网络

```bash
cd Hamilton
python -m venv .venv

# Windows PowerShell
.\.venv\Scripts\Activate.ps1

# macOS / Linux
# source .venv/bin/activate

python -m pip install -r requirements.txt
```

### 4.2 配置 DeepSeek API Key

三种方式都可以；优先级为：侧边栏临时输入 > Streamlit secrets > 环境变量。

**方式 A：Streamlit secrets（推荐）**

```bash
copy .streamlit\secrets.toml.example .streamlit\secrets.toml
```

编辑 `.streamlit/secrets.toml`：

```toml
DEEPSEEK_API_KEY = "sk-你的真实key"
DEEPSEEK_BASE_URL = "https://api.deepseek.com"
DEEPSEEK_MODEL = "deepseek-chat"
```

**方式 B：环境变量**

PowerShell：

```powershell
$env:DEEPSEEK_API_KEY = "sk-你的真实key"
```

macOS / Linux：

```bash
export DEEPSEEK_API_KEY="sk-你的真实key"
```

**方式 C：页面侧边栏临时输入**

应用侧边栏可以输入 Key，仅保存在当前 Streamlit 会话，不写入文件。  
侧边栏还提供“测试连接”和模型 / Base URL 设置。

> 不要把真实 Key 写进 `app.py`、`readme.md`、截图或提交包。`.gitignore` 已忽略 `.streamlit/secrets.toml`。

### 4.3 启动

```bash
streamlit run app.py
```

浏览器打开终端提示的地址（通常为 `http://localhost:8501`）。

未配置 Key 时：

- 页面会明确显示“本地示例规划（未调用 AI）”；
- 仍可走通填写、生成、费用校验、调整、保存、恢复的完整流程；
- 不会把本地结果冒充成 AI 结果。

---

## 5. 演示脚本（建议 3–5 分钟）

### 场景 1：正常两日

1. 点击“周末两日 · 正常样例”；
2. 核对预算口径：全团 ¥4,200，包含门票/住宿/餐饮/市内交通/城际交通；
3. 点击“生成行程并复核约束”；
4. 在“每日行程”看：
   - 第一天到达接驳、星海广场、自然博物馆；
   - 第二天老虎滩、俄罗斯风情街、返程车站；
   - 每段交通耗时与费用；
5. 在“费用明细”逐项复算：
   - 老虎滩 2 人 × ¥220 = ¥440；
   - 舒适酒店 1 间 × 1 晚；
   - 餐饮按 2 人 × 午/晚餐；
   - 城际交通 2 人 × ¥980；
6. 在“约束检查”看预算、时间、开放、交通、必去、数据时效。

### 场景 2：预算冲突

1. 点击“预算冲突 · 不可行样例”；
2. 生成；
3. 页面说明：必去老虎滩最低门票 ¥440，已超过总预算 ¥300；
4. 点击“把全团预算提高到 ¥440”，观察重排与复查；
5. 说明为什么不能悄悄忽略必去条件。

### 场景 3：晚出发调整

1. 正常样例生成后，进入“调整与确认”；
2. 点击示例“第二天 10:30 再出发”；
3. 解析后查看“原值 → 新值”；
4. 应用并重排；
5. 在“调整前后”看第二天首项时间后移、预算变化、新增/移除景点与全量校验结果。

### 场景 4：闭馆调整

1. 输入“老虎滩闭馆，换一个”；
2. 应用后，老虎滩从必去与行程中移除；
3. 重新选点，复查所有约束；
4. 说明这是“硬性条件发生变化”，不是 AI 随意改行程。

### 场景 5：失败与恢复

1. 在侧边栏填入错误 Key（或断开网络）；
2. 生成，观察错误原因；
3. 原有输入/方案没有被覆盖；
4. 点击“重试上一次调用”，或“改用本地示例规划”；
5. 保存方案，切换到“已保存方案”，载入恢复；
6. 查看 JSON 文件确认已落盘。

---

## 6. 费用与校验规则

### 6.1 计价单位

| 费用类别 | 数据单位 | Python 换算 |
|---|---|---|
| 景点门票 | `per_person` / `per_group`，`per_visit` | 单价 × 人数 或 单价 × 1 |
| 住宿 | `per_room_per_night` | 单价 × 房间数 × 晚数 |
| 餐饮 | `per_person_per_meal` | 单价 × 人数 × 餐次 |
| 市内交通 | `per_person` / `per_group`，`per_ride` | 逐段累计；打车按车次 |
| 城际交通 | `per_person`，`round_trip` | 单价 × 人数 |

预算口径：

```text
全团预算：上限 = 输入的预算金额
人均预算：上限 = 人均预算 × 人数
纳入预算合计 = Σ(勾选类别的费用行)
预算余量 = 上限 - 纳入预算合计
```

未勾选的类别不进入预算合计，但仍展示，避免“没算城际交通却以为总价够”。

### 6.2 阻断项

- 日期缺失/不连续/超过 7 天；
- 关键字段缺失；
- 必去景点闭馆或不在数据中；
- 景点早于开放、超过闭馆或最后入场；
- 时间重叠、交通时间不足；
- 第一天到达前开始行程、最后一天无法预留返程缓冲；
- 纳入预算费用超预算；
- 安排了避开/闭馆景点；
- 必去景点未安排；
- 行程日期与请求不一致。

### 6.3 提醒项

- 单日景点数超过节奏上限；
- 等待开门时间较长；
- 某项游览时长低于/高于建议范围；
- 数据为估算或待确认；
- 交通金额与复算金额有差异；
- 当日结束晚于节奏建议时间。

---

## 7. 实时酒店（可选）

154 家教学住宿的名称、价格和图片是**虚构样例**，不能把它们标成真实酒店。应用另设“实时酒店（Google Hotels）”页面：

1. 在 [SerpApi](https://serpapi.com/users/sign_up) 注册并取得 API Key；
2. 在 `.streamlit/secrets.toml` 中添加：

```toml
SERPAPI_KEY = "你的 SerpApi Key"
```

也可以在实时酒店页面临时输入 Key，只保存在当前 Streamlit 会话。

实时页会按行政区、入住日期、退房日期和成人数查询 Google Hotels，返回：

- 真实酒店名称、地址、星级
- 查询日期对应的房价（可能为税前价）
- Google 评分与评论数
- 酒店图片 URL（版权归原酒店/图片提供方，页面保留来源链接）

选择实时酒店后，会把该酒店的价格和坐标交给 Python 费用/约束校验。实时价格、房态、税费和取消政策以 Google Hotels 指向的预订页为准；本应用不代订。SerpApi 查询会消耗账户额度。

## 8. 数据与来源

`data/sources.json` 记录了每个景点/交通/住宿/餐饮的来源、整理日期、适用期和状态。

状态含义：

| 状态 | 含义 |
|---|---|
| `verified` | 在所选教学样例内部一致，**不代表实时** |
| `estimated` | 按教学样例或参数推算，需要出行前复核 |
| `pending` | 房态、预约、喷泉时段、临时闭馆等需要确认 |
| `live` | 实时 API 返回，查询时间和价格口径随记录保存；仍不代表可预订 |

每个景点还有 `pending` 数组，会进入方案页“待确认”标签页。

交通耗时由节点坐标、绕行系数、平均速度与简化票价参数计算；不是实时导航，也不是实时票价。

---

## 9. 独立运行校验器

`validator.py` 不依赖 Streamlit，也不访问网络，可单独测试：

```bash
python validator.py
```

自测会：

1. 构造一个可人工复算的两日方案；
2. 检查正常方案通过；
3. 检查费用换算与预算口径；
4. 把预算改到 300 元，确认超预算被拦截；
5. 检查人均预算 × 人数；
6. 检查必去缺失、避开景点；
7. 检查时间重叠、交通不足；
8. 检查周一闭馆；
9. 检查必去门票下界为 ¥440；
10. 检查未勾选费用不计入预算合计。

预期输出 13/13 通过。

也可以在自己的 Python 中调用：

```python
from validator import TravelData, validate_request, prepare_request, evaluate_plan
from validator import calculate_costs, estimate_minimum_budget, find_unmet_conditions

data = TravelData.from_dir("data")
report = validate_request(request, data)
ctx = prepare_request(request, data)
result = evaluate_plan(plan, data)
print(result["report"]["ok"], result["costs"]["included_total"])
```

---

## 10. 关键实现说明

### 9.1 AI 输出契约

AI 返回严格 JSON：

```json
{
  "feasible": true,
  "title": "大连两日 · 看海与城市漫步",
  "summary": "……",
  "days": [
    {
      "date": "2026-11-07",
      "theme": "抵达与星海",
      "reason": "……",
      "stops": [
        {"poi_id": "xinghai_square", "duration_min": 75}
      ]
    }
  ],
  "assumptions": ["……"],
  "pending": ["……"]
}
```

AI **不输出**金额、精确交通耗时或最终预算结论。  
如果 AI 判断无法满足，返回 `feasible: false` 与 `unmet/suggestions`。

### 9.2 两层校验

1. **生成前**：请求校验 + 最低费用下界，尽早发现“必去门票已经超预算”。
2. **生成后**：编译器产生具体时刻，`validator.py` 再独立复算费用、检查全部约束。
3. **调整后**：合并请求 → 重新选点 → 重新编译 → 全量复查 → 展示差异。

### 9.3 失败处理

- 超时、网络错误、401/403、429、5xx、空响应、非 JSON、字段不合法分别映射为可读错误；
- 失败不覆盖 `st.session_state` 中已有的请求与方案；
- 保留 `last_ai_action`，提供“重试上一次调用”；
- 提供“改用本地示例规划”，并明确标注未调用 AI；
- 调整解析失败时提供“重试 AI 解析”和“用本地规则解析”。

---

## 11. 已知限制

- 只支持大连、1–7 天、1–8 人；
- 不支持多城市联程、国际旅行；
- 不接实时航班/车次/房态/票价/路况；
- 不处理儿童票、学生票、节假日浮动、临时闭园；
- 餐饮按餐次估算，不锁定餐厅；
- 交通按参数估算，不是地图导航；
- AI 输出必须经过 Python 编译与校验；AI 不能直接写预算结论；
- 不提供支付、订票、订房；
- 保存文件为本地 JSON，单机使用；未实现多用户隔离。

---

## 12. 常见问题

**Q：页面提示“尚未配置 DeepSeek API Key”？**  
检查 `.streamlit/secrets.toml` 是否存在且键名为 `DEEPSEEK_API_KEY`，或在侧边栏临时输入，或设置环境变量后重启 Streamlit。

**Q：调用超时/连接失败？**  
检查网络、代理和 Base URL；错误提示会保留输入。可以点“重试上一次调用”，或先用本地示例模式完成演示。

**Q：为什么预算够，方案还是显示未通过？**  
可能选择了“包含城际交通”但预算没算往返，或必去景点门票 × 人数后超预算。看“费用明细”的计价公式和“约束检查”的具体错误。

**Q：为什么调整后有些景点被移除了？**  
Python 为保证时间、开放和返程可行，会优先移除可选景点；页面“Python 为保证时间可行所做的调整”会列出原因。必去景点不会被静默删除。

**Q：保存文件损坏怎么办？**  
应用会提示读取失败且不会覆盖损坏文件。检查 `data/saved_plans.json` 是否为合法 JSON，修复后再使用；也可以从单个方案下载的 JSON 恢复内容。

**Q：教学样例能直接拿去旅行吗？**  
不能。所有价格、开放时间、交通与房态都是教学样例，不是实时数据，必须出行前向官方确认。

---

## 13. 交付自查

- [x] `app.py`、`AI.py`、`validator.py`
- [x] `data/` 全部 JSON 数据与来源
- [x] `requirements.txt`
- [x] `readme.md`
- [x] `PROJECT_PLAN.md`
- [x] Streamlit 四步界面：填写 → 方案 → 调整 → 已保存
- [x] DeepSeek 实际调用路径与失败重试
- [x] 自然语言调整与全量复查
- [x] 预算/时间/开放/交通/必去校验
- [x] 不可行条件与取舍说明
- [x] 保存、恢复、确认
- [x] 无 Key 时明确本地示例模式，不冒充 AI
- [x] `python validator.py` 自测
- [x] 真实 Key、个人敏感信息未写入源码与数据

---

## 14. 许可与课程说明

本项目为课程项目实践作品，教学样例数据仅用于学习与演示。  
DeepSeek 是其权利人的商标/服务；使用 API 时请遵守其服务条款与计费规则。

## 15. 公网部署（GitHub + Streamlit Community Cloud）

1. 在 GitHub 创建公开仓库 `Hamilton`，不要初始化 README、.gitignore 或 License。
2. 上传项目文件，但**不要上传**：
   - `.streamlit/secrets.toml`
   - `data/saved_plans.json`（包含用户保存的方案）
3. 打开 [Streamlit Community Cloud](https://share.streamlit.io/)，选择该仓库：
   - Main file path：`app.py`
   - Python 版本：3.10 以上
4. 在 Streamlit Cloud 的 Secrets 中配置：

```toml
DEEPSEEK_API_KEY = "你的 DeepSeek Key"
DEEPSEEK_BASE_URL = "https://api.deepseek.com"
DEEPSEEK_MODEL = "deepseek-chat"
APP_ACCESS_CODE = "你的访问口令"
# 可选
SERPAPI_KEY = "你的 SerpApi Key"
```

5. 部署后先用访问口令登录，再测试生成、地图和保存方案。

如果使用命令行上传：

```bash
cd C:\Users\13308\Desktop\Hamilton
git init
git add .
git commit -m "feat: Hamilton AI travel planner"
git branch -M main
git remote add origin https://github.com/<你的用户名>/Hamilton.git
git push -u origin main
```

`.gitignore` 已排除真实密钥和本地保存方案，但仍建议提交前运行 `git status` 检查。


## 测试

```bash
python validator.py
python -m unittest discover -s tests -v
```
