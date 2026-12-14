# Phase 5 RC 離線開發紀錄

更新日期：2026-12-05（台灣時間）

## Git 工作環境與範圍

- Repository：`b7516555-max/cross-strait-news-risk`；工作副本：`/tmp/cross-strait-news-risk-rc`。
- 原始 RC：`cdf44c33fef6596df12317baf521d9dc84cf018c`；本機已知 main：`6138f4f1234a0585ade2dc4040021c68b66c9f2f`。
- 備份分支 `backup/phase5-rc-before-offline-work` 指向同步前 RC。開發分支 `phase5/rc-offline-validation`。
- 離線保留歷史合併：`e2507b602e78094c8aa18f9cae7432cc0722e95b`。效能與測試提交：`2aa67ffd7ee1cd828bd5ab54d6bd7da20c66f8b7`。
- `git fetch origin --prune` 實際失敗：`fatal: unable to access 'https://github.com/b7516555-max/cross-strait-news-risk.git/': Could not resolve host: github.com`。因此此合併只涵蓋本機已知 main 快照，不宣稱已同步遠端最新 main，也沒有 Push 或修改 PR。
- 原始專案未修改；沒有直接修改 main、force push、部署或建立 tag。

## 合併與正式資料保護

- 合併前已檢查 RC 與 main 的差異；main 快照含 2026-12-04 的正式資料更新及產生頁面。
- 衝突不是全體採 ours/theirs：程式／模板保留 RC 邏輯；正式 JSON 採 main 快照；`index.html`、`sitemap.xml`、事件頁與觀測頁透過 RC 生成程式重建。
- 重建後 200 則新聞、82 筆事件、2 筆每日軍事紀錄、190 個事件頁均在工作樹；sitemap 共 211 個 URL 並涵蓋事件頁。所有比對均是本機快照檢查。
- 快照新聞更新時間 `2026-12-04T15:39:36Z`；來源資料檔 hash、筆數及抽樣候選已記錄於 `reports/data_quality_review.json`。

## 程式修改

- 首頁初次更新不再載入 archive index 與所有歷史月份；改為靠近／聚焦歷史搜尋或匯出時才載入，並合併共用請求。
- 歷史事件去重改用事件 ID 與安全化來源 URL 索引；新聞卡片、主題清單及事件卡片改以 `DocumentFragment` 批次插入。
- app.js 版本參數更新；Service Worker cache 名稱更新，啟用新版本時清除舊版站點快取。
- 新增 PWA Playwright 專項程式及 5 項本機離線資料／渲染回歸測試。

## 本機驗收結果

| 項目 | 實際結果 |
|---|---|
| Python 測試 | `python3 -m unittest discover -s tests -v`：49/49 通過（既有 44 + 新增 5） |
| 資料結構 | `python3 scripts/audit_data_quality.py --check`：23 個 dataset、646 筆結構紀錄通過；不含原文語意判斷 |
| JavaScript 語法 | `node --check app.js`、`service-worker.js`、`tests/browser/pwa.spec.js` 通過 |
| 差異格式 | `git diff --check` 通過（新增報告後再次檢查） |
| 本機資料一致性 | 82 個目前事件 ID 唯一；190 個永久事件頁均在 sitemap；政黨彙總相符；兩個軍事觀測期間不重複且越線值不超共機值 |
| 靜態安全／標記 | 掃描結果及限制見 `reports/security_accessibility_review.md`；沒有發現掃描範圍內問題 |
| Lighthouse | 未取得逐頁 Artifact 報告，沒有本輪分數或前後改善數字 |
| Playwright/PWA | 測試程式已新增，但瀏覽器與 server 未能啟動，狀態 NOT_TESTED |
| 原文語意抽樣 | 固定種子 268 筆，來源未連線，全部 NOT_TESTED，通過 0 |
| 最新國防部資料 | 未重新連線核對最新公告；僅驗證本機資料和既有解析測試 |

