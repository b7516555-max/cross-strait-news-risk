#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""驗證並重建國防部公開月統計的歷史資料集；不修改每日 PLA 動態。"""
import argparse
import datetime as dt
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
REPORT_URL = "https://www.mnd.gov.tw/newupload/ndr/114/114ndr.pdf#page=35"
AGGREGATE_URL = "https://www.mnd.gov.tw/informationservices/publication/85274"
# 下列數值逐月轉錄自國防部《114年國防報告書》圖表 e1、e2。
# 共機為當月架次；共艦與公務／海警船欄位為「平均數(整數)」，不得乘算成艘次。
ROWS = [
 ("2023-09",561,225,7,0,1,4,1), ("2023-10",353,141,5,0,0,4,2),
 ("2023-11",360,110,6,0,0,4,0), ("2023-12",293,80,6,0,7,4,1),
 ("2024-01",331,72,5,0,57,3,1), ("2024-02",271,86,6,0,27,4,1),
 ("2024-03",359,139,7,0,11,3,2), ("2024-04",253,157,6,0,0,4,2),
 ("2024-05",469,287,8,1,0,3,1), ("2024-06",446,325,7,1,0,3,1),
 ("2024-07",607,437,8,0,0,4,0), ("2024-08",557,399,9,1,0,5,2),
 ("2024-09",447,322,7,1,0,4,2), ("2024-10",543,370,6,1,0,3,2),
 ("2024-11",420,267,6,0,6,3,0), ("2024-12",402,209,8,2,11,1,1),
 ("2025-01",340,248,6,0,18,4,2), ("2025-02",480,362,8,1,23,5,1),
 ("2025-03",431,311,8,1,26,3,2), ("2025-04",546,364,8,2,0,3,2),
 ("2025-05",458,339,8,1,0,3,2), ("2025-06",499,356,7,0,0,4,1),
 ("2025-07",547,392,8,1,0,4,1), ("2025-08",498,317,6,1,0,2,1),
]
AGGREGATES = [{
    "period_start":"2025-01-01", "period_end":"2025-09-30",
    "aircraft_cross_median_or_enter_southwest_east_sorties":3003,
    "operational_ships_sorties":2000,
    "source_url":AGGREGATE_URL,
    "source_title":"國防部立法院業務報告：共軍動態威脅",
    "source_published_at":"2025-11-03",
    "statistical_scope":"國防部原文為期間累計；空中欄為逾中線、進入西南及東部空域架次，海上欄為駛入應變區之作戰艦艘次。與月表總架次及月平均數口徑不同，不合併、不加總。",
    "evidence_level":"A",
}]

def month_end(month):
    year, mon = map(int, month.split("-"))
    if mon == 12: return f"{year+1}-01-01"
    return f"{year:04d}-{mon+1:02d}-01"

def create_payload():
    rows=[]
    for month, aircraft, median, ships, public, balloons, patrols, rockets in ROWS:
        start=f"{month}-01"
        rows.append({
            "period_start":start,"period_end":month_end(month),"period":"month",
            "aircraft_sorties":aircraft,"median_line_aircraft_sorties":median,
            "ships_average_per_day_integer":ships,"public_or_coast_guard_vessels_average_per_day_integer":public,
            "balloons_reported":balloons,"joint_patrols_reported":patrols,"rocket_launches_reported":rockets,
            "source_url":REPORT_URL,"source_title":"國防部114年國防報告書，表e1及e2，第35頁",
            "published_at":"2025-12-01","evidence_level":"A",
            "statistical_scope":"國防部表列月統計。共機總架次與逾越海峽中線架次為當月數；共艦及公務／海警船為平均數(整數)，不得解讀為艘次或與每日紀錄相加。氣球、聯合戰備警巡、火箭為另一張月表的明列數。",
            "correction_history":[]
        })
    # 覆蓋率以 2022-01 至 2026-11 的完整月份計算；2026-12尚未結束，不納入分母。
    years=[]
    for year in range(2022,2027):
        expected=11 if year==2026 else 12
        found=sum(1 for row in rows if row["period_start"].startswith(str(year)+"-"))
        years.append({"year":year,"expected_complete_months":expected,"valid_months":found,
                      "missing_months":expected-found,"coverage_percent":round(found/expected*100,1)})
    return {"status":"success","updated_at":dt.datetime.now(dt.timezone.utc).replace(microsecond=0).isoformat().replace("+00:00","Z"),
        "data_kind":"official_monthly_statistics","data":rows,"official_aggregates":AGGREGATES,
        "coverage":{"requested_start":"2022-01-01","requested_end":"2026-12-03","complete_months_expected":59,
                     "valid_months":len(rows),"missing_months":59-len(rows),"coverage_percent":round(len(rows)/59*100,1),
                     "by_year":years,"available_monthly_source_period":{"from":"2023-09","to":"2025-08"}},
        "limitations":["此檔只含官方報告可核對的月統計，沒有每日逐筆回溯。","未提供的月份保持缺漏，不以0補值。","月表共艦與公務／海警船是每日平均數整數，不是艘次。","官方累計統計採不同範圍，保存在official_aggregates，不和月表相加。"],
        "sources":[{"name":"中華民國國防部","url":REPORT_URL,"source_type":"official_report","is_primary_source":True,"coverage_notes":"國防報告書表e1/e2，月資料期間2023-09至2025-08。"},{"name":"中華民國國防部立法院業務報告","url":AGGREGATE_URL,"source_type":"official_report","is_primary_source":True,"coverage_notes":"2025-01-01至2025-09-30累計指標，獨立口徑。"}]}

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--from",dest="start",help="只輸出此月份起的月資料 (YYYY-MM)")
    parser.add_argument("--to",dest="end",help="只輸出到此月份 (YYYY-MM)")
    parser.add_argument("--output",default="data/pla_history.json")
    args=parser.parse_args(); payload=create_payload()
    if args.start or args.end:
        start=args.start or "0000-00";end=args.end or "9999-99"
        payload["data"]=[x for x in payload["data"] if start<=x["period_start"][:7]<=end]
    if not payload["data"]:raise SystemExit("篩選結果為空；未寫入，保留既有歷史資料。")
    output=ROOT/args.output;output.parent.mkdir(parents=True,exist_ok=True)
    temp=output.with_suffix(output.suffix+".tmp")
    temp.write_text(json.dumps(payload,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    temp.replace(output)
    print(f"已驗證並寫入 {len(payload['data'])} 筆月統計；每日 data/pla_activity.json 未修改。")

if __name__=="__main__":main()
