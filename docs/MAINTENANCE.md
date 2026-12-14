# 維護手冊

## 架構與資料流

- scripts/fetch_all.py 讀取 config/sources.json，彙整 RSS 與 Google News 搜尋結果，寫入 data/*.json，更新首頁預渲染及 sitemap。
- data/news.json 是新聞報導庫；data/pla_activity.json 是符合每日活動條件的報導索引；data/military_daily.json 是按國防部觀測期間去重的每日統計。
- data/pla_history.json 是月報或期間統計，口徑與每日架次分開，不得混加。
- scripts/build_observatory.py 產生事件永久頁、資料專區頁與每日／週／月摘要。scripts/audit_data_quality.py 只做結構、欄位、日期與重複值檢查，不等同原文語意審查。

## 新增或停用來源

編輯 config/sources.json，為來源設定唯一 id、正式網址、category、source_type、is_primary_source、逾時秒數及涵蓋限制。搜尋結果是候選，不代表通過分類。停用時設 enabled: false，不要刪除來源歷史或既有資料。

## 軍事每日資料解析

解析器位於 scripts/fetch_all.py 的 parse_military_indicators()、military_period()、parse_military_observation()。每筆以完整 period_start / period_end 去重，未知欄位留 null。公務船與共艦分開；穿越中線數是共機總數子集，不得加總。官方來源優先；媒體引述可補缺欄位，但不得覆寫已知官方數值。調整解析規則後執行：

    python -m unittest discover -s tests -v

必要時使用 scripts/backfill_military.py；回溯資料須核對官方統計口徑，不要把月平均、年度合計反推為每日數字。

## 手動更新與資料更正

執行 python scripts/fetch_all.py 會更新來源、JSON、預渲染首頁及 sitemap。空資料或舊檔格式錯誤時，write_data() 會保留既有有效檔。更正事件請更新原事件 ID、來源及更正紀錄，再執行 python scripts/build_observatory.py；永久網址不得因更正而換 ID。

## 工作流程與部署

- update-news.yml：五分鐘新聞更新；透過 concurrency 避免同 ref 重疊；只在有 diff 時提交 data/、index.html、sitemap 與事件頁。
- browser-tests.yml：Ubuntu runner 執行 Python 與 Chromium／Firefox／WebKit 測試，保留截圖及 Playwright 報告。
- quality-audit.yml：每週產生 data/data_quality.json；格式稽核不會自動宣告內容正確。
- lighthouse.yml：PR、手動或每週執行手機與桌面 Lighthouse 並保存 HTML／JSON Artifact。

正式發布須先開 PR、檢查資料 diff、等待所有必需 workflow 通過，再合併。不可 force push。部署異常時，回復到上一個已驗證的 main commit，重新執行 Actions。

## PWA、快取與排錯

教育頁由 service-worker.js cache-first；即時事件與 military_daily.json 網路優先，離線時回傳明確狀態，不以舊數字充當最新資料。改變快取殼層時增加 CACHE 版本並確認 activate 清理舊快取。家庭清單與測驗狀態只保存在瀏覽器 localStorage。

常見排錯：先檢查 data/source_health.json（連線／解析狀態），再檢查 data/data_quality.json（欄位／日期／重複問題），最後開啟該筆原始來源驗證語意。三者分別代表來源健康、資料結構與內容查核，不可互相替代。
