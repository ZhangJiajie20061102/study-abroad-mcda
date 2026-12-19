"""
数据处理管线：CSV → SQLite 分层（raw → 校验清洗 → 派生列 → 汇总视图）→ 清洗报告。

规则（与 README 第 2 节一致）：
  1. 原始层 `projects_raw` 原样入表（全 TEXT、可空）：缺失/脏值留档，可审计，不做任何修补；
  2. 校验：id 非空且唯一；关键字段非空；数值可解析且在合理范围；枚举合法。
     不通过的记录进 `projects_rejected` 并写明原因，不参与评分；
  3. 缺失：`admit_prob` 允许缺失——不插补中位数/均值，保留 NULL 并打标 `admit_prob_missing`，
     评分时按"未知不给分"处理，避免静默插补污染结论；
  4. 学费口径折算：per_year → tuition × duration；total → 直接取；
     全程总成本 = 全程学费 + living_cost × duration；
  5. 预算硬约束：total_cost > 400000 标记 over_budget=1，评分时列入"预算外"（不占梯队名额）。

运行：python src/pipeline.py   （或由 src/model.py 的 load_clean() 自动触发）
输出：data/select.db（gitignore）、data/cleaning_report.md
"""

import sqlite3
from pathlib import Path

import pandas as pd

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
CSV_PATH = ROOT / "data" / "projects.csv"
SCHEMA_PATH = ROOT / "data" / "schema.sql"
DB_PATH = ROOT / "data" / "select.db"
REPORT_PATH = ROOT / "data" / "cleaning_report.md"

BUDGET = 400_000  # 40 万硬约束

RAW_COLS = ["id", "name", "school", "region", "qs_rank", "tuition",
            "tuition_basis", "duration", "ielts", "gpa", "admit_prob", "living_cost"]
PROJECT_COLS = RAW_COLS + ["tuition_total", "total_cost", "over_budget", "quality_flags"]
REQUIRED = ["name", "school", "region", "qs_rank", "tuition",
            "tuition_basis", "duration", "ielts", "gpa", "living_cost"]
REGIONS = ("长三角", "大湾区")
BASES = ("per_year", "total")


def _num(text, kind="float"):
    """把单元格文本解析为数值；空串返回 None；非法抛 ValueError。"""
    if text is None:
        return None
    s = str(text).strip()
    if s == "":
        return None
    try:
        v = float(s)
    except ValueError:
        raise ValueError(f"无法解析为数值: {s!r}")
    if kind == "int":
        if not v.is_integer():
            raise ValueError(f"应为整数: {s!r}")
        return int(v)
    return v


def validate(raw: pd.DataFrame):
    """
    对原始层做校验 + 类型转换 + 口径折算。
    返回 (clean_df, rejected_df)：clean 为通过校验并带派生列的记录，rejected 含拒收原因。
    """
    clean_rows, rejected_rows, seen = [], [], set()

    for row in raw.to_dict("records"):
        pid = str(row.get("id", "")).strip()
        school = str(row.get("school", "")).strip()
        reasons = []

        if pid == "":
            pid, reasons = "(空)", ["id 为空"]
        elif pid in seen:
            reasons.append("id 重复")
        seen.add(pid)

        # 1) 关键字段缺失
        empty_required = [f for f in REQUIRED if str(row.get(f, "")).strip() == ""]
        for f in empty_required:
            reasons.append(f"{f} 缺失")

        # 2) 枚举校验
        region = str(row.get("region", "")).strip()
        if region and region not in REGIONS:
            reasons.append(f"region 非法值 {region!r}")
        basis = str(row.get("tuition_basis", "")).strip()
        if basis and basis not in BASES:
            reasons.append(f"tuition_basis 非法值 {basis!r}")

        # 3) 数值解析 + 范围校验（空值已在上面记录缺失，不再重复报解析错）
        parsed = {}
        rules = {
            "qs_rank": ("int", 1, None),
            "tuition": ("int", 0, None),
            "duration": ("float", 1e-9, None),
            "ielts": ("float", 0, 9),
            "gpa": ("float", 0, 100),
            "living_cost": ("int", 0, None),
        }
        for f, (kind, lo, hi) in rules.items():
            if f in empty_required:
                continue
            try:
                v = _num(row.get(f), kind)
            except ValueError as e:
                reasons.append(f"{f}: {e}")
                continue
            if v < lo or (hi is not None and v > hi):
                rng = f"[{lo}, {hi}]" if hi is not None else f">= {lo}"
                reasons.append(f"{f}={v} 超出范围 {rng}")
                continue
            parsed[f] = v

        admit = None
        try:
            admit = _num(row.get("admit_prob"), "float")
            if admit is not None and not (0 <= admit <= 1):
                reasons.append(f"admit_prob={admit} 超出范围 [0, 1]")
                admit = None
        except ValueError as e:
            reasons.append(f"admit_prob: {e}")

        if reasons:
            rejected_rows.append({"id": pid, "school": school, "reasons": "；".join(reasons)})
            continue

        # 4) 学费口径折算 + 全程总成本 + 预算判定
        duration = float(parsed["duration"])
        tuition = int(parsed["tuition"])
        tuition_total = int(round(tuition * duration)) if basis == "per_year" else tuition
        total_cost = int(round(tuition_total + parsed["living_cost"] * duration))
        over_budget = 1 if total_cost > BUDGET else 0

        # 5) 缺失标记（不插补，保留 NULL）
        flags = []
        if admit is None:
            flags.append("admit_prob_missing")

        clean_rows.append({
            "id": pid,
            "name": str(row.get("name", "")).strip(),
            "school": school,
            "region": region,
            "qs_rank": parsed["qs_rank"],
            "tuition": tuition,
            "tuition_basis": basis,
            "duration": duration,
            "ielts": parsed["ielts"],
            "gpa": parsed["gpa"],
            "admit_prob": admit,
            "living_cost": parsed["living_cost"],
            "tuition_total": tuition_total,
            "total_cost": total_cost,
            "over_budget": over_budget,
            "quality_flags": ",".join(flags),
        })

    clean_cols = PROJECT_COLS
    clean = pd.DataFrame(clean_rows, columns=clean_cols)
    for c in ("qs_rank", "tuition", "living_cost", "tuition_total", "total_cost", "over_budget"):
        clean[c] = clean[c].astype("int64")
    for c in ("duration", "ielts", "gpa", "admit_prob"):
        clean[c] = clean[c].astype("float64")
    rejected = pd.DataFrame(rejected_rows, columns=["id", "school", "reasons"])
    return clean, rejected