測試限制的實際錯誤：本機 HTTP server bind `PermissionError: [Errno 1] Operation not permitted`；Chromium MachPort rendezvous `Permission denied (1100)` 後 SIGTRAP；`npm ci --offline --ignore-scripts` 因 `ENOTCACHED` 缺少 `playwright-core@1.57.0`。Python 測試有一筆預期 404 測例輸出 `ResourceWarning`，49 項仍全部通過。

## 尚需網路或裝置

1. DNS 恢復後 fetch 最新 origin/main 與 origin/RC，檢查 main 自動資料更新，安全合併到候選並重生預渲染頁。
2. 下載並分析 Lighthouse run `47372084874`／Artifact `15858144761`，對手機與桌面主要頁面多次測量中位數；本輪尚無效能量化驗收。
3. 對固定樣本 268 筆取得公開原文並逐欄查核；逐筆保留 NOT_TESTED／通過／問題及更正紀錄。
4. 查核最新國防部公告、修正與自動更新流程。
5. 在可用瀏覽器環境執行既有 51 項 Playwright 與新增 PWA 測試；執行 axe、鍵盤、窄版／放大及 Accessibility Tree 檢查。
6. 依 `docs/PWA_DEVICE_ACCEPTANCE.md` 執行 iOS Safari、Android Chrome 實體驗收。
7. 遠端 Actions 驗證及 PR #6 狀態確認。所有阻斷門檻通過前，不合併、不部署、不建立 v2.0.0。

## 備份

可攜式 bundle 建立於 `/tmp/phase5-rc-offline.bundle`，包含本機 refs；需在系統清理 `/tmp` 前移至持久儲存位置。Bundle 驗證與 SHA-256 以最終交付訊息的實際執行結果為準。

離線成果文件提交後的最新本機 HEAD 請以 `git rev-parse HEAD` 讀取；最新候選程式提交為 `2aa67ffd7ee1cd828bd5ab54d6bd7da20c66f8b7`。

## 2026-12-05 遠端候選 CI 後續

- GitHub Connector 讀取 PR #6：head `d00f327c1855d048dd5fca52adfa12ce4631bd07`、base `6138f4f1234a0585ade2dc4040021c68b66c9f2f`，Draft 且未合併。
- Run `47391044570`：Python 49/49；Playwright 45 passed、14 failed、16 skipped；artifact `15871855571`。失敗原因與修復細節記於第五階段報告。
- 本機修復 commit `528cf06133fd788a7d47333cab17eae12dd4d68b` 修正延遲搜尋測試啟動、localStorage key 及離線即時 JSON 快取繞過。一般 push 仍因 GitHub DNS 解析失敗，故未出現在遠端 RC。
- Run `47391044666` Lighthouse 工作成功，artifact `15870571583`（SHA-256 `24fae540e7167eae861550327028b3da8e8fc544808a9214d57e6690e9994d51`）；Connector 雖提供臨時檔案參照，工作環境無法取回 ZIP 內容，逐頁分數保持未知。
- 268 筆來源原文語意檢查、axe/鍵盤人工檢查、實體裝置及軍事排程持續更新仍未完成。PR 維持 Draft，無合併、部署或版本標籤。

## 第三輪本機修復及回歸狀態（2026-12-05）

- 新修復提交 `ce4c726ec2529d910ee8bed552cf29738f3aca5d`；本機 50/50 Python 通過，JS 語法、workflow YAML 與 diff 格式檢查通過。Browser/PWA 沒有本機執行結果。
- 修復封存搜尋載入狀態、失敗重試、CSV 完整資料保護；加入真實操作流程測試。PWA 測試採正式儲存 key，移除會掩蓋 Service Worker cache 設定的測試端 `no-store`，涵蓋離線標示、最後已知軍事日期與網路恢復更新；原 16 個 Firefox/WebKit skips 已移除，等待遠端三引擎驗收。
- Lighthouse 工作流程已加入 Job Summary 逐頁類別分數及 FCP/LCP/TBT/CLS；本機只驗證 YAML 與摘要程式可解析合成報告，未產生實際 Lighthouse 數據。
- 目前 GitHub PR head 仍為 `d00f327c1855d048dd5fca52adfa12ce4631bd07`；本機 `git fetch origin --prune` 因 `Could not resolve host: github.com` 失敗。修復未推送，無新 Actions run。PR #6 維持 Draft。

