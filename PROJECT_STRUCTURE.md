# 行迹 · 项目文件夹结构

```text
Hamilton/
├── app.py                         Streamlit 主入口：页面、导航、地图与状态管理
├── planner_core.py                行程选点、编译、修复与生成（无 Streamlit 依赖）
├── calendar_export.py             ICS 导出：景点 + 到达/返程 + 住宿，稳定 UID / 折行
├── plan_store.py                  已保存方案的原子 JSON 读写
├── ui_theme.py                    全局主题 CSS
├── ui_components.py               Hero、通用 HTML 渲染与格式化
├── AI.py                          DeepSeek 客户端、行程提议 Prompt、自然语言调整解析
├── validator.py                   费用换算、时间/开放/交通/预算/必去校验与自测
├── hotel_live.py                  SerpApi · Google Hotels 实时酒店适配器
├── components/
│   └── attraction_picker/
│       └── index.html             自定义景点多选组件（每个选项带查看详情）
├── weather.py                     Open-Meteo 天气适配器
├── requirements.txt               Python 依赖：streamlit、requests、pydeck
├── tests/
│   └── test_calendar_export.py     .ics 导出的单元测试
├── readme.md                      安装、配置、运行、演示与限制说明
├── PROJECT_PLAN.md                项目计划与验收标准
├── PROJECT_STRUCTURE.md           本文件：项目文件夹结构说明
├── .gitignore                     Git 忽略规则
├── .streamlit/
│   ├── config.toml                Streamlit 主题与服务器配置
│   ├── secrets.toml               本地密钥配置（含真实 Key，禁止提交）
│   └── secrets.toml.example       密钥配置示例，不含真实 Key
├── assets/
│   ├── hotels/
│   │   ├── room.png               客房示意图
│   │   ├── lobby.png              大堂示意图
│   │   ├── seaview.png            海景房示意图
│   │   ├── family.png             亲子房示意图
│   │   ├── gym.png                健身房示意图
│   │   ├── pool.png               泳池示意图
│   │   ├── restaurant.png         餐厅示意图
│   │   └── meeting.png            会议室示意图
│   ├── attractions/               景点实景图（每个景点 2–3 张，Wikimedia Commons）
│   └── hero/                      首页主题图（星海广场夜景 / 星海湾大桥 / 东港水城 / 滨海路）
├── data/
│   ├── catalog.json               目的地、偏好标签、节奏、预算类别与数据政策
│   ├── attractions.json           13 个候选景点：坐标、开放时间、门票、时长、来源
│   ├── attraction_media.json      景点实景图片列表、原图页与来源说明
│   ├── transport.json             交通节点、公共交通/打车参数、接驳缓冲
│   ├── origins.json               32 个出发地的城际往返费用与耗时
│   ├── lodging.json               154 个住宿样例，覆盖大连 10 个行政区
│   ├── dining.json                3 个餐饮档位与单价
│   ├── sources.json               来源清单、整理日期、适用期与核验状态
│   ├── sample_requests.json       正常、预算冲突、晚出发等演示样例
│   └── saved_plans.json           用户在应用中保存的方案
├── 行迹_AI出行规划_开题汇报.pptx    开题汇报演示文稿
├── 行迹_AI出行规划_课题报告.docx    课题报告 Word 源文件
└── 行迹_AI出行规划_课题报告.pdf     课题报告最终 PDF
```

## 目录说明

| 目录 / 文件 | 用途 |
|---|---|
| `app.py` | Streamlit 入口与页面流程；只保留页面、状态和交互 |
| `planner_core.py` | 选点、行程编译、修复、生成；可脱离 Streamlit 调用 |
| `calendar_export.py` | `.ics` 导出：景点、到达/返程、住宿；稳定 UID、UTC、折行 |
| `plan_store.py` | 已保存方案的读取、原子写入、更新与删除 |
| `ui_theme.py` | 全站主题 CSS |
| `ui_components.py` | Hero、格式化、通用 UI 片段 |
| `AI.py` | 只负责与 DeepSeek 通信和解析模型输出，不决定价格与具体时刻 |
| `validator.py` | 独立于 Streamlit 的费用与约束校验器，可运行 `python validator.py` 自测 |
| `hotel_live.py` | 可选实时酒店适配器；配置 `SERPAPI_KEY` 后查询 Google Hotels |
| `weather.py` | Open-Meteo 天气与雨天备选提示 |
| `data/` | 全部 JSON 教学数据、来源、样例请求和已保存方案 |
| `assets/hotels/` | 酒店设施教学示意图，不是真实酒店照片 |
| `assets/attractions/` | 景点实景图，每个景点 2–3 张，图片来源 Wikimedia Commons |
| `.streamlit/` | 主题配置和本地密钥配置 |
| `行迹_AI出行规划_课题报告.*` | 课题报告 PDF 与可编辑 DOCX |
| `行迹_AI出行规划_开题汇报.pptx` | 开题汇报 PPT |

## 关键数据规模

- 住宿：154 个教学样例，覆盖 10 个行政区（每区至少 12 家，每个景点周边 5 家）
- 景点：13 个候选景点
- 出发地：32 个
- 餐饮：3 个档位
- 校验器自测：13 项
- 地图设施示意图：8 张
