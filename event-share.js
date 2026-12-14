(function () {
  "use strict";
  function init() {
    var button = document.querySelector("[data-show-qr]");
    var container = document.getElementById("event-qr");
    if (!button || !container) return;
    button.addEventListener("click", function () {
      var visible = button.getAttribute("aria-expanded") === "true";
      if (visible) {
        container.hidden = true;
        button.setAttribute("aria-expanded", "false");
        button.textContent = "顯示 QR Code";
        return;
      }
      if (!container.firstChild) {
        if (typeof window.QRCode !== "function") {
          container.textContent = "QR Code 工具尚未載入，請使用「複製永久網址」。";
        } else {
          new window.QRCode(container, {
            text: window.location.href,
            width: 220,
            height: 220,
            correctLevel: window.QRCode.CorrectLevel.M
          });
        }
      }
      container.hidden = false;
      button.setAttribute("aria-expanded", "true");
      button.textContent = "隱藏 QR Code";
    });
  }
  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", init);
  else init();
}());
