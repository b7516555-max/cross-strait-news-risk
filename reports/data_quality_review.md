# Phase 5 資料品質檢查紀錄

更新：2026-12-06（資料快照提交 `7b28d9aab5da3ea009cb8d4edda3bfb9394cb17f`；遠端 CI 仍測試 `2ec35913ec6fb39003a1c28e1bb465f91f6c7355`）

## 快照與結構檢查

- 驗收基準：資料檔案 SHA-256 快照固定於資料修正提交 `7b28d9aab5da3ea009cb8d4edda3bfb9394cb17f`；已知 main `0541a3e75233a4930038bc25b473cfb53a1743a2`。
- 資料更新時間：`data/news.json` 標記 `2026-12-05T12:42:52Z`；各來源檔 SHA-256 與資料集筆數見 JSON 快照。
- `python3 scripts/audit_data_quality.py --check`：23 個資料集、661 筆結構紀錄、0 筆格式排除、0 個重複識別鍵、0 項結構複核提示。此為結構檢查，不是語意核對。
- 本機快照的 SHA-256、資料集筆數及抽樣候選明細記錄於 `reports/data_quality_review.json`。

此稽核只檢查可解析格式、部分必要欄位、日期格式、HTTPS 網址及重複鍵；**不代表原文、摘要、分類、數字、歸因或司法狀態正確**。

## 固定抽樣規則與本輪狀態

抽樣種子：`cross-strait-news-risk-phase5-offline-2026-12-05`。單一資料集 30 筆以下逐筆列為候選；超過 30 筆時依日期月份、來源網域、分類與查證狀態分層，固定種子輪替取 30 筆。這是待查核樣本清單，不是通過清單。

固定抽樣名單共 268 筆資料列。第四輪追加來源核對後，現況為 **10 筆 `PASS`、7 筆 `PARTIALLY_REVIEWED`、251 筆 `NOT_TESTED`**；部分查核不算通過。未讀取到足夠原文、後續司法狀態未查或證據不足者保留未測。固定清單不替換樣本；抽樣建立後新增的 2026-12-05 國防部公告另列於 JSON 的 `supplemental_checks`，不計入 268 筆。

| 資料集 | 筆數 | 本輪來源查核候選 |
|---|---:|---:|
| cyber_cognitive.json | 120 | 30 / 固定樣本，狀態詳逐筆明細 |
| cybersecurity.json | 1 | 1 / PASS |
| economy.json | 2 | 1 PASS、1 NOT_TESTED |
| event_classification_review.json | 85 | 30 / 固定樣本，狀態詳逐筆明細 |
| events.json | 85 | 30 / 固定樣本，含已查核與未測項目 |
| exchange_events.json | 10 | 10 / NOT_TESTED |
| factcheck.json | 5 | 5 / NOT_TESTED |
| information_operations.json | 0 | 0 |
| international.json | 2 | 2 / PASS |
| legal_warfare.json | 2 | 2 / PARTIALLY_REVIEWED |
| literacy_questions.json | 0 | 0 |
| maritime.json | 2 | 2 / NOT_TESTED |
| military_daily.json | 3 | 2 / PASS（固定樣本）；新增公告另列 supplemental check |
| national_security.json | 4 | 1 PASS、3 PARTIALLY_REVIEWED |
| news.json | 200 | 30 / NOT_TESTED |
| party_contact.json | 4 | 4 / NOT_TESTED |
| pla_activity.json | 21 | 11 / 固定樣本，狀態詳逐筆明細 |
| pla_history.json | 24 | 24 / NOT_TESTED |
| politician_ranking.json | 4 | 4 / NOT_TESTED |
| politicians_visit.json | 42 | 30 / NOT_TESTED |
| resilience.json | 0 | 0 |
| source_audit.json | 19 | 19 / NOT_TESTED |
| source_health.json | 26 | 26 / NOT_TESTED |

## 本機資料一致性檢查

- 遠端候選資料含 200 則新聞、85 筆統一事件、3 筆每日軍事觀測與 4 個封存事件月份；候選合併 main 後未以舊 RC 新聞快照取代 main 的最新資料。
- 85 個目前統一事件 ID 唯一；工作樹保留 195 個永久事件頁（含歷史／更正頁），生成後仍存在。完整 URL 對照由 sitemap 與事件生成測試驗收。
- 以既有 `fetch_all.party_counts()` 重算 `politicians_visit.json`，結果與 `party_contact.json` 一致。
- 三筆 `military_daily.json` 使用不同觀測期間；所有已知越線／相關空域值均不大於共機數，公務船與共艦分欄，來源欄位為 HTTPS。這是資料模型一致性檢查，逐筆原文查核狀態見下文。
- 本機已知快照中，軍事資料觀測日為 2026-12-03 與 2026-12-04，來源 URL 分別指向 MND 88392、88395。前一輪成果報告記載曾核對這兩筆官方公告；本輪未重新連線複核，也未驗證其後續更正。