def _md_table(df: pd.DataFrame, cols=None) -> str:
    cols = list(cols or df.columns)

    def fmt(v):
        if isinstance(v, float):
            if v != v:  # NaN → 缺失（不插补）
                return "（空）"
            if v.is_integer():
                return str(int(v))
        return str(v)

    lines = ["| " + " | ".join(cols) + " |", "|" + "---|" * len(cols)]
    for _, r in df.iterrows():
        lines.append("| " + " | ".join(fmt(r[c]) for c in cols) + " |")
    return "\n".join(lines)


def _build_report(raw, clean, rejected, region_stats, basis_mix) -> str:
    lines = []
    lines.append("# 数据处理报告")
    lines.append("")
    lines.append("> 由 `src/pipeline.py` 自动生成，每次运行管线会重算，勿手改。")
    lines.append("")
    lines.append("管线：`data/projects.csv` → SQLite `projects_raw`（原样入表）"
                 "→ 校验清洗 → `projects`（派生列）→ 视图 `v_region_stats` / `v_basis_mix`。")
    lines.append("")
    lines.append(f"- 原始记录：{len(raw)} 行 × {len(RAW_COLS)} 字段")
    lines.append(f"- 通过校验：{len(clean)} 行；拒收：{len(rejected)} 行")
    lines.append("")

    # 缺失与质量标记
    flagged = clean[clean["quality_flags"] != ""]
    lines.append("## 1. 缺失值处理（不插补）")
    lines.append("")
    n_missing_admit = int(clean["admit_prob"].isna().sum())
    lines.append(f"- `admit_prob` 缺失 {n_missing_admit} 条：保留 NULL 并标记 `admit_prob_missing`；"
                 "不做中位数/均值插补，评分时按“未知不给分”（0 分）处理，明细页可见标记。")
    if len(flagged):
        lines.append("")
        lines.append(_md_table(flagged, ["id", "school", "quality_flags", "admit_prob"]))
    if len(rejected):
        lines.append("")
        lines.append(f"- 拒收记录 {len(rejected)} 条（不参与评分）：")
        lines.append("")
        lines.append(_md_table(rejected, ["id", "school", "reasons"]))
    lines.append("")

    # 口径折算
    lines.append("## 2. 学费口径折算")
    lines.append("")
    lines.append("- `per_year`：全程学费 = tuition × duration；`total`：全程学费 = tuition。")
    lines.append("- 全程总成本 = 全程学费 + living_cost × duration；预算判定：总成本 > 400000 记 `over_budget=1`。")
    lines.append("")
    basis_show = pd.DataFrame([
        {"tuition_basis": "per_year", "n_projects": int((clean["tuition_basis"] == "per_year").sum()),
         "min_duration": clean.loc[clean["tuition_basis"] == "per_year", "duration"].min(),
         "max_duration": clean.loc[clean["tuition_basis"] == "per_year", "duration"].max(),
         "n_multi_year_per_year": int(((clean["tuition_basis"] == "per_year") & (clean["duration"] > 1)).sum())},
        {"tuition_basis": "total", "n_projects": int((clean["tuition_basis"] == "total").sum()),
         "min_duration": clean.loc[clean["tuition_basis"] == "total", "duration"].min(),
         "max_duration": clean.loc[clean["tuition_basis"] == "total", "duration"].max(),
         "n_multi_year_per_year": 0},
    ])
    lines.append(_md_table(basis_show))
    lines.append("")
    lines.append("折算被实际触发的记录（`per_year` 且学制 > 1，或 `total`）：")
    lines.append("")
    affected = clean[(clean["duration"] > 1) | (clean["tuition_basis"] == "total")]
    lines.append(_md_table(affected, ["id", "school", "tuition", "tuition_basis", "duration",
                                      "tuition_total", "total_cost", "over_budget"]))
    lines.append("")

    # 预算硬约束
    over = clean[clean["over_budget"] == 1]
    lines.append("## 3. 预算硬约束（40 万）")
    lines.append("")
    lines.append(f"- 预算内 {len(clean) - len(over)} 条，超预算 {len(over)} 条"
                 "（`over_budget=1`，评分时列入“预算外”，不占主申/备选/保底名额）。")
    if len(over):
        lines.append("")
        lines.append(_md_table(over, ["id", "school", "tuition_total", "total_cost"]))
    lines.append("")

    # SQL 视图
    lines.append("## 4. SQL 汇总视图")
    lines.append("")
    lines.append("`v_region_stats`：")
    lines.append("")
    lines.append(_md_table(region_stats))
    lines.append("")
    lines.append("`v_basis_mix`：")
    lines.append("")
    lines.append(_md_table(basis_mix))
    lines.append("")
    return "\n".join(lines)


