(function () {
  "use strict";

  var themeButton = document.getElementById("theme");
  var savedTheme = "";
  try { savedTheme = localStorage.getItem("theme") || ""; } catch (ignore) {}
  if (savedTheme === "dark" || savedTheme === "light") {
    document.documentElement.setAttribute("data-theme", savedTheme);
  }
  themeButton.addEventListener("click", function () {
    var next = document.documentElement.getAttribute("data-theme") === "dark" ? "light" : "dark";
    document.documentElement.setAttribute("data-theme", next);
    try { localStorage.setItem("theme", next); } catch (ignore) {}
  });

  function load(path) {
    return fetch(path + "?_t=" + Date.now(), { cache: "no-store" }).then(function (response) {
      if (!response.ok) throw new Error(path + " " + response.status);
      return response.json();
    });
  }
  function value(text) { return text == null || text === "" ? "未提供" : String(text); }
  function healthLabel(status) {
    return {
      success: "連線與解析成功", no_new_items: "本次無新資料", connection_failed: "連線失敗",
      parse_failed: "資料解析失敗", service_stopped: "來源服務異常", records_rejected: "資料未通過收錄條件",
      publisher_domain_mismatch: "發布者網域不符", robots_disallow: "端點 robots 限制"
    }[status] || "資料尚待取得";
  }

  Promise.all([
    load("config/sources.json"),
    load("data/source_health.json"),
    load("data/source_audit.json").catch(function () { return null; }),
    load("data/event_classification_review.json").catch(function () { return { data: [] }; })
  ]).then(function (values) {
    var config = values[0], health = values[1], audit = values[2], review = values[3];
    var byUrl = {}, auditById = {};
    (health.data || []).forEach(function (item) { byUrl[item.url] = item; });
    if (audit) (audit.data || []).forEach(function (item) { auditById[item.source_id] = item; });
    var list = document.getElementById("source-list");
    list.textContent = "";
    (config.sources || []).filter(function (source) { return source.enabled !== false; }).forEach(function (source) {
      var item = byUrl[source.url] || {}, auditItem = auditById[source.id] || {};
      var row = document.createElement("div"); row.className = "source-row";
      var link = document.createElement("a"); link.href = source.url; link.target = "_blank"; link.rel = "noopener noreferrer";
      link.textContent = source.name + "｜" + (source.is_primary_source ? "官方直接來源" : "新聞／搜尋來源");
      var state = document.createElement("span"); state.className = "status-pill"; state.textContent = healthLabel(item.status);
      var detail = document.createElement("small");
      detail.textContent = "類型：" + value(item.source_type || source.source_type || source.type) +
        "｜預期發布網域：" + value(item.expected_domain || source.expected_domain) +
        "｜最近檢查：" + value(item.last_checked_at) +
        "｜最近成功：" + value(item.last_success_at) +
        "｜擷取／收錄／排除：" + [item.records_fetched || 0, item.records_accepted || 0, item.records_rejected || 0].join(" / ") +
        (item.rejection_reason ? "｜排除原因：" + item.rejection_reason : "") +
        (source.coverage_notes ? "｜涵蓋限制：" + source.coverage_notes : "") +
        (auditItem.status ? "｜網域抽查：" + healthLabel(auditItem.status) : "");
      row.appendChild(link); row.appendChild(state); row.appendChild(detail); list.appendChild(row);
    });
    var summary = health.summary || {};
    document.getElementById("health-summary").textContent = "來源檢查 " + (summary.checked || 0) + " 個｜成功 " + (summary.success || 0) +
      "｜本次無新資料 " + (summary.no_new_items || 0) + "｜連線失敗 " + (summary.connection_failed || 0) +
      "｜解析失敗 " + (summary.parse_failed || 0) + "｜來源服務異常 " + (summary.service_stopped || 0);
    document.getElementById("health-updated").textContent = "最近檢查時間：" + value(health.updated_at);
    var auditBox = document.getElementById("audit-summary");
    if (audit && audit.summary) {
      var statuses = audit.summary.statuses || {};
      auditBox.textContent = "最近來源網域抽查 " + audit.summary.checked + " 個設定來源｜成功 " + (statuses.success || 0) +
        "｜無新資料 " + (statuses.no_new_items || 0) + "｜連線失敗 " + (statuses.connection_failed || 0) +
        "｜資料拒收 " + (statuses.records_rejected || 0) + "｜發布者網域不符 " + (statuses.publisher_domain_mismatch || 0) +
        "｜端點 robots 限制 " + (statuses.robots_disallow || 0) + "｜重複端點 " + audit.summary.duplicate_endpoints +
        "。抽查時間 " + value(audit.updated_at) + "。此為抽樣檢查，不代表來源完整或條款授權。";
    } else auditBox.textContent = "來源網域與發布者抽查尚未取得；此狀態與每日來源連線健康度分開記錄。";
    document.getElementById("classification-review-count").textContent = (review.data || []).length;
  }).catch(function () {
    document.getElementById("source-list").textContent = "來源設定或健康狀態目前無法取得；請稍後重試。";
    document.getElementById("health-summary").textContent = "系統狀態資料尚未取得。";
    document.getElementById("classification-review-count").textContent = "尚未取得";
  });
}());
