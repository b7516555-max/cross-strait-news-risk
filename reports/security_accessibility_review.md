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
