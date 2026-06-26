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

  // Aktif/pasif toggle: degisince icinde bulundugu formu gonder (Bolum 7 CSRF formda).
  document.addEventListener("change", function (ev) {
    const input = ev.target.closest("[data-autosubmit]");
    if (!input || !input.form) return;
    if (typeof input.form.requestSubmit === "function") {
      input.form.requestSubmit();
    } else {
      input.form.submit();
    }
  });
})();
