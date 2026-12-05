# 安全與無障礙離線檢查

檢查日期：2026-12-05。檢查對象為本機離線驗收工作樹；未部署至正式站。

## 檢查方法與結果

- 掃描專案文字檔中的私鑰區塊、GitHub token 樣式與 AWS access key 樣式：0 個符合項目。此掃描不能取代 Git 歷史與 GitHub Secrets 的遠端稽核。
- 靜態搜尋 `innerHTML`、`insertAdjacentHTML`、`outerHTML`、`document.write`、`eval`：只找到 `app.js` 一處 `innerHTML`，內容是固定字串「目前沒有可確認的最新統計」，未插入外部資料。
- 外部事件與來源內容由頁面生成器 HTML escape；前端資料卡使用 `textContent`／DOM API。`safeUrl` 僅接受 HTTP(S) URL；CSV 匯出會對 `= + - @` 等公式起始欄位加前置單引號。
- 全站靜態 HTML 掃描：未發現缺少 `alt` 屬性的圖片、未標記的 input/select/textarea，或缺少 `noopener`／`noreferrer` 的 `target="_blank"` 連結。這是標記結構檢查，不代表鍵盤或螢幕閱讀器使用體驗已通過。
- HTML 未發現指向外部網域的 `<script src>`；QR Code 使用本機 `assets/qrcode.min.js`，MIT 授權文字保存在 `assets/QR_CODE_LICENSE.txt`。
- `service-worker.js` 不快取新聞、事件、來源健康與每日軍事即時 JSON；離線請求回 503 並明示未知值不等於零。教育頁與題庫列入靜態 shell cache。本輪更新快取名稱為 `tw-resilience-v2.0-rc1`，讓啟用時清理舊版 `tw-resilience-*` 快取。
- `localStorage` 用於外觀偏好與家庭準備清單勾選狀態；目前未見姓名、地址或健康資料寫入這些 key。
- Actions 中 `update-news.yml`、`backfill-military.yml`、`source-audit.yml`、`quality-audit.yml` 宣告 `contents: write` 供自動更新提交使用；Lighthouse workflow 為 `contents: read`。本輪未能查核 GitHub Repository 的實際 Secrets、Rulesets、Branch protection 或部署設定。

## 無障礙檢查範圍

- 靜態檢查確認頁面有語言標記、主要導覽標籤、圖片替代文字與表單標籤候選；互動程式使用按鈕與輸入元件提供原生鍵盤操作。
- Python 44 項既有測試與 5 項 Phase 5 離線測試通過；`node --check app.js` 通過。
- 本機 Playwright 瀏覽器程序無法啟動（Chromium 回報 macOS MachPortRendezvous `Permission denied`），本機 HTTP 測試伺服器也無法綁定（`PermissionError: [Errno 1] Operation not permitted`）。因此本輪沒有執行 axe-core、Accessibility Tree、實際鍵盤流程、焦點可見性、320px／200% 放大、深色模式對比測量或 reduced-motion 實測。
- 未使用螢幕閱讀器或實體輔助科技；沒有宣稱 WCAG 2.2 AA 全面合規。

## 狀態

離線靜態安全與標記檢查：完成，未發現上述掃描類型的問題。互動式安全、第三方執行期、遠端 GitHub 設定及完整無障礙稽核：`NOT_TESTED`，仍是發布阻斷項目。

## 遠端驗收補記（2026-12-05）

候選 SHA `d00f327c1855d048dd5fca52adfa12ce4631bd07` 的跨瀏覽器 run `47391044570` 中，Playwright 45 passed、14 failed、16 skipped。失敗與延遲載入觸發、測試 localStorage key 及離線 HTTP cache 行為相關；修復提交 `528cf06133fd788a7d47333cab17eae12dd4d68b` 僅存在本機，未推送、未重跑。因此 axe 與互動式無障礙仍 `NOT_TESTED`。Lighthouse run `47391044666` 雖成功上傳 Artifact `15870571583`，目前未能解析報告，無法引用其 Accessibility 分數。

## 第三輪補記（2026-12-05）

