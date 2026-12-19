# 硕士选校多准则决策分析

> 采集 13 个硕士项目的公开数据，建立加权评分模型与敏感性分析，在 40 万预算约束下输出最优申请组合。

**技术栈**：Python · SQL · Streamlit · Plotly
**关键词**：多准则决策分析（MCDA） · 加权评分 · 敏感性分析

## 1. 背景与目标

- 场景：2029 年入学，总预算 40 万，在信息散、口径乱的项目中做出可复算的选择。
- 目标：把"靠感觉选校"转成一个**可复算、可改假设、可解释**的排序模型。
- 边界：不做"AI 推荐"，只做决策框架。

## 2. 数据来源与字段说明

- 数据规模：13 个项目 × 12 个字段（`data/projects.csv`）。
- 数据来源：QS 官网、各校官网 tuition / admission page（示例数据为占位值，见 `data/README.md`）。
- 字段字典：

| 字段 | 含义 | 口径/备注 |
|---|---|---|
| id | 项目唯一键 | |
| name | 项目名称 | |
| school | 院校 | |
| region | 地缘标签 | 长三角 / 大湾区，可切换 |
| qs_rank | QS 排名 | 数值越小越好 |
| tuition | 学费 | 按学年或按全程 |
| tuition_basis | 学费口径 | per_year / total |
| duration | 学制（年） | 用于学费、生活费折算 |
| ielts | 语言门槛 | 达标线 |
| gpa | 均分要求 | 过线能力输入 |
| admit_prob | 申请概率 | 0–1，需数据或假设支撑 |
| living_cost | 年生活费 | ×学制得总生活费 |

- **数据处理管线**（`src/pipeline.py`，SQLite 分层）：`data/projects.csv` → `projects_raw`（原样入表，可审计）→ 校验清洗（id 唯一、必填非空、数值范围、枚举合法，不通过进 `projects_rejected` 并记原因）→ `projects`（派生列：全程学费 `tuition_total`、全程总成本 `total_cost`、`over_budget`、`quality_flags`）→ 视图 `v_region_stats` / `v_basis_mix`；每次运行重算 `data/cleaning_report.md`。
- **清洗口径**：`per_year` → 全程学费 = `tuition × duration`；`total` → 直接取 `tuition`；全程总成本 = 全程学费 + `living_cost × duration`；> 40 万记 `over_budget=1`（硬约束，列入"预算外"）。`admit_prob` 缺失**不插补**，保留 NULL 并标记 `admit_prob_missing`，评分按"未知不给分"处理。
- **示例数据刻意含脏样本**：2 个 `total` 口径（P09/P12）、2 个 `per_year` 且学制 2 年（P04/P13）、1 个超预算（P04 = 42 万）、1 个 `admit_prob` 缺失（P08）——保证口径折算、预算硬约束与缺失标记在演示中真实触发，不是空转。规则测试见 `tests/test_pipeline.py`（13 项）。
- **数据采集流程见 `scraper/`**：半自动抓取 + 全程溯源。QS 反爬、学费口径、录取率无公开来源等约束下，脚本能抓的真抓、抓不到的生成带权威链接的待核实清单，绝不填假值；人工核实后由 `build.py` 折算校验并生成带 `provenance.md` 的 `projects_verified.csv`。当前 `data/projects.csv` 为示例数据，替换流程见 `scraper/README.md`。

## 3. 方法（权重的定义与理由）

综合分 `score = Σ wᵢ · sᵢ`，各维度先做 min-max 归一化到 0–100。

| 维度 | 默认权重 | 为什么这么设 |
|---|---|---|
| 可达性 | 30% | QS 排名与专业价值是核心收益，权重最高 |
| 过线能力 | 20% | 语言/GPA 是硬门槛，不达标则其他无意义 |
| 成本 | 25% | 40 万是硬约束，直接决定能否成行 |
| 地缘 | 15% | 影响实习与就业，但主观性强，刻意压低 |
| 申请概率 | 10% | 用于梯队分层，不作为主排序依据 |

权重可在看板侧边栏实时调整，后台自动归一化，合计恒为 100%。

## 4. 结果与敏感性分析

- 基线（长三角口径）：**宁波诺丁汉大学得分最高**；Top3 依次为宁波诺丁汉、温州肯恩、香港城市大学（东莞）。
- 敏感性分析：把地缘口径切到"大湾区"，**榜首变为香港城市大学（东莞）**，宁诺跌至第 6——地缘假设一变，排序就翻转。
- 硬约束生效：香港中文大学（深圳）全程总成本 42 万 > 40 万，被标 `over_budget` 列入"预算外"，不占主申/备选/保底名额；实际梯队从 12 个预算内项目中产生。
- 权重扰动：对单一维度 +10% 权重后观察最大得分变化，识别对结论最敏感的维度。
- 结论：排序对地缘假设敏感，因此最终采用组合策略而非单一押注。

## 5. 局限

- 样本量小（13 个项目），结论是决策框架而非普适排名；
- 权重含主观判断，换一组权重排序会变；
- 学费每年上涨，数据需按年复核；
- 无法覆盖个人偏好变化（如临时改变目标城市）。
- 当前 `data/projects.csv` 为结构示例数据，数值为占位，投递前须替换为真实采集值。

## 目录结构

```
mcda-select/
├── app.py                  # Streamlit 4 页看板入口
├── src/
│   ├── pipeline.py         # 数据管线：CSV → SQLite（raw → 校验 → 派生列 → 视图）+ 清洗报告
│   └── model.py            # 5 维加权评分 + 预算硬约束 + 过线门槛 + 敏感性分析
├── data/
│   ├── projects.csv        # 13×12 数据（示例，含刻意设计的脏样本）
│   ├── schema.sql          # SQLite 分层建表与视图
│   ├── cleaning_report.md  # 清洗报告（管线生成）
│   └── README.md           # 数据口径与清洗规则说明
├── tests/
│   └── test_pipeline.py    # 数据处理与评分约束单元测试（unittest）
├── scraper/                # 数据采集（半自动 + 全程溯源）
│   ├── sources.json        # 来源 URL + 字段抽取策略
│   ├── fetch.py            # 下载原始 HTML
│   ├── extract.py          # 正则抽取候选值
│   ├── build.py            # 合并 + 折算 + 校验
│   ├── SOURCES.md          # 13 个项目采集清单
│   └── manual/overrides.csv # 人工核实表
├── requirements.txt
└── .vscode/                # 一键启动配置
```

## 运行方式

```bash
pip install -r requirements.txt
streamlit run app.py                                   # 看板（首次调用自动跑清洗管线，生成 data/select.db）
python src/pipeline.py                                 # 单独跑数据管线、生成 data/cleaning_report.md
python -m unittest discover -s tests -v                # 数据处理与评分约束测试
```

浏览器打开 `http://localhost:8501`。4 个页面：总览排名 / 数据明细 / 权重实验室 / 敏感性分析。

数据采集流程见 `scraper/README.md`（`fetch.py` → `extract.py` → 填 `manual/overrides.csv` → `build.py`）。