## 第四輪遠端驗收與本機回歸修正（2026-12-06）

- GitHub Connector 確認 PR #6 的 head 為 `2e9e6e8b19bf79bb6a07dcff764441106406caa3`，base/main 為 `0541a3e75233a4930038bc25b473cfb53a1743a2`；PR仍 open、Draft、mergeable、merged=false。CI 實際測試合併提交 `3a12932864f98d1c337dc76ea82ebc4bbccd90dd`。
- Python 50/50 通過。Playwright run `47555338036`：78 passed、3 failed、0 skipped；Artifact `15947797000`，SHA-256 `63d72d29d98c0a4d15a7781f6e5f731a5e668407cde9e41f64d921c82d15614a`。Firefox搜尋錯誤訊息競態及兩個WebKit離線fetch rejection失敗已定位；本機已作最小修正，仍待推送與重跑。
- Lighthouse run `47555338035`：Artifact `15948365085`，SHA-256 `282bb66e1f4caf63ff188b66f5ae111cce099af0fab68f4bc7297fb9bc8c2cda`。八頁、手機／桌面每組各一次；結果、基準比較及超標頁見第五階段報告。多頁Performance、TBT、CLS未達目標，不以 workflow success 代替效能通過。
- 2026-12-06 查閱國防部 115.12.05 官方公告 https://www.mnd.gov.tw/news/plaact/88398：觀測期間2026-12-04 06:00至12-05 06:00，23架共機、18架逾中線／相關空域、9艘共艦、1艘公務船；與資料列相符。單日來源對照通過；程式化排程及自動更新仍未驗證。
- 固定原文抽樣清單268筆目前8 PASS、7 PARTIALLY_REVIEWED、253 NOT_TESTED；AI輔助來源比對，非人工專家審查。
- 本機新增搜尋狀態競態修正、WebKit離線拒絕處理、skip link及axe-core WCAG測試。Python 50/50、三個 JS 檔案語法檢查及 `git diff --check` 通過；axe／Playwright 尚未對這些本機修改執行。
- iOS Safari與Android Chrome實體驗收未做。PR仍 Draft，未合併、未部署、未建立v2.0.0。


## 第四輪遠端驗收延續（2026-12-06）

- GitHub Connector：PR #6 head `2ec35913ec6fb39003a1c28e1bb465f91f6c7355`、base `0541a3e75233a4930038bc25b473cfb53a1743a2`，Draft、mergeable、未合併。
- Run `47557369624` / Job `145790589740` / Artifact `15948198773`：Python 50/50；Playwright 81通過、6失敗、0略過。trace 定位首頁重複 id 導致主要內容選擇器失敗。修正已在本機工作樹，未提交或由 CI 驗收。
- Run `47557369598` / Job `145790589024` / Artifact `15947794268`：Lighthouse八頁手機／桌面16份JSON已解析。首頁手機69／TBT1540ms，軍事74／1200ms，國安74／1270ms；多頁CLS>0.1。完整數值見 `reports/v2.0_phase5_report.md`。
- 追加2筆固定樣本來源核對：共10 PASS、7部分核對、251未測；修正海巡事件日期並保留永久ID與網址。
- 本機工作樹還含首頁 id 修正、海巡資料更正及報告更新。最新測試仍對應遠端候選2ec，不能視為本地尚未提交修改的通過證據。