## 尚待網路恢復後完成

依 `reports/data_quality_review.json` 的固定候選順序，取得合法可讀原始來源後，逐筆核對來源存在、標題、摘要、事件日期、數字、歸因、司法狀態、證據等級與更正／撤回。無法取得來源時仍記 `NOT_TESTED`，不得改列通過。任何正式資料修正需保留原永久網址及更正歷程，並重跑生成與回歸測試。

## 遠端候選查核補記（2026-12-05）

候選 SHA `d00f327c1855d048dd5fca52adfa12ce4631bd07` 的 GitHub Actions run `47391044570` 確認 Python 測試 49/49 通過。這不改變來源語意抽樣狀態：268 筆仍未逐筆查看原文，故均不得標記為語意通過。另查到國防部 115/12/04 公告列值與本機 2026-12-04 軍事資料相符（共機 11、越線/相關空域 10、共艦 7、公務船 1）；排程連續更新與更正同步未測。

## 第三輪補記（2026-12-05）

本輪未重跑結構稽核替代語意查核。固定清單 268 筆仍全部 `NOT_TESTED`；沒有任何新增原文語意通過紀錄。國防部 12/04 公告與既有軍事列值相符的單日比對，不等於每日排程、公告更正或來源失敗保護驗收。

2026-12-05 另查國防部即時軍事動態列表，當時最新公告為 115.12.04，尚無 115.12.05 項目。原文觀測期間與共機11／越線及相關空域10／共艦7／公務船1均與候選列值相符。這是單次官方來源核對，未驗證排程與後續更正同步。

## 第四輪官方來源查核批次（2026-12-06）

依既有固定268筆抽樣名單核對官方原文；沒有更換樣本。查核者為 AI 輔助來源核對，不是人工專家審查。此次處理9筆資料列：4筆完整通過、5筆部分核對（後續司法狀態仍未查）、其餘259筆尚未開始。

| 資料列 | 原文查核結果 | 核對內容與限制 |
|---|---|---|
| `judicial-2026-natl-115-1`（`national_security.json`、`events.json`） | PASS | 司法院原文核對標題、115/11/26宣判日期、判刑數字、國安案件分類及「得上訴、尚非確定」狀態。 |
| `mjib-2025-national-security-indictment-7` | PARTIALLY_REVIEWED | 調查局原文確認發布日2025/11/18、高檢署起訴7人及北檢起訴3人。後續法院狀態未核對。原資料 `published_at` 誤列2015/11/30，已更正並保存更正紀錄。 |
| `judicial-2023-natl-112-191`（`national_security.json`、`events.json`） | PARTIALLY_REVIEWED | 司法院原文確認112/7/21宣判及摘要中有罪、無罪部分區分。後續上訴審級及確定狀態未核對。 |
| `judicial-2021-natl-109-772`（`national_security.json`、`events.json`） | PARTIALLY_REVIEWED | 司法院原文確認109年度訴字第772號、2021/5/10宣判及110/5/11發布；後續上訴審級及確定狀態未核對。 |
| `mil_202612032200`、`mil_202612022200` | PASS | 國防部原文逐筆核對觀測期間、共機、越線／相關空域、共艦、公務船數值。 |

已讀原文：司法院（https://www.judicial.gov.tw/tw/cp-1888-1656598-702cb-1.html、https://www.judicial.gov.tw/tw/cp-1888-907577-e93c1-1.html、https://www.judicial.gov.tw/tw/cp-1888-423623-f3371-1.html）、法務部調查局（https://www.mjib.gov.tw/news/Details/1/1141）、國防部（https://www.mnd.gov.tw/news/plaact/88395、https://www.mnd.gov.tw/news/plaact/88392）。逐筆欄位及證據摘要見 `reports/data_quality_review.json`。

### 最新每日軍事公告與自動更新限制

