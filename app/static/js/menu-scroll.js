// Masaustu ust menu yatay kaydirma slideri (>=992px). Bkz. partials/menu.html.
// - Tasma algilama (scrollWidth > clientWidth): load + resize + scroll.
// - Ok gorunurlugu: basa/sona gore otomatik gizle/goster (+ kenar fade).
// - Ok tiklamasi: clientWidth'in ~%65'i kadar yumusak kaydirma.
// - Native dokunma/trackpad/shift-tekerlek kaydirma zaten calisir.
// - Dropdown'lar overflow kapsayicisindan (.site-nav__viewport: overflow-y:hidden)
//   kacmak icin masaustunde Popper strategy:'fixed' ile konumlanir.
//   KRITIK: Menu bir .navbar oldugundan Bootstrap'in _inNavbar ozel durumu
//   Popper'in 'applyStyles' modifier'ini devre disi birakir -> strategy:'fixed'
//   verilse bile Popper STIL YAZMAZ, dropdown 'position:absolute' kalip kirpilir.
//   Cozum: popperConfig'te applyStyles'i YENIDEN etkinlestir (asagi bkz.).
//   Mobilde (hamburger, overflow:visible) varsayilan inline navbar davranisi korunur.
//   NOT: Menu atalarina transform/filter/will-change eklenirse fixed dropdown
//   o ataya re-anchor olur ve yeniden kirpilabilir (shop.css'te ata yok).
(function () {
  "use strict";

  var DESKTOP_MQ = "(min-width: 992px)";
  var SCROLL_RATIO = 0.65; // her ok tiklamasinda clientWidth orani
  var EDGE_TOL = 2;        // sub-piksel yuvarlama toleransi (px)

  function isDesktop() {
    return window.matchMedia(DESKTOP_MQ).matches;
  }

  // Dropdown'lari strategy:'fixed' ile yeniden baslat (overflow kirpmasini onler).
  function initFixedDropdowns(scroller) {
    if (!window.bootstrap || !window.bootstrap.Dropdown) return;
    var toggles = scroller.querySelectorAll('[data-bs-toggle="dropdown"]');
    Array.prototype.forEach.call(toggles, function (toggle) {
      var existing = window.bootstrap.Dropdown.getInstance(toggle);
      if (existing) existing.dispose(); // otomatik kurulan ornegi temizle
      new window.bootstrap.Dropdown(toggle, {
        // Popper her show()'da bu fonksiyonu cagirir -> masaustu/mobil kapisi
        // calisma aninda dogru uygulanir (resize'da da).
        popperConfig: function (defaultConfig) {
          // Mobilde fixed'e gerek yok (overflow:visible, kirpma yok): Bootstrap'in
          // varsayilan inline navbar dropdown davranisini koru.
          if (!isDesktop()) return defaultConfig;
          // Masaustu: strategy'i fixed yap VE applyStyles modifier'ini yeniden
          // etkinlestir (Bootstrap navbar icin kapatir; yoksa Popper konum stilini
          // yazmaz ve dropdown overflow kapsayicisinda kirpilir). Placement korunur.
          return Object.assign({}, defaultConfig, {
            strategy: "fixed",
            modifiers: [{ name: "applyStyles", enabled: true }],
          });
        },
      });
    });
  }

  function hideAllDropdowns(scroller) {
    if (!window.bootstrap || !window.bootstrap.Dropdown) return;
    var toggles = scroller.querySelectorAll('[data-bs-toggle="dropdown"]');
    Array.prototype.forEach.call(toggles, function (toggle) {
      var inst = window.bootstrap.Dropdown.getInstance(toggle);
      if (inst) inst.hide();
    });
  }

  function setupScroller(scroller) {
    var viewport = scroller.querySelector(".site-nav__viewport");
    var prevBtn = scroller.querySelector(".site-nav__arrow--prev");
    var nextBtn = scroller.querySelector(".site-nav__arrow--next");
    if (!viewport || !prevBtn || !nextBtn) return;

    // Tasma + uc durumuna gore ok/fade gorunurlugunu guncelle.
    function update() {
      if (!isDesktop()) {
        prevBtn.hidden = true;
        nextBtn.hidden = true;
        viewport.classList.remove("is-scrollable");
        scroller.classList.remove("has-prev", "has-next");
        return;
      }

      var overflowing = viewport.scrollWidth - viewport.clientWidth > EDGE_TOL;
      viewport.classList.toggle("is-scrollable", overflowing);

      if (!overflowing) {
        prevBtn.hidden = true;
        nextBtn.hidden = true;
        scroller.classList.remove("has-prev", "has-next");
        return;
      }

      var atStart = viewport.scrollLeft <= EDGE_TOL;
      var atEnd =
        viewport.scrollLeft >=
        viewport.scrollWidth - viewport.clientWidth - EDGE_TOL;

      prevBtn.hidden = atStart; // basta sol ok gizli
      nextBtn.hidden = atEnd;   // sonda sag ok gizli
      scroller.classList.toggle("has-prev", !atStart);
      scroller.classList.toggle("has-next", !atEnd);
    }

    function scrollByPage(dir) {
      var amount = Math.round(viewport.clientWidth * SCROLL_RATIO) * dir;
      viewport.scrollBy({ left: amount, behavior: "smooth" });
    }

    prevBtn.addEventListener("click", function () {
      scrollByPage(-1);
    });
    nextBtn.addEventListener("click", function () {
      scrollByPage(1);
    });

    // Native kaydirma -> acik (fixed) dropdown havada kalmasin diye kapat + oklari guncelle.
    var scrollRAF = null;
    viewport.addEventListener("scroll", function () {
      hideAllDropdowns(scroller);
      if (scrollRAF) return;
      scrollRAF = window.requestAnimationFrame(function () {
        scrollRAF = null;
        update();
      });
    });

    // Resize'da tasma yeniden hesaplanir (debounce).
    var resizeTimer = null;
    window.addEventListener("resize", function () {
      window.clearTimeout(resizeTimer);
      resizeTimer = window.setTimeout(update, 120);
    });

    update(); // ilk yuklemede durumu kur
  }

  document.addEventListener("DOMContentLoaded", function () {
    var scroller = document.querySelector(".site-nav__scroller");
    if (!scroller) return; // menu yoksa no-op
    initFixedDropdowns(scroller);
    setupScroller(scroller);
  });
})();
