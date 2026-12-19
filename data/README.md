# 数据说明（重要）

`projects.csv` 是**结构示例数据（占位）**，用于跑通"采集 → 清洗 → 评分"全流程。字段结构、口径定义是真实的，
但具体数值为演示值——**投递作品集前必须替换为你实际采集的公开数据**。

## 示例数据里刻意保留的"脏样本"

为了让清洗规则与硬约束在演示中真实生效（而不是空转），13 行示例数据包含：

| 样本 | 项目 | 说明 |
|---|---|---|
| `total` 口径（全程学费） | P09 深圳大学（2 年）、P12 华东师范大学（2 年） | 直接取 `tuition`，不乘学制 |
| `per_year` 且学制 2 年 | P04 港中深、P13 华南理工 | 全程学费 = `tuition × 2`，折算真实发生 |
| 超预算 | P04 港中深（全程 42 万） | 标记 `over_budget=1`，列入"预算外"，不占梯队名额 |
| `admit_prob` 缺失 | P08 广东以色列理工 | **不插补**，保留 NULL + `quality_flags=admit_prob_missing`，评分按未知 0 分 |

## 清洗规则（`src/pipeline.py`）

1. **原始层** `projects_raw`（SQLite）：CSV 原样入表（全 TEXT、可空），脏值与缺失留档可审计；
2. **校验**：id 非空且唯一；必填字段（name/school/region/qs_rank/tuition/tuition_basis/duration/ielts/gpa/living_cost）非空；数值可解析且在范围内（ielts 0–9、gpa 0–100、admit_prob 0–1、qs_rank>0、成本类 ≥0）；`region ∈ {长三角, 大湾区}`、`tuition_basis ∈ {per_year, total}`。不通过的记录进 `projects_rejected` 并写原因，不参与评分；
3. **口径统一**：
   - `tuition_basis = per_year` → 全程学费 `tuition_total = tuition × duration`；
   - `tuition_basis = total` → `tuition_total = tuition`；
   - 全程总成本 `total_cost = tuition_total + living_cost × duration`；
4. **预算硬约束**：`total_cost > 400000` → `over_budget = 1`；评分时预算内项目排前、预算外排后且不占主申/备选/保底名额；
5. **缺失值**：`admit_prob` 缺失不做中位数/均值插补（插补会静默改变排名），保留 NULL、打标 `admit_prob_missing`，评分时该维度按 0 分（"未知不给分"）。

## 数据来源应怎么写

- 数据来源写：QS 官网、各校官网 tuition / admission page，并标注抓取日期；
- 学费口径需逐项目确认（按学年 / 按全程），不能混用；
- `admit_prob` 是估计值，必须用往年录取数据或明确的假设支撑，并在 README 说明来源。

## 运行与查看

```bash
python src/pipeline.py          # 生成 data/select.db 与 data/cleaning_report.md
python -m unittest discover -s tests -v
```

`cleaning_report.md` 会列出：拒收记录、缺失标记、口径折算逐条明细、超预算记录、SQL 视图汇总。
替换数据后，重新运行看板即可。地缘口径切换（长三角 / 大湾区）的排名反转效果依赖真实数据，
若反转不明显属正常现象，据实写结论即可，不要为凑结论改数据。