本機候選 `ce4c726ec2529d910ee8bed552cf29738f3aca5d` 移除 PWA 測試僅跑 Chromium 的檔案層級 skip，因 8 個測項驗證的 Service Worker、Cache API、localStorage 與離線功能並非瀏覽器專屬；待 Chromium、Firefox、WebKit runner 實測。加入離線首頁最後有效日期與「可能過期」警示檢查。axe、鍵盤、焦點、深色對比、窄版／放大及實體輔助科技檢查仍未執行。

## 第四輪遠端結果與本機修正（2026-12-06）

### 遠端 Lighthouse 與瀏覽器結果

候選 `2e9e6e8b19bf79bb6a07dcff764441106406caa3` 的 Lighthouse run `47555338035` / Artifact `15948365085`（SHA-256 `282bb66e1f4caf63ff188b66f5ae111cce099af0fab68f4bc7297fb9bc8c2cda`）中，16份報告的 Lighthouse Accessibility 為100；這只代表 Lighthouse 自動檢查結果，不能代表 WCAG 全面合規。Browser run `47555338036` / Artifact `15947797000` 實際 78通過、3失敗、0略過，且尚未含本節後新增的 axe 測試。

失敗追蹤顯示 Firefox 封存載入 error 提示遭後續結果數文字覆蓋；本機修正為篩選時保留 error 狀態，成功載入時先轉為 loaded 再更新結果數。兩個 WebKit離線資料案例中 `fetch()` 因離線拋出 `TypeError: Load failed`；測試現在捕捉拒絕並另外確認離線／資料過期提示。新修正均未在遠端候選執行，尚不能標為通過。

### 無障礙修正與新增測試

靜態頁及事件頁生成模板新增「跳至主要內容」連結、可聚焦 main 目標及 focus 可見樣式；永久事件頁使用生成器重建，保留原事件 URL。新增 `@axe-core/playwright` 4.14.1 開發依賴（npm audit：0 vulnerabilities）及 Playwright 測試，掃描首頁、軍事／國安／海域／搜尋區、永久事件頁、安全指南、媒體識讀、家庭清單、赴中安全資訊、透明度頁的 WCAG 2.0/2.1/2.2 A/AA 規則，並測淺色／深色模式；另以鍵盤測試 skip link 焦點及 main 焦點轉移。

上述 axe 與鍵盤測試尚未於 Ubuntu runner 執行。色彩對比、200%縮放、實體輔助科技及螢幕閱讀器尚未完成；窄版先前只有教育頁320px Playwright測試，且目前新候選尚未重跑。不可宣稱 WCAG 2.2 AA 全面合規。

### 安全變更範圍

本機第四輪只新增 skip-link 樣式、離線／錯誤狀態更新及測試依賴，未引入前端 CDN 或第三方執行期 script；axe 套件只用於開發測試。新增程式尚需在 push 後重新跑靜態與執行期安全檢查。前述舊版靜態檢查結果只適用其檢查時的提交，不作為本輪候選安全 PASS。

實體裝置：iOS Safari、Android Chrome均未實際操作，清單維持未勾選。尚未完成事項及目前發布阻斷狀態記於 `reports/v2.0_release_gate.json`。


## 第四輪遠端 axe／鍵盤結果（2026-12-06）

Run `47557369624`、Artifact `15948198773` 對候選 `2ec35913ec6fb39003a1c28e1bb465f91f6c7355` 執行 axe 及 skip-link 鍵盤測試，總計81通過、6失敗、0略過。6個失敗分布於 Chromium、Firefox、WebKit，原因一致：首頁 `<main>` 重複設定 `id="top"` 與 `id="main-content"`，HTML DOM 未提供測試所需的 `main#main-content`。已把 `top` 錨點移至 header，main 保留唯一 `main-content` id；待下一候選 Actions 重跑。這是可重現的標記缺陷修正，不是放寬斷言。

本次 Lighthouse run `47557369598` / Artifact `15947794268` 的 Accessibility 為99–100，仍不代表 WCAG 2.2 AA全面合規。色彩對比、焦點與真實讀屏器的人工檢查、實體 iOS／Android操作均未完成。