def run_pipeline(csv_path=CSV_PATH, db_path=DB_PATH, report_path=REPORT_PATH):
    """跑完整管线：读 CSV → 建库 → 原始层入表 → 校验 → 清洗层入表 → 汇总视图 → 报告。"""
    csv_path, db_path, report_path = Path(csv_path), Path(db_path), Path(report_path)

    raw = pd.read_csv(csv_path, dtype=str, keep_default_na=False, encoding="utf-8-sig")
    lacking = [c for c in RAW_COLS if c not in raw.columns]
    if lacking:
        raise ValueError(f"CSV 缺少字段: {lacking}")
    raw = raw[RAW_COLS]

    clean, rejected = validate(raw)

    if db_path.exists():
        db_path.unlink()
    conn = sqlite3.connect(db_path)
    try:
        conn.executescript(SCHEMA_PATH.read_text(encoding="utf-8"))

        conn.executemany(
            f"INSERT INTO projects_raw ({','.join(RAW_COLS)}) VALUES ({','.join('?' * len(RAW_COLS))})",
            [tuple(str(r[c]) for c in RAW_COLS) for r in raw.to_dict("records")],
        )
        conn.executemany(
            f"INSERT INTO projects ({','.join(PROJECT_COLS)}) VALUES ({','.join('?' * len(PROJECT_COLS))})",
            [tuple(
                None if (isinstance(v, float) and v != v) else v
                for v in (r[c] for c in PROJECT_COLS)
            ) for r in clean.to_dict("records")],
        )
        conn.executemany(
            "INSERT INTO projects_rejected (id, school, reasons) VALUES (?, ?, ?)",
            [(r["id"], r["school"], r["reasons"]) for r in rejected.to_dict("records")],
        )
        conn.commit()

        region_stats = pd.read_sql_query(
            "SELECT * FROM v_region_stats ORDER BY region", conn)
        basis_mix = pd.read_sql_query(
            "SELECT * FROM v_basis_mix ORDER BY tuition_basis", conn)
        n_db = conn.execute("SELECT COUNT(*) FROM projects").fetchone()[0]
        assert n_db == len(clean), "入库行数与清洗结果不一致"
    finally:
        conn.close()

    report_path.write_text(
        _build_report(raw, clean, rejected, region_stats, basis_mix), encoding="utf-8")

    return clean, rejected, {
        "n_raw": len(raw),
        "n_clean": len(clean),
        "n_rejected": len(rejected),
        "n_over_budget": int(clean["over_budget"].sum()),
        "n_missing": int(clean.isna().sum().sum()),
        "region_stats": region_stats,
        "basis_mix": basis_mix,
        "db_path": str(db_path),
        "report_path": str(report_path),
    }


if __name__ == "__main__":
    clean, rejected, summary = run_pipeline()
    print(f"原始 {summary['n_raw']} 行 → 清洗 {summary['n_clean']} 行，拒收 {summary['n_rejected']} 行，"
          f"超预算 {summary['n_over_budget']} 行，缺失单元格 {summary['n_missing']} 个")
    print(f"库文件：{summary['db_path']}")
    print(f"清洗报告：{summary['report_path']}")
