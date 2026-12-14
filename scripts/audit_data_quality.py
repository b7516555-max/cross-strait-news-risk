#!/usr/bin/env python3
"""Audit public JSON datasets without mutating source data."""
from __future__ import annotations

import argparse
import datetime as dt
import json
import pathlib
import re
import sys
from collections import Counter

ROOT = pathlib.Path(__file__).resolve().parents[1]
SKIP = {"data_quality.json", "event.schema.json"}


def read_payload(path: pathlib.Path):
    payload = json.loads(path.read_text(encoding="utf-8"))
    if isinstance(payload, dict) and isinstance(payload.get("data"), list):
        return payload, payload["data"]
    if isinstance(payload, list):
        return {}, payload
    return payload, []


def audit_file(path: pathlib.Path, checked_at: str):
    name = path.name
    issues = []
    try:
        payload, rows = read_payload(path)
    except Exception as exc:
        return {"dataset": name, "valid_records": 0, "excluded_records": 1,
                "missing_field_count": 0, "duplicate_count": 0, "checked_at": checked_at,
                "coverage_period": None, "limitations": ["JSON 無法解析：" + type(exc).__name__],
                "manual_review": ["檔案解析失敗"]}
    if not isinstance(rows, list):
        rows = []
        issues.append("資料根節點不是陣列或標準 data 欄位")
    required = {
        "military_daily.json": ("id", "observation_date", "period_start", "period_end", "source_url", "aircraft", "ships", "official_vessels", "median_line_or_adiz"),
        "events.json": ("id", "title", "category", "sources", "evidence_level", "verification_status"),
        "national_security.json": ("id", "title", "sources", "judicial_status"),
        "maritime.json": ("id", "title", "sources", "attribution_status"),
        "factcheck.json": ("title", "url", "published_at", "verdict", "source"),
        "news.json": ("title", "url", "published_at", "category"),
    }.get(name, ())
    missing = 0
    ids, urls = [], []
    dates = []
    malformed = 0
    for index, row in enumerate(rows):
        if not isinstance(row, dict):
            malformed += 1
            continue
        # 統計值 null 是「未知」的合法狀態；只檢查欄位是否存在。
        missing += sum(1 for key in required if key not in row)
        for field in ("event_date", "published_at", "observation_date", "period_start", "period_end", "updated_at"):
            value = row.get(field)
            if not value:
                continue
            try:
                parsed = dt.datetime.fromisoformat(str(value).replace("Z", "+00:00"))
                dates.append(parsed.date().isoformat())
            except (TypeError, ValueError):
                malformed += 1
                issues.append(f"第 {index + 1} 筆 {field} 日期格式無法解析")
        identifier = row.get("id")
        if identifier:
            ids.append(str(identifier))
        for field in ("url", "source_url"):
            value = row.get(field)
            if value:
                if not str(value).startswith("https://"):
                    malformed += 1
                    issues.append(f"第 {index + 1} 筆 {field} 不是 HTTPS 網址")
                urls.append(str(value).split("#", 1)[0])
        if name == "military_daily.json":
            for field in ("aircraft", "ships", "official_vessels", "median_line_or_adiz"):
                value = row.get(field)
                if value is not None and (not isinstance(value, int) or value < 0):
                    malformed += 1
                    issues.append(f"第 {index + 1} 筆 {field} 不是 null 或非負整數")
    identity_keys = []
    for row in rows:
        if not isinstance(row, dict):
            continue
        if row.get("id"):
            key = ("id", str(row["id"]))
        elif name == "military_daily.json":
            key = ("period", row.get("period_start"), row.get("period_end"))
        elif name == "pla_history.json":
            key = ("month", row.get("month") or row.get("period_start"))
        else:
            source_url = row.get("url") or row.get("source_url")
            key = ("url", str(source_url).split("#", 1)[0]) if source_url else ("row", json.dumps(row, sort_keys=True, ensure_ascii=False))
        identity_keys.append(key)
    duplicates = sum(count - 1 for count in Counter(identity_keys).values() if count > 1)
    if missing:
        issues.append(f"必要欄位缺漏 {missing} 個")
    if malformed:
        issues.append(f"格式或型別異常 {malformed} 個")
    if duplicates:
        issues.append(f"識別碼／來源網址重複 {duplicates} 筆")
    period = [min(dates), max(dates)] if dates else None
    return {
        "dataset": name,
        "valid_records": max(0, len(rows) - malformed),
        "excluded_records": malformed,
        "missing_field_count": missing,
        "duplicate_count": duplicates,
        "checked_at": checked_at,
        "coverage_period": period,
        "limitations": ["結構檢查不等於原文語意查核；來源健康度不等於資料正確性。"],
        "manual_review": issues,
    }


def audit(root: pathlib.Path = ROOT, write: bool = True):
    checked_at = dt.datetime.now(dt.timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")
    datasets = [audit_file(path, checked_at) for path in sorted((root / "data").glob("*.json")) if path.name not in SKIP]
    payload = {
        "status": "success" if not any(item["manual_review"] for item in datasets) else "review_required",
        "checked_at": checked_at,
        "summary": {
            "datasets": len(datasets),
            "valid_records": sum(item["valid_records"] for item in datasets),
            "manual_review_items": sum(len(item["manual_review"]) for item in datasets),
        },
        "data": datasets,
        "note": "此報告僅檢查格式、欄位、日期與重複值；不宣稱已人工核對每篇原文。",
    }
    if write:
        path = root / "data" / "data_quality.json"
        path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return payload


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--check", action="store_true", help="只檢查，不寫出 data/data_quality.json")
    args = parser.parse_args()
    result = audit(write=not args.check)
    print(json.dumps(result["summary"], ensure_ascii=False))
    if args.check and result["status"] != "success":
        sys.exit(1)
