"""
抓取器：下载 sources.json 中配置的页面到 raw/，并记录来源与日期。
绝不编造内容——抓不到的 URL 会在 fetch_log.json 里标记 failed。

用法：
    python scraper/fetch.py                 # 抓全部项目的全部 URL
    python scraper/fetch.py --id P01        # 只抓某项目
    python scraper/fetch.py --no-ssl-verify # 本机代理 CA 异常时关闭校验
"""

import argparse
import hashlib
import json
import time
from datetime import datetime, timezone
from pathlib import Path

import requests

HERE = Path(__file__).resolve().parent
RAW = HERE / "raw"
LOG = HERE / "fetch_log.json"
SOURCES = HERE / "sources.json"

UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/124.0 Safari/537.36"
)


def safe_name(url: str) -> str:
    """URL -> 安全文件名。"""
    return hashlib.md5(url.encode("utf-8")).hexdigest()[:16]


def fetch_all(project_id=None, ssl_verify=True, delay=1.0, timeout=25):
    cfg = json.loads(SOURCES.read_text(encoding="utf-8"))
    RAW.mkdir(parents=True, exist_ok=True)

    log = {"fetched_at": datetime.now(timezone.utc).isoformat(), "items": []}
    projects = cfg["projects"]
    if project_id:
        projects = [p for p in projects if p["id"] == project_id]

    for proj in projects:
        # 收集该项目所有非空 URL，去重
        url_map = {}
        for key in ("homepage", "tuition_url", "entry_url", "qs_url"):
            u = proj.get(key, "")
            if u:
                url_map[key] = u

        for key, url in url_map.items():
            item = {
                "id": proj["id"], "school": proj["school"],
                "field_hint": key, "url": url,
            }
            try:
                resp = requests.get(
                    url, headers={"User-Agent": UA},
                    timeout=timeout, verify=ssl_verify,
                )
                item["status"] = resp.status_code
                if resp.ok:
                    name = f"{proj['id']}_{key}_{safe_name(url)}.html"
                    (RAW / name).write_text(resp.text, encoding="utf-8")
                    item["file"] = name
                    item["bytes"] = len(resp.text)
                else:
                    item["file"] = None
                    item["note"] = f"HTTP {resp.status_code}，内容未保存"
            except Exception as e:
                item["status"] = None
                item["file"] = None
                item["note"] = f"{type(e).__name__}: {str(e)[:120]}"
            log["items"].append(item)
            time.sleep(delay)  # 礼貌抓取

    LOG.write_text(json.dumps(log, ensure_ascii=False, indent=2), encoding="utf-8")
    ok = sum(1 for i in log["items"] if i.get("status") == 200)
    print(f"抓取完成：成功 {ok}/{len(log['items'])}，日志见 {LOG.name}")
    for i in log["items"]:
        flag = "OK " if i.get("status") == 200 else "SKIP"
        print(f"  [{flag}] {i['id']} {i['field_hint']:<11} {i.get('status')} {i['url']}")
    return log


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--id", help="只抓指定项目 ID，如 P01")
    ap.add_argument("--no-ssl-verify", action="store_true", help="关闭 SSL 证书校验")
    ap.add_argument("--delay", type=float, default=1.0, help="请求间隔秒")
    args = ap.parse_args()
    fetch_all(args.id, ssl_verify=not args.no_ssl_verify, delay=args.delay)
