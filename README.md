# 紅色滲透資訊網｜台灣安全與中國影響力觀測平台

**正式網站：https://b7516555-max.github.io/cross-strait-news-risk/**

> 危邦不入，亂邦不居｜沒有統一，只有侵略

台灣國家安全與社會韌性觀測平台（Taiwan Security & Resilience Observatory）：彙整共機與共艦擾台每日紀錄、台灣政黨與政治人物公開對中接觸統計、赴中風險與行前查核指南、每週台海安全週報與事實查核公開資訊，每筆附原始來源供查證。無中資、免費開放。

- 共機動態專頁：https://b7516555-max.github.io/cross-strait-news-risk/pla-activity/
- 政黨接觸統計：https://b7516555-max.github.io/cross-strait-news-risk/politician-contacts/
- 赴中風險查核：https://b7516555-max.github.io/cross-strait-news-risk/pretrip-risk/
- 每週週報：https://b7516555-max.github.io/cross-strait-news-risk/weekly/
- RSS 訂閱：https://b7516555-max.github.io/cross-strait-news-risk/feed.xml
- 支持平台：https://ko-fi.com/taiwansecuritywatch
- 廣告與合作洽詢：taiwansecuritywatch@gmail.com

GitHub Pages 靜態前端，搭配 GitHub Actions 每五分鐘更新公開資訊 RSS、JSON 資料、首頁預渲染內容及 sitemap。

本平台以公開資料、來源可追溯及同一事件盡量去重為原則。警覺不等於恐慌，公開交流不等於滲透，政黨立場不等於國安風險；新聞分類與統計只供查證參考，不用來判定個人或組織違法與否。

## 專案結構

- `index.html`：同時作為手動維護的頁面骨架與爬蟲輸出檔；`scripts/fetch_all.py` 依 HTML 標記更新預渲染內容，不改寫其他區塊。包含 SEO Meta、Open Graph、FAQ、Checklist 與 JSON-LD。
- `style.css`、`app.js`：響應式頁面、深色模式、搜尋/分類、政黨統計、去重摘要、18 則分頁、行前檢查清單與每週摘要互動。
- `assets/`：本地新聞縮圖、1200×630 社群預覽 SVG 與瀏覽器 favicon。
- `scripts/fetch_all.py`：RSS/XML 解析、分類、30 日去重保留、摘要/縮圖擷取、專區統計與 HTML 預渲染。
- `config/sources.json`：目前爬蟲採用的 RSS 及 Google News 查詢清單；每筆包含啟用狀態、用途分類、逾時與備援註記。
- `data/news.json`：主要新聞資料。
- `data/pla_activity.json`：通過每日活動條件的共機／共艦動態新聞索引；不作為每日統計來源。
- `data/military_daily.json`：依國防部觀測起訖期間去重的每日統計，分列共機、越線／相關空域、共艦及公務船；未知值維持 null。
- `data/data_quality.json`：每週資料結構檢查結果；結構通過不代表來源文章語意已人工查核。
- `scripts/audit_data_quality.py`：唯讀結構、欄位、日期、URL 及資料集識別鍵稽核。
- `docs/MAINTENANCE.md`：來源管理、每日軍事資料口徑、資料更正、Actions、PWA 與回復操作。
- `data/politicians_visit.json`：政治人物赴中公開接觸新聞與政黨標籤。
- `data/cyber_cognitive.json`：資安攻擊與認知作戰報導。
- `data/party_contact.json`：30 日內按政黨統計的去重報導數與各黨最新五則明細。
- `data/source_health.json`：每次排程的來源檢查時間、成功/失敗狀態、筆數及錯誤類型；單一來源失敗不會阻斷其餘來源。
- `data/source_audit.json`：來源網域、RSS/XML 解析、搜尋結果發布者、robots 端點及拒收數抽查；每週排程與手動工作流程更新。條款授權仍須依來源政策人工確認。
- `data/events.json`：統一事件資料；國安、海域、軍事、經濟、交流、資安與查核分類依事件資料及原始來源收錄。
- `data/national_security.json`、`data/maritime.json`：可驗證的公開案件／海域事件登錄，保存司法狀態或歸因狀態。現有歷史筆數有限，不代表事件總量。
- `data/pla_history.json`：國防部公開報告的月資料及獨立期間累計數據；月份缺漏不補零，艦艇月平均不得解讀為艘次或與飛機架次合併。
- `data/economy.json`、`data/legal_warfare.json`、`data/international.json`、`data/exchange_events.json`：經濟措施、法律文件、國際公開立場與公開交流活動資料。
- `data/cybersecurity.json`、`data/information_operations.json`：嚴格依事件證據分流；一般假訊息不等於資訊操弄，資安事件不在缺少證據時歸因。
- `data/event_classification_review.json`：舊資料重新分類與退出事件統計的理由；原新聞及事件永久網址保留。
- `events/{event-id}/index.html`、`reports/{daily,weekly,monthly}/`：永久事件詳情與確定性摘要頁。
- `data/archive/YYYY/MM/news.json`：首頁 30 日視窗以外的新聞按月份封存，避免每次更新直接丟棄既有紀錄。
- `robots.txt`、`sitemap.xml`：搜尋引擎索引設定。

