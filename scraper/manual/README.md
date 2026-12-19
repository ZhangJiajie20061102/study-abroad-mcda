# 人工核实填写说明

`overrides.csv` 是人工核实表。字段全部留空，需你根据官方页面填入真实值。

## 填写规则

| 字段 | 怎么填 | 依据写在哪 |
|---|---|---|
| qs_rank | 从 QS 官网排名页抄录，注明年份 | source_urls 填 QS 页面 URL，evidence_note 写"QS 2026 排名" |
| tuition | 填数字，不带单位 | source_urls 填学校 Fees 页 URL |
| tuition_basis | `per_year` 或 `total` | evidence_note 写"官网写明按学年/全程" |
| duration | 学制年数 | source_urls 填项目页 |
| ielts | 语言门槛分数 | source_urls 填入学要求页 |
| gpa | 均分要求 | evidence_note 写清口径（百分制/双非985分档） |
| admit_prob | 0–1 的估计值 | **必须**写明依据，如"近3年报录比约 1:3 → 0.33" |
| living_cost | 年生活费估算 | evidence_note 写依据（城市/官方预算页） |
| source_urls | 该行主要来源链接，多个用 `;` 分隔 | — |
| evidence_note | 口径、年份、假设说明 | — |
| verified_at | 核实日期 YYYY-MM-DD | — |

## 为什么大部分字段要人工

- QS 官网对脚本 403 反爬，排名为 JS 渲染，脚本无法可靠抓取 → 人工抄录并注明年份。
- 学费藏在 Fees 子页或项目详情页，且"按学年 / 按全程"口径需人判断 → 人工填 `tuition` 与 `tuition_basis`。
- **录取率 `admit_prob` 无任何公开权威来源**，本质是估计值 → 必须人工填并写依据，禁止编造。
- 生活费是估算口径 → 人工按城市填写。

## 完成后

```bash
python scraper/build.py
```

脚本会合并 auto 抽取结果与你的核实值，做学费口径折算与校验，生成带溯源的最终 CSV。
