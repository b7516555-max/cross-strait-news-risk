# Phase 5 資料品質檢查紀錄

更新：2026-12-05（本機已知 main 快照合併後；不代表 GitHub 最新狀態）

## 快照與結構檢查

- 驗收基準：離線合併提交 `e2507b602e78094c8aa18f9cae7432cc0722e95b`；已知 main `6138f4f1234a0585ade2dc4040021c68b66c9f2f`；合併前 RC `cdf44c33fef6596df12317baf521d9dc84cf018c`。
- 資料更新時間：`data/news.json` 標記 `2026-12-04T15:39:36Z`；`data/archive/index.json` 標記 `2026-12-04T15:39:55Z`。
- `python3 scripts/audit_data_quality.py --check`：23 個資料集、646 筆結構紀錄、0 筆格式排除、0 個重複識別鍵、0 項結構人工複核提示。另以不帶 `--check` 命令重寫 `data/data_quality.json`。
- 本機快照的 SHA-256、資料集筆數及抽樣候選明細記錄於 `reports/data_quality_review.json`。

此稽核只檢查可解析格式、部分必要欄位、日期格式、HTTPS 網址及重複鍵；**不代表原文、摘要、分類、數字、歸因或司法狀態正確**。

## 固定抽樣規則與本輪狀態

抽樣種子：`cross-strait-news-risk-phase5-offline-2026-12-05`。單一資料集 30 筆以下逐筆列為候選；超過 30 筆時依日期月份、來源網域、分類與查證狀態分層，固定種子輪替取 30 筆。這是待查核樣本清單，不是通過清單。

本輪受 DNS／外網連線限制，沒有取得任何原始來源頁面。機器可讀明細共列 268 筆候選，**語意查核通過 0 筆；268 筆均為 `NOT_TESTED`**。對特定人物、境外操弄歸因、司法狀態及數字的來源核對也全部維持 `NOT_TESTED`。沒有因本輪離線檢查修改正式資料或更正原文。

| 資料集 | 筆數 | 本輪來源查核候選 |
|---|---:|---:|
| cyber_cognitive.json | 119 | 30 / NOT_TESTED |
| cybersecurity.json | 1 | 1 / NOT_TESTED |
| economy.json | 2 | 2 / NOT_TESTED |
| event_classification_review.json | 85 | 30 / NOT_TESTED |
| events.json | 82 | 30 / NOT_TESTED |
| exchange_events.json | 10 | 10 / NOT_TESTED |
| factcheck.json | 5 | 5 / NOT_TESTED |
| information_operations.json | 0 | 0 |
| international.json | 2 | 2 / NOT_TESTED |
| legal_warfare.json | 2 | 2 / NOT_TESTED |
| literacy_questions.json | 0 | 0 |
| maritime.json | 2 | 2 / NOT_TESTED |
| military_daily.json | 2 | 2 / NOT_TESTED |
| national_security.json | 4 | 4 / NOT_TESTED |
| news.json | 200 | 30 / NOT_TESTED |
| party_contact.json | 4 | 4 / NOT_TESTED |
| pla_activity.json | 11 | 11 / NOT_TESTED |
| pla_history.json | 24 | 24 / NOT_TESTED |
| politician_ranking.json | 4 | 4 / NOT_TESTED |
| politicians_visit.json | 42 | 30 / NOT_TESTED |
| resilience.json | 0 | 0 |
| source_audit.json | 19 | 19 / NOT_TESTED |
| source_health.json | 26 | 26 / NOT_TESTED |

## 本機資料一致性檢查

- 最新已知 main 更新包含 200 則新聞、82 筆統一事件、4 個封存事件月份；本輪合併未以舊 RC 快照覆蓋 main 的資料更新。
- 82 個目前統一事件 ID 唯一，且各有對應永久事件頁。工作樹保留 190 個既有事件頁，全部出現在重新生成的 211 筆 sitemap URL 中。
- 以既有 `fetch_all.party_counts()` 重算 `politicians_visit.json`，結果與 `party_contact.json` 一致。
- 兩筆 `military_daily.json` 使用不同觀測期間；所有已知越線／相關空域值均不大於共機數，公務船與共艦分欄，來源欄位為 HTTPS。這是本機模型一致性檢查，不是本輪重新查閱國防部公告。
- 本機已知快照中，軍事資料觀測日為 2026-12-03 與 2026-12-04，來源 URL 分別指向 MND 88392、88395。前一輪成果報告記載曾核對這兩筆官方公告；本輪未重新連線複核，也未驗證其後續更正。

## 尚待網路恢復後完成

依 `reports/data_quality_review.json` 的固定候選順序，取得合法可讀原始來源後，逐筆核對來源存在、標題、摘要、事件日期、數字、歸因、司法狀態、證據等級與更正／撤回。無法取得來源時仍記 `NOT_TESTED`，不得改列通過。任何正式資料修正需保留原永久網址及更正歷程，並重跑生成與回歸測試。

## 遠端候選查核補記（2026-12-05）

候選 SHA `d00f327c1855d048dd5fca52adfa12ce4631bd07` 的 GitHub Actions run `47391044570` 確認 Python 測試 49/49 通過。這不改變來源語意抽樣狀態：268 筆仍未逐筆查看原文，故均不得標記為語意通過。另查到國防部 115/12/04 公告列值與本機 2026-12-04 軍事資料相符（共機 11、越線/相關空域 10、共艦 7、公務船 1）；排程連續更新與更正同步未測。

## 第三輪補記（2026-12-05）

本輪未重跑結構稽核替代語意查核。固定清單 268 筆仍全部 `NOT_TESTED`；沒有任何新增原文語意通過紀錄。國防部 12/04 公告與既有軍事列值相符的單日比對，不等於每日排程、公告更正或來源失敗保護驗收。

2026-12-05 另查國防部即時軍事動態列表，當時最新公告為 115.12.04，尚無 115.12.05 項目。原文觀測期間與共機11／越線及相關空域10／共艦7／公務船1均與候選列值相符。這是單次官方來源核對，未驗證排程與後續更正同步。
