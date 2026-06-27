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

  // Gorsel surukle-birak alanlari (partials/dropzone.html). Seffaf kaplama input
  // tikla/birak'i dogal olarak yakalar; burada yalnizca surukleme vurgusu + onizleme.
  function initDropzones() {
    document.querySelectorAll("[data-drop]").forEach(function (zone) {
      if (zone.dataset.dropReady) return;
      zone.dataset.dropReady = "1";
      const input = zone.querySelector(".adash-drop-input");
      const previews = zone.querySelector("[data-drop-previews]");
      if (!input) return;

      ["dragenter", "dragover"].forEach(function (e) {
        zone.addEventListener(e, function (ev) {
          ev.preventDefault();
          if (ev.dataTransfer) ev.dataTransfer.dropEffect = "copy";
          zone.classList.add("is-dragover");
        });
      });
      ["dragleave", "dragend"].forEach(function (e) {
        zone.addEventListener(e, function (ev) {
          if (e === "dragleave" && zone.contains(ev.relatedTarget)) return;
          zone.classList.remove("is-dragover");
        });
      });

      // Birakilan dosyayi elle input'a ata; aksi halde tarayici gorseli yeni
      // sekmede acar (varsayilan davranis). multiple degilse yalnizca ilk dosya.
      zone.addEventListener("drop", function (ev) {
        ev.preventDefault();
        zone.classList.remove("is-dragover");
        var dropped = ev.dataTransfer && ev.dataTransfer.files;
        if (!dropped || !dropped.length) return;
        var dt = new DataTransfer();
        var limit = input.multiple ? dropped.length : 1;
        for (var i = 0; i < limit; i++) {
          if (dropped[i] && (dropped[i].type || "").indexOf("image/") === 0) {
            dt.items.add(dropped[i]);
          }
        }
        if (!dt.files.length) return;
        input.files = dt.files;
        input.dispatchEvent(new Event("change", { bubbles: true }));
      });

      input.addEventListener("change", function () {
        if (!previews) return;
        previews.innerHTML = "";
        Array.prototype.forEach.call(input.files || [], function (file) {
          if (!file.type || file.type.indexOf("image/") !== 0) return;
          const img = document.createElement("img");
          img.src = URL.createObjectURL(file);
          img.onload = function () { URL.revokeObjectURL(img.src); };
          previews.appendChild(img);
        });
      });
    });
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", initDropzones);
  } else {
    initDropzones();
  }

  // Sol menu ac/kapat: masaustunde daraltir (icon-only) ve localStorage'a yazar;
  // mobilde off-canvas drawer'i acar/kapatir (durum saklanmaz). Esik: 768px (CSS ile uyumlu).
  function isMobile() { return window.innerWidth <= 768; }

  function toggleSidebar() {
    const root = document.documentElement;
    if (isMobile()) {
      root.classList.toggle("admin-sidebar-open");
    } else {
      const collapsed = root.classList.toggle("admin-sidebar-collapsed");
      try { localStorage.setItem("adminSidebarCollapsed", collapsed ? "1" : "0"); } catch (e) {}
    }
  }

  document.addEventListener("click", function (ev) {
    if (ev.target.closest("[data-sidebar-toggle]")) {
      toggleSidebar();
      return;
    }
    // Mobil: arka plana veya bir menu linkine tiklayinca drawer'i kapat.
    if (
      document.documentElement.classList.contains("admin-sidebar-open") &&
      (ev.target.closest("[data-sidebar-backdrop]") || ev.target.closest(".admin-sidebar .admin-nav"))
    ) {
      document.documentElement.classList.remove("admin-sidebar-open");
    }
  });

  // Masaustune gecince acik kalmis mobil drawer'i temizle.
  window.addEventListener("resize", function () {
    if (!isMobile()) {
      document.documentElement.classList.remove("admin-sidebar-open");
    }
  });
})();
