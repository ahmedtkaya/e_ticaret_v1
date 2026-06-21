// Urun detay gorsel zoom (CLAUDE.md Bolum 6.4).
// Masaustu: hover ile transform:scale + mouse-move odak noktasi.
// Mobil: pinch-to-zoom (tarayicinin native dokunma yakinlastirmasina birakilir).
(function () {
  "use strict";

  function initZoom(wrapper) {
    const img = wrapper.querySelector("img");
    if (!img) return;
    const ZOOM = 2.2;

    wrapper.addEventListener("mousemove", function (e) {
      const rect = wrapper.getBoundingClientRect();
      const x = ((e.clientX - rect.left) / rect.width) * 100;
      const y = ((e.clientY - rect.top) / rect.height) * 100;
      img.style.transformOrigin = `${x}% ${y}%`;
    });

    // Tikla: zoom ac/kapat (mobil dostu)
    wrapper.addEventListener("click", function () {
      const zoomed = wrapper.classList.toggle("zoomed");
      img.style.transform = zoomed ? `scale(${ZOOM})` : "scale(1)";
    });

    // Masaustu hover
    wrapper.addEventListener("mouseenter", function () {
      if (window.matchMedia("(hover: hover)").matches) {
        img.style.transform = `scale(${ZOOM})`;
        wrapper.classList.add("zoomed");
      }
    });
    wrapper.addEventListener("mouseleave", function () {
      img.style.transform = "scale(1)";
      wrapper.classList.remove("zoomed");
    });
  }

  // Thumbnail tiklayinca ana gorseli degistir
  function initThumbs() {
    const main = document.getElementById("main-product-image");
    if (!main) return;
    document.querySelectorAll(".product-thumbs img").forEach(function (thumb) {
      thumb.addEventListener("click", function () {
        main.src = thumb.getAttribute("data-full") || thumb.src;
        document.querySelectorAll(".product-thumbs img").forEach((t) => t.classList.remove("active"));
        thumb.classList.add("active");
      });
    });
  }

  // Sol/sag oklarla gorseller arasinda gezinme.
  // Aktif gorsel thumbnail'lerdeki .active sinifindan okunur; oklar ve
  // thumbnail tiklamasi boylece senkron kalir.
  function initGalleryNav() {
    const main = document.getElementById("main-product-image");
    if (!main) return;
    const wrapper = main.closest(".zoom-wrapper");
    const thumbs = Array.prototype.slice.call(
      document.querySelectorAll(".product-thumbs img")
    );
    if (thumbs.length < 2) return;
    const urls = thumbs.map((t) => t.getAttribute("data-full") || t.src);

    function currentIdx() {
      const i = thumbs.findIndex((t) => t.classList.contains("active"));
      return i < 0 ? 0 : i;
    }
    function show(i) {
      const idx = (i + urls.length) % urls.length;
      main.src = urls[idx];
      thumbs.forEach((t, k) => t.classList.toggle("active", k === idx));
      main.style.transform = "scale(1)";
      if (wrapper) wrapper.classList.remove("zoomed");
    }

    document.querySelectorAll(".gallery-prev").forEach(function (btn) {
      btn.addEventListener("click", function (e) {
        e.stopPropagation(); // zoom-wrapper'in tikla-zoom davranisini tetikleme
        show(currentIdx() - 1);
      });
    });
    document.querySelectorAll(".gallery-next").forEach(function (btn) {
      btn.addEventListener("click", function (e) {
        e.stopPropagation();
        show(currentIdx() + 1);
      });
    });
  }

  document.addEventListener("DOMContentLoaded", function () {
    document.querySelectorAll(".zoom-wrapper").forEach(initZoom);
    initThumbs();
    initGalleryNav();
  });
})();
