# 更新紀錄

## Unreleased — 2026-12-03

- 將 RSS 與 Google News 搜尋來源整理到 `config/sources.json`。
- 為 RSS 來源加入有限重試與退避，並記錄成功、無新項目及失敗狀態。
- 新增來源健康狀態 JSON 與首頁來源狀態提示。
- 保護空更新及損壞 JSON，改用原子寫入，並按年月封存逾期新聞。
- 更新網站品牌文案與加入爬蟲單元測試。
- 本次增量版本部署至既有 GitHub Pages 網址；完整範圍與限制見 `reports/v2.0_upgrade_report.md`。
- 第二階段新增安全情勢儀表板、國安與海域公開事件資料、統一事件模型及證據欄位、跨來源去重、逾期事件封存、歷史查詢與 CSV 匯出。
- 新增 `transparency.html` 資料來源／方法／證據制度／系統狀態說明頁，補足司法無罪推定與非官方平台聲明。
- 擴充司法院、檢察機關、海巡署公開搜尋；更新來源健康狀態與官方頁解析。
- 新增 Ubuntu 24.04 Playwright workflow；Chromium、Firefox、WebKit 的 4 種視窗尺寸共 12 組測試通過。
- 完整測試數據、資料筆數與限制見 `reports/v2.0_phase2_report.md`。尚未發布正式 `v2.0.0` 標籤。
- 第二階段程式已合併並部署至既有 GitHub Pages；部署資料 commit `3bba20445d75a31c4c921ac5d15d3c853beeaec0`，Pages run `47123744885` 成功。完整 2.0 尚未完成，未建立 `v2.0.0` 標籤。
