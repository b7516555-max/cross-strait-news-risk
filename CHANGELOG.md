# 更新紀錄

## Unreleased — Phase 5 Release Candidate (2026-12-04)

- 修復軍事每日數值語序解析，獨立建立 military_daily.json，依國防部觀測期間去重並分列共機、共艦、公務船及越線數。
- 首頁與趨勢圖改讀每日正式觀測資料；未知值不補零，月／年度資料維持原統計口徑。
- 新增每週 JSON 資料品質結構稽核、維護手冊、Search Console 提交清單與 Phase 5 品質抽樣紀錄。
- 事件 QR Code 改為本機產生，加入 qrcodejs MIT 授權聲明，不再將事件 URL 傳至 QR 外部服務。
- 新增 Lighthouse 手機／桌面 GitHub Actions workflow；正式發布仍待 Ubuntu Playwright、Lighthouse 與其他 RC 門檻完成。

## Unreleased — 2026-12-04

- 新增全民安全指南、家庭本機準備清單、30 題附來源媒體識讀測驗、資訊查證指南及赴中官方警示入口。
- 新增安全知識專題、事件分享／複製／列印／QR 入口與教育頁 PWA 離線快取；即時觀測資料不快取並提供離線提示。
- 精簡主要導覽，新增資料分類回歸、題庫與清單驗證及跨瀏覽器測試。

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
- 第三階段 Beta 分支新增經濟安全、法律與國際地位、數位安全、民間交流、國際台海情勢、事件知識與每日／週／月摘要頁；依統一事件模型建立永久事件網址及更正紀錄。
- 新增國防部官方月資料歷史工具與來源網域／RSS 品質抽查；軍事月資料目前涵蓋 2023-09 至 2025-08 的 24 個月，缺漏期間維持缺漏，不填零。
- 來源稽核修正 Google News robots 誤判、調查局網域與中央社來源 ID 混淆；事件分類規則排除查核列表頁及缺乏技術事件證據的政治／假訊息評論。
- 第三階段 Beta 已經 PR #2 合併至 `main`（merge commit `1b160b26ac044186f373d1a9127b0f157cc68022`）；PR Ubuntu 驗收 27 項 Python 與 36 項 Playwright 測試通過（run `47143708970`）。GitHub Pages 隨 `main` 更新；正式站 HTTP 驗證及合併後 Playwright runner 完成仍待確認。國安案件與海域歷史資料仍有限；未建立正式 `v2.0.0` 標籤。