另查國防部2026/12/05最新公告（https://www.mnd.gov.tw/news/plaact/88398）：觀測期為2026/12/04 0600至12/05 0600，列共機23架次、逾中線及相關空域18架次、共艦9艘、公務船1艘。已依該官方原文逐欄新增2026/12/05觀測列（23、18、9、1），更新 `data/military_daily.json` 並重新產生首頁預渲染。日期採原文0600至0600的台灣時間觀測期；來源未公布精確發布時刻，因此不虛構 `published_at` 時間。一次本機呼叫 `fetch_mnd_daily()` 回傳0筆，未能證明程式化擷取成功；此列是 AI 輔助人工讀取官方原文後的明確資料補正，不代表排程／自動擷取通過。自動排程與來源失敗保護的端到端驗收仍為 NOT_TESTED。

### 第四輪追加來源查核（2026-12-06；AI 輔助，非人工專家審查）

依同一份固定種子候選清單追加查核6筆，未替換原抽樣。官方頁面／來源正文可讀內容用於核對標題、摘要、日期、數值、分類及歸因；法律文件若只讀到官方索引而未取得全文，維持部分查核。這6筆新增4筆 `PASS`、2筆 `PARTIALLY_REVIEWED`；機器明細依資料列逐筆計數。其後追加的2筆海域資料亦已核對。固定清單最新總計為 **10筆 PASS、7筆 PARTIALLY_REVIEWED、251筆 NOT_TESTED**（268筆為資料列，不是去重後事件數）。機器明細以 `reports/data_quality_review.json` 為準。

| 資料集／識別碼 | 狀態 | 已實際核對及限制 |
|---|---|---|
| `cybersecurity.json` / `moda-government-threat-stats-2025` | PASS | 數位發展部資安署官方統計頁／文件內容可讀；確認統計年度、威脅分類及36.5%／27.8%／19.8%數值，並保留其為聯防監控情資分類而非已成功入侵事件的語境。 |
| `economy.json` / `economy-cn-ecfa-134-items-2024-06` | PASS | 陸委會官方公告可讀；確認2024-05-30公告、2024-06-15生效、134項產品及措施歸因，摘要區分措施事實與主管機關評述。 |
| `international.json` / `international-japan-taiwan-strait-statement-2025` | PASS | 日本外務省聲明可讀；確認2025-12-31日期、對台海演訓的表述、對中方表達關切及和平對話立場。 |
| `international.json` / `international-uk-taiwan-strait-statement-2025-12` | PASS | 英國外交部聲明可讀；確認2025-12-30聲明內容與歸因，資料列沒有把聲明發布日誤作事件日。 |
| `legal_warfare.json` / `legal-un-ga-2758` | PARTIALLY_REVIEWED | 聯合國數位圖書館官方紀錄可讀到文件題名及文件索引；未取得決議全文，故未判定完整摘要、日期或法律解讀。 |
| `legal_warfare.json` / `legal-mac-2758-statement-2026` | PARTIALLY_REVIEWED | 陸委會官方頁面文字可讀，確認其為台灣主管機關立場陳述；確切發布日及完整法律論證未能核實，不將立場說法當成決議原文或普遍法律結論。 |

官方來源 URL、逐欄結果及查核時間保存在 JSON 明細。外部來源讀取的摘要性證據另見官方原文 URL；搜尋索引或頁面狀態本身不作為語意通過依據。其餘251筆未完成原文逐筆核對，發布門檻仍阻斷。


### 第四輪追加來源查核（2026-12-06；AI 輔助，非人工專家審查）

沿用固定268筆清單再核對2筆海域安全資料，沒有替換抽樣。中央社原文（https://www.cna.com.tw/news/aipl/202612020010.aspx）可讀，核對標題、台灣時間2026/12/2 04:38發布時間、文中分別提到的11/30及11/12海巡觀測資訊與美國國務院發言人引述；該報導涵蓋多個日期，資料未填單一事件日期合理。海巡署金馬澎分署原文（https://www.cga.gov.tw/GipOpen/wSite/ct?ctNode=8195&mp=9996&xItem=169469）可讀，核對2026/11/09更新日期、內文「今(9)日」、四艘中國海警船14:50進入金門限制水域、16:50全數離開，以及機關對事件的歸因。據原文將 `data/maritime.json` 與 `data/events.json` 的 `cga-2026-kinmen-latest.event_date` 從空值更正為 `2026-11-09`，保留 ID 和永久事件路徑，並重建事件頁。兩筆完整欄位摘要及更正證據已寫入 JSON 明細。清單狀態更新為10 PASS、7 PARTIALLY_REVIEWED、251 NOT_TESTED；這是 AI 輔助來源核對，非人工專家審查。