首頁新聞區每次預設顯示 18 則，可逐批載入更多；同週摘要及時間線會以標題相似度合併同事件報導。`index.html` 的 `GENERATED_SECTIONS`、`WEEKLY_*`、`TIMELINE`、`PLA_*`、`PARTY_*`、`FRESHNESS` 標記是排程預渲染界線，請保留標記並在此檔與 Python 生成腳本同步調整。

觀測專區與摘要由 scripts/build_observatory.py 靜態產生；教育頁以版本控制中的靜態 HTML 與 JSON 提供。每日軍事數據優先讀取國防部空域日報；月份／年度資料維持獨立口徑。軍事歷史資料有限，首頁按已核對觀測日呈現，缺漏不補零。發布狀態與限制請見 reports/v2.0_phase5_report.md。

## 全民安全教育與社會韌性（v2.0 Beta 2）

- `resilience.html`、`data/resilience.json`：引用國防部全民防衛動員署、內政部消防署、我的E政府與資通安全署公開資料；檢查日期記錄於資料檔。
- `preparedness.html`：家庭清單只存於瀏覽器 localStorage，可列印及匯出文字；不傳送姓名、地址或健康資料。
- `literacy.html`、`data/literacy_questions.json`：30 題附解析及來源，不測量政治立場或忠誠度。
- `verify.html`：輸入留在本頁記憶體；使用者點擊後才開啟外部搜尋，不自動上傳或判定真假。
- `travel-safety.html`：官方旅遊警示快照附查核日期並連回陸委會；現況以主管機關即時公告為準。
- `topics.html`、`knowledge.html`：安全知識及既有官方案件、海域、軍事與政策資料入口。
- `manifest.webmanifest`、`service-worker.js`：教育資料可離線使用；動態觀測不快取，離線時顯示過期提醒。
- 永久事件頁提供分享、複製、列印及 QR 服務入口；QR 服務只在使用者點擊後取得公開事件網址。

## 資料來源與解讀

腳本訂閱中央社、公視新聞網、自由時報 RSS、中央社官方 YouTube RSS，以及 Google News 的繁體中文搜尋 RSS。搜尋 RSS 項目保留連回原始來源的網址。各 RSS 來源使用有限重試並行抓取，錯誤狀態寫入 `source_health.json`；單一來源錯誤會記錄後繼續。空更新或資料格式錯誤不會覆蓋既有有效資料。首頁保留發布日期在 30 天內的去重項目，最多 200 則，逾期項目會依年月封存。

各政黨數字是已收錄公開報導的篇數，不是對接觸事件總量的完整調查。共機架次僅從 RSS 標題/摘要中可見的數字擷取；沒有明確數字會顯示「未提供」，不推定為零。自動標籤可能有誤，請查看原始報導及官方公告。爬蟲搜尋詞同時保留「赴中」和媒體常見的「赴陸」。

## Search Console

網站根目錄的 `robots.txt` 已指向 `sitemap.xml`。Google Search Console 驗證時，將 Google 提供的 `google-site-verification` meta 標籤貼到 `index.html` 中 Google Search Console 驗證註解的位置，再提交站點地圖：`https://b7516555-max.github.io/cross-strait-news-risk/sitemap.xml`。

## 排程

GitHub Actions 使用 `*/5 * * * *` 排程與 concurrency group 避免重疊，並透過 `workflow_dispatch` 支援手動執行。請在 GitHub repository 的 **Settings → Pages** 設定來源為 `main` branch 的根目錄。GitHub 排程可能因平台負載延遲，五分鐘是設定頻率，不保證每次精確於整點間隔啟動。
