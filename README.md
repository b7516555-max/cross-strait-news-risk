# 赴中風險與兩岸資訊彙整平台

GitHub Pages 靜態前端，搭配 GitHub Actions 每五分鐘更新公開資訊 RSS、JSON 資料、首頁預渲染內容及 sitemap。

## 專案結構

- `index.html`：SEO Meta、Open Graph、FAQ、CollectionPage/FAQPage JSON-LD 注入點與預渲染新聞容器。
- `style.css`、`app.js`：響應式頁面、深色模式、搜尋/分類、政黨統計互動。
- `scripts/fetch_all.py`：RSS/XML 解析、分類、30 日去重保留、摘要/縮圖擷取、專區統計與 HTML 預渲染。
- `data/news.json`：主要新聞資料。
- `data/pla_activity.json`：共機動態與公告文字中的數字及區域標籤。
- `data/politicians_visit.json`：政治人物赴中公開接觸新聞與政黨標籤。
- `data/cyber_cognitive.json`：資安攻擊與認知作戰報導。
- `data/party_contact.json`：30 日內按政黨統計的去重報導數與各黨最新五則明細。
- `robots.txt`、`sitemap.xml`：搜尋引擎索引設定。

## 資料來源與解讀

腳本訂閱中央社、公視新聞網、自由時報 RSS、中央社官方 YouTube RSS，以及 Google News 的繁體中文搜尋 RSS。搜尋 RSS 項目保留連回原始來源的網址。單一來源錯誤會記錄後繼續；全部來源失敗或沒有新項目時，不以空資料覆寫歷史資料。保留發布日期在 30 天內的去重項目，最多 200 則。

各政黨數字是已收錄公開報導的篇數，不是對接觸事件總量的完整調查。共機架次僅從 RSS 標題/摘要中可見的數字擷取；沒有明確數字會顯示「未提供」，不推定為零。自動標籤可能有誤，請查看原始報導及官方公告。爬蟲搜尋詞同時保留「赴中」和媒體常見的「赴陸」。

## Search Console

網站根目錄的 `robots.txt` 已指向 `sitemap.xml`。Google Search Console 驗證時，將 Google 提供的 `google-site-verification` meta 標籤貼到 `index.html` 的 `<!-- GOOGLE_SITE_VERIFICATION_PLACEHOLDER -->` 下方，再提交站點地圖：`https://b7516555-max.github.io/cross-strait-news-risk/sitemap.xml`。

## 排程

GitHub Actions 使用 `*/5 * * * *` 排程與 concurrency group 避免重疊，並透過 `workflow_dispatch` 支援手動執行。請在 GitHub repository 的 **Settings → Pages** 設定來源為 `main` branch 的根目錄。GitHub 排程可能因平台負載延遲，五分鐘是設定頻率，不保證每次精確於整點間隔啟動。


## 民眾使用與分享

首頁提供赴中行前檢查、官方登錄入口、近 7 日公開資訊摘要、事件脈絡索引，以及資料來源與統計方式說明。摘要可用裝置原生分享功能傳送；不支援原生分享時可複製文字。事件索引只列出符合關鍵字的近期公開報導，不代表完整事件清單或官方認定。

資料錯誤或失效連結可透過 GitHub Issues 的「資料更正與連結回報」表單提出，請附原始網址及具體問題。公開分享時請保留來源連結、發布日期與本站收錄範圍說明；勿把報導件數描述為實際事件總量。
