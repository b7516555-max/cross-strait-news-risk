/* 理念贊助與原生合作廣告設定（單一設定檔）
   未來填入連結時，只需編輯本檔下方常數，不必改其他檔案。 */
(function () {
  "use strict";
  /* 主贊助頁（Ko-fi，免註冊／海外卡） */
  var SUPPORT_URL = "https://ko-fi.com/taiwansecuritywatch";
  /* PayPal 商業帳戶直接付款連結 */
  var PAYPAL_SUPPORT_URL = "https://www.paypal.com/ncp/payment/YH9Y65X8U8HZU";
  /* 定期定額贊助連結，未填留空字串 */
  var MONTHLY_SUPPORT_URL = "";
  /* 廣告與合作洽詢信箱 */
  var AD_INQUIRY_URL = "mailto:taiwansecuritywatch@gmail.com?subject=紅色滲透資訊網｜廣告與合作洽詢";
  /* 原生合作廣告版位：enabled 改 true 才會顯示；placement 可填
     "home-data"（首頁數據區下方）或 "topic-bottom"（專頁／週報底部）。
     圖片建議橫幅或 300x250 方形；連結強制加上贊助標籤與 sponsored 屬性。 */
  var SPONSOR_SLOTS = [
    { enabled: false, placement: "home-data", image: "", title: "", text: "", url: "" },
    { enabled: false, placement: "topic-bottom", image: "", title: "", text: "", url: "" }
  ];

  function esc(v) {
    return String(v == null ? "" : v).replace(/[&<>"']/g, function (c) {
      return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c];
    });
  }

  /* 支持頁贊助卡：有連結才啟用按鈕，未填顯示建置中提示（無死連結） */
  var links = { single: SUPPORT_URL, paypal: PAYPAL_SUPPORT_URL, monthly: MONTHLY_SUPPORT_URL, inquiry: AD_INQUIRY_URL };
  document.querySelectorAll("[data-support-link]").forEach(function (el) {
    var url = links[el.getAttribute("data-support-link")];
    if (url) {
      el.setAttribute("href", url);
      if (url.indexOf("mailto:") !== 0) {
        el.setAttribute("target", "_blank");
        el.setAttribute("rel", "noopener noreferrer");
      }
      el.classList.remove("is-pending");
    } else {
      el.removeAttribute("href");
      el.classList.add("is-pending");
      el.setAttribute("aria-disabled", "true");
      var note = el.parentElement && el.parentElement.querySelector(".support-note");
      if (note) note.hidden = false;
    }
  });

  /* 原生廣告容器：只有 enabled 的版位才渲染，未啟用不留空框 */
  document.querySelectorAll("[data-sponsor-slot]").forEach(function (box) {
    var slot = SPONSOR_SLOTS.filter(function (s) {
      return s.enabled && s.placement === box.getAttribute("data-sponsor-slot") && s.url && s.title;
    })[0];
    if (!slot) { box.remove(); return; }
    box.innerHTML =
      '<aside class="sponsor-card" aria-label="贊助／合作推廣">' +
      '<span class="sponsor-label">贊助／合作推廣</span>' +
      '<a href="' + esc(slot.url) + '" target="_blank" rel="sponsored noopener noreferrer">' +
      (slot.image ? '<img src="' + esc(slot.image) + '" alt="" loading="lazy">' : "") +
      "<span><h3>" + esc(slot.title) + "</h3>" +
      (slot.text ? "<p>" + esc(slot.text) + "</p>" : "") +
      "</span></a></aside>";
  });
})();
