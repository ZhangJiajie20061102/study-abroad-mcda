# 数据处理报告

> 由 `src/pipeline.py` 自动生成，每次运行管线会重算，勿手改。

管线：`data/projects.csv` → SQLite `projects_raw`（原样入表）→ 校验清洗 → `projects`（派生列）→ 视图 `v_region_stats` / `v_basis_mix`。

- 原始记录：13 行 × 12 字段
- 通过校验：13 行；拒收：0 行

## 1. 缺失值处理（不插补）

- `admit_prob` 缺失 1 条：保留 NULL 并标记 `admit_prob_missing`；不做中位数/均值插补，评分时按“未知不给分”（0 分）处理，明细页可见标记。

| id | school | quality_flags | admit_prob |
|---|---|---|---|
| P08 | 广东以色列理工学院 | admit_prob_missing | （空） |

## 2. 学费口径折算

- `per_year`：全程学费 = tuition × duration；`total`：全程学费 = tuition。
- 全程总成本 = 全程学费 + living_cost × duration；预算判定：总成本 > 400000 记 `over_budget=1`。

| tuition_basis | n_projects | min_duration | max_duration | n_multi_year_per_year |
|---|---|---|---|---|
| per_year | 11 | 1 | 2 | 2 |
| total | 2 | 2 | 2 | 0 |

折算被实际触发的记录（`per_year` 且学制 > 1，或 `total`）：

| id | school | tuition | tuition_basis | duration | tuition_total | total_cost | over_budget |
|---|---|---|---|---|---|---|---|
| P04 | 香港中文大学(深圳) | 150000 | per_year | 2 | 300000 | 420000 | 1 |
| P09 | 深圳大学 | 120000 | total | 2 | 120000 | 200000 | 0 |
| P12 | 华东师范大学 | 170000 | total | 2 | 170000 | 310000 | 0 |
| P13 | 华南理工大学 | 35000 | per_year | 2 | 70000 | 160000 | 0 |

## 3. 预算硬约束（40 万）

- 预算内 12 条，超预算 1 条（`over_budget=1`，评分时列入“预算外”，不占主申/备选/保底名额）。

| id | school | tuition_total | total_cost |
|---|---|---|---|
| P04 | 香港中文大学(深圳) | 300000 | 420000 |

## 4. SQL 汇总视图

`v_region_stats`：

| region | n_projects | n_in_budget | n_over_budget | avg_total_cost | min_total_cost | max_total_cost |
|---|---|---|---|---|---|---|
| 大湾区 | 7 | 6 | 1 | 214286 | 140000 | 420000 |
| 长三角 | 6 | 6 | 0 | 204167 | 110000 | 310000 |

`v_basis_mix`：

| tuition_basis | n_projects | min_duration | max_duration | n_multi_year_per_year |
|---|---|---|---|---|
| per_year | 11 | 1 | 2 | 2 |
| total | 2 | 2 | 2 | 0 |
