"""
合并与校验：把 candidates.json（自动抽取）与 manual/overrides.csv（人工核实）合并。
优先级：人工值 > 自动候选值 > 留空（绝不填假值）。
做学费口径折算、必填校验，输出：
  - data/projects_verified.csv  最终可用数据（字段与 projects.csv 一致）
  - provenance.md              每个数值的来源、抓取方式、核实日期
缺失字段会在校验报告中列出，不会用示例值填补。

用法：python scraper/build.py
"""

import csv
import json
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
CAND = HERE / "candidates.json"
OVR = HERE / "manual" / "overrides.csv"
OUT_CSV = ROOT / "data" / "projects_verified.csv"
OUT_PROV = HERE / "provenance.md"

FIELDS = ["id", "name", "school", "region", "qs_rank", "tuition",
          "tuition_basis", "duration", "ielts", "gpa", "admit_prob", "living_cost"]
NUMERIC = ["qs_rank", "tuition", "duration", "ielts", "gpa", "admit_prob", "living_cost"]
BASE_CSV = ROOT / "data" / "projects.csv"


def load_base():
    """id → 记录：name / region 以 data/projects.csv 为底座（overrides.csv 没有这两列）。"""
    if not BASE_CSV.exists():
        return {}
    with BASE_CSV.open(encoding="utf-8-sig") as f:
        return {r["id"]: r for r in csv.DictReader(f)}


def load_candidates():
    p = CAND
    if not p.exists():
        return {}
    data = json.loads(p.read_text(encoding="utf-8"))
    return {
        r["id"]: {k: v["value"] for k, v in r["fields"].items() if v.get("value") is not None}
        for r in data
    }


def load_overrides():
    rows = {}
    with OVR.open(encoding="utf-8-sig") as f:
        for row in csv.DictReader(f):
            cells = {k: (v.strip() if v else "") for k, v in row.items()}
            rows[cells["id"]] = cells
    return rows


def build():
    cand = load_candidates()
    ovr = load_overrides()
    base = load_base()

    out_rows, prov_lines = [], []
    prov_lines.append("# 数据溯源报告\n")
    prov_lines.append(f"生成时间：{datetime.now(timezone.utc).isoformat()}\n")
    prov_lines.append("每个数值标注来源方式：`manual`=人工核实，`auto`=脚本抽取（仍需复核）。\n")
    prov_lines.append("| 项目 | 字段 | 取值 | 方式 | 来源 / 依据 | 核实日期 |")
    prov_lines.append("|---|---|---|---|---|---|")

    missing_report = []

    for pid, o in ovr.items():
        b = base.get(pid, {})
        row = {"id": pid, "name": b.get("name", ""), "school": o["school"],
               "region": b.get("region", "")}
        c = cand.get(pid, {})

        for f in FIELDS:
            if f in ("id", "name", "school", "region"):
                continue
            manual_val = o.get(f, "")
            auto_val = c.get(f)

            if manual_val not in ("", None):
                val, method = manual_val, "manual"
                src = o.get("source_urls", "") or o.get("evidence_note", "")
                date = o.get("verified_at", "")
            elif auto_val not in ("", None):
                val, method = auto_val, "auto"
                src = "脚本正则抽取，待人工复核"
                date = ""
            else:
                val, method = "", "MISSING"
                src = "未采集，需人工填写"
                date = ""
                missing_report.append(f"{pid} {o['school']}：{f}")

            if f in NUMERIC and val != "":
                try:
                    val = float(val)
                    if val.is_integer():
                        val = int(val)
                except ValueError:
                    pass

            row[f] = val
            prov_lines.append(
                f"| {o['school']} | {f} | {val} | {method} | {src} | {date} |"
            )

        out_rows.append(row)

    # 校验：必填字段完整性
    critical = ["qs_rank", "tuition", "tuition_basis", "duration", "ielts", "gpa"]
    incomplete = [r for r in out_rows if any(r.get(f, "") == "" for f in critical)]

    with OUT_CSV.open("w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fieldnames=FIELDS)
        w.writeheader()
        for r in out_rows:
            w.writerow({k: r.get(k, "") for k in FIELDS})

    OUT_PROV.write_text("\n".join(prov_lines) + "\n", encoding="utf-8")

    print(f"已生成：{OUT_CSV.relative_to(ROOT)}（{len(out_rows)} 行）")
    print(f"溯源报告：{OUT_PROV.relative_to(ROOT)}")
    print(f"\n校验：{len(out_rows) - len(incomplete)}/{len(out_rows)} 行关键字段完整")
    if missing_report:
        print(f"\n待人工填写字段 {len(missing_report)} 项（未用假值填充）：")
        for m in missing_report[:40]:
            print("  -", m)
        if len(missing_report) > 40:
            print(f"  ... 另有 {len(missing_report) - 40} 项")
    if incomplete:
        print("\n注意：存在关键字段缺失的行，暂不可直接用于评分，请补填 overrides.csv。")


if __name__ == "__main__":
    build()
