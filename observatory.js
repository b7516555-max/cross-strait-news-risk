(function () {
  "use strict";
  try { localStorage.removeItem("theme"); } catch (ignore) {}
  document.documentElement.removeAttribute("data-theme");
}());
