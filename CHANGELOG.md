# 更新紀錄

## Unreleased — 2026-12-03

- 將 RSS 與 Google News 搜尋來源整理到 `config/sources.json`。
- 為 RSS 來源加入有限重試與退避，並記錄成功、無新項目及失敗狀態。
- 新增來源健康狀態 JSON 與首頁來源狀態提示。
- 保護空更新及損壞 JSON，改用原子寫入，並按年月封存逾期新聞。
- 更新網站品牌文案與加入爬蟲單元測試。
- 本次增量版本部署至既有 GitHub Pages 網址；完整範圍與限制見 `reports/v2.0_upgrade_report.md`。
