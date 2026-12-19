-- 数据仓库分层（SQLite）：raw 原始层 → projects 清洗层 → 汇总视图
--   projects_raw      原始落地：CSV 原样入表（全 TEXT、可空），保留脏值与缺失供审计
--   projects          清洗层：通过校验的记录 + 派生列（口径折算 / 总成本 / 预算判定）+ 质量标记
--   projects_rejected 拒收审计：未通过校验的记录及原因（不参与评分）
--   v_region_stats / v_basis_mix  汇总视图：按地缘 / 学费口径聚合
--
-- 运行：python src/pipeline.py （或由 src/model.py 的 load_clean() 自动触发，生成 data/select.db 与 data/cleaning_report.md）
-- 手工建库：sqlite3 data/select.db < data/schema.sql

CREATE TABLE IF NOT EXISTS projects_raw (
    id            TEXT,
    name          TEXT,
    school        TEXT,
    region        TEXT,
    qs_rank       TEXT,
    tuition       TEXT,
    tuition_basis TEXT,
    duration      TEXT,
    ielts         TEXT,
    gpa           TEXT,
    admit_prob    TEXT,
    living_cost   TEXT
);

CREATE TABLE IF NOT EXISTS projects (
    id            TEXT PRIMARY KEY,
    name          TEXT NOT NULL,
    school        TEXT NOT NULL,
    region        TEXT NOT NULL CHECK (region IN ('长三角', '大湾区')),
    qs_rank       INTEGER NOT NULL CHECK (qs_rank > 0),
    tuition       INTEGER NOT NULL CHECK (tuition >= 0),
    tuition_basis TEXT NOT NULL CHECK (tuition_basis IN ('per_year', 'total')),
    duration      REAL NOT NULL CHECK (duration > 0),
    ielts         REAL NOT NULL CHECK (ielts BETWEEN 0 AND 9),
    gpa           REAL NOT NULL CHECK (gpa BETWEEN 0 AND 100),
    -- admit_prob 允许 NULL：未知不插补，保留空值并写入 quality_flags
    admit_prob    REAL CHECK (admit_prob IS NULL OR admit_prob BETWEEN 0 AND 1),
    living_cost   INTEGER NOT NULL CHECK (living_cost >= 0),
    -- 派生列（口径折算与预算判定，写入前由 pipeline 计算，再由 CHECK 兜底）
    tuition_total INTEGER NOT NULL CHECK (tuition_total >= 0),    -- 全程学费（折算后）
    total_cost    INTEGER NOT NULL CHECK (total_cost >= 0),       -- 全程总成本
    over_budget   INTEGER NOT NULL CHECK (over_budget IN (0, 1)), -- 是否超过 40 万预算
    quality_flags TEXT NOT NULL DEFAULT ''                        -- 数据质量标记，逗号分隔
);

CREATE TABLE IF NOT EXISTS projects_rejected (
    id      TEXT,
    school  TEXT,
    reasons TEXT NOT NULL
);

-- 按地缘聚合：项目数、预算内数、总成本统计
CREATE VIEW IF NOT EXISTS v_region_stats AS
SELECT region,
       COUNT(*)                                         AS n_projects,
       SUM(CASE WHEN over_budget = 0 THEN 1 ELSE 0 END) AS n_in_budget,
       SUM(CASE WHEN over_budget = 1 THEN 1 ELSE 0 END) AS n_over_budget,
       CAST(ROUND(AVG(total_cost)) AS INTEGER)          AS avg_total_cost,
       MIN(total_cost)                                  AS min_total_cost,
       MAX(total_cost)                                  AS max_total_cost
FROM projects
GROUP BY region;

-- 按学费口径聚合：验证"per_year / total"两种口径都真实存在
CREATE VIEW IF NOT EXISTS v_basis_mix AS
SELECT tuition_basis,
       COUNT(*)           AS n_projects,
       MIN(duration)      AS min_duration,
       MAX(duration)      AS max_duration,
       SUM(CASE WHEN tuition_basis = 'per_year' AND duration > 1 THEN 1 ELSE 0 END) AS n_multi_year_per_year
FROM projects
GROUP BY tuition_basis;
