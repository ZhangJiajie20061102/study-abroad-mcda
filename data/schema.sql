-- 建表脚本：字段与 data/projects.csv 一一对应
-- 用 sqlite3 即可本地建库验证：sqlite3 data/select.db < data/schema.sql
CREATE TABLE IF NOT EXISTS projects (
    id            TEXT PRIMARY KEY,
    name          TEXT NOT NULL,
    school        TEXT NOT NULL,
    region        TEXT NOT NULL CHECK(region IN ('长三角', '大湾区')),
    qs_rank       INTEGER NOT NULL,
    tuition       INTEGER NOT NULL,
    tuition_basis TEXT NOT NULL CHECK(tuition_basis IN ('per_year', 'total')),
    duration      INTEGER NOT NULL,
    ielts         REAL NOT NULL,
    gpa           REAL NOT NULL,
    admit_prob    REAL NOT NULL,
    living_cost   INTEGER NOT NULL
);

-- 口径不一致示例：同一项目按学年 vs 按全程统计的学费折算
-- 折算后全程总成本 = tuition * (duration if per_year else 1) + living_cost * duration
