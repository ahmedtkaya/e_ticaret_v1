// Admin panel yardimcilari: tehlikeli islemlerde onay.
(function () {
  "use strict";
  document.addEventListener("submit", function (ev) {
    const form = ev.target.closest("[data-confirm]");
    if (!form) return;
    const msg = form.getAttribute("data-confirm") || "Bu islemi onayliyor musunuz?";
    if (!window.confirm(msg)) {
      ev.preventDefault();
    }
  });
})();
