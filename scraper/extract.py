"""
抽取器：从 raw/ 的 HTML 中按 sources.json 的 regex 规则抽取候选值。
结果写入 candidates.json，每个字段带 status：
  - auto   : 正则命中，给出候选值与来源文件（仍需人工扫一眼确认）
  - manual : 策略为 manual 或正则未命中，值留空等待人工填写
绝不猜测、不填假值。

用法：python scraper/extract.py
"""

import json
import re
from pathlib import Path

HERE = Path(__file__).resolve().parent
RAW = HERE / "raw"
SOURCES = HERE / "sources.json"
LOG = HERE / "fetch_log.json"
OUT = HERE / "candidates.json"


def load_json(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def extract():
    cfg = load_json(SOURCES)
    log = load_json(LOG)
    policy = cfg["field_policy"]

    # id -> {field_hint: file}
    file_map = {}
    for item in log["items"]:
        if item.get("file"):
            file_map.setdefault(item["id"], {})[item["field_hint"]] = item["file"]

    result = []
    for proj in cfg["projects"]:
        pid = proj["id"]
        rec = {"id": pid, "school": proj["school"], "name": proj["name"], "fields": {}}

        for field, rule in policy.items():
            strategy = rule["strategy"]
            src = {"strategy": strategy, "value": None, "status": "manual", "source_file": None}

            if strategy == "regex":
                # 只在该字段允许的来源页里搜（默认全部已抓文件）
                hints = rule.get("source_hints") or list(file_map.get(pid, {}).keys())
                for hint in hints:
                    fname = file_map.get(pid, {}).get(hint)
                    if not fname:
                        continue
                    html = (RAW / fname).read_text(encoding="utf-8", errors="ignore")
                    for m in re.finditer(rule["regex"], html, re.I):
                        val = m.group(1) if m.groups() else m.group(0)
                        # 数值范围校验，拦截 2026/1900 这类误匹配
                        try:
                            num = float(val)
                        except ValueError:
                            continue
                        if "min" in rule and num < rule["min"]:
                            continue
                        if "max" in rule and num > rule["max"]:
                            continue
                        src["value"] = val
                        src["status"] = "auto"
                        src["source_file"] = fname
                        src["field_hint"] = hint
                        break
                    if src["status"] == "auto":
                        break
                if src["status"] == "manual":
                    src["note"] = "正则未命中，转人工"
            else:
                src["note"] = rule.get("why", "需人工核实")

            rec["fields"][field] = src
        result.append(rec)

    OUT.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")

    auto = sum(1 for r in result for f in r["fields"].values() if f["status"] == "auto")
    total = sum(len(r["fields"]) for r in result)
    print(f"抽取完成：自动命中 {auto}/{total} 个字段，其余转人工")
    print(f"候选值见 {OUT.name}（auto 项也需人工扫一眼确认）")
    return result


if __name__ == "__main__":
    extract()
