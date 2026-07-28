// Admin urun formu > SEO Ayarlari karti yardimcilari.
// Sadece gorsel geri bildirim saglar; asil dogrulama sunucuda yapilir
// (app/schemas/product.py -> _SeoFields, CLAUDE.md Bolum 7.3).
(function () {
  "use strict";

  // --- Karakter sayaclari (onerilen limiti asinca uyari rengi) -----------
  document.querySelectorAll("[data-seo-count]").forEach(function (field) {
    var limit = parseInt(field.getAttribute("data-seo-count"), 10);
    var out = field.parentElement.querySelector("[data-seo-counter]");
    if (!out) return;
    var render = function () {
      var len = field.value.length;
      out.textContent = len + " / " + limit;
      out.className = len > limit ? "text-danger fw-semibold" : "text-muted";
    };
    field.addEventListener("input", render);
    render();
  });

  // --- JSON-LD canli gecerlilik gostergesi -------------------------------
  var json = document.querySelector("[data-seo-json]");
  var status = document.querySelector("[data-seo-json-status]");
  if (!json || !status) return;

  var validate = function () {
    var raw = json.value.trim();
    if (!raw) {
      status.textContent = "";
      json.classList.remove("is-invalid", "is-valid");
      return;
    }
    try {
      JSON.parse(raw);
      status.textContent = "Gecerli JSON";
      status.className = "text-success";
      json.classList.remove("is-invalid");
    } catch (e) {
      status.textContent = "Gecersiz JSON - kaydedilemez";
      status.className = "text-danger fw-semibold";
      json.classList.add("is-invalid");
    }
  };
  json.addEventListener("input", validate);
  validate();

  // --- "Sablon olustur": formdaki urun bilgilerinden JSON-LD iskeleti ----
  var btn = document.querySelector("[data-seo-template]");
  if (!btn) return;
  btn.addEventListener("click", function () {
    var form = json.form;
    var val = function (name) {
      var el = form.querySelector("[name='" + name + "']");
      return el ? el.value.trim() : "";
    };
    var data = {
      "@context": "https://schema.org",
      "@type": "Product",
      name: val("seo_title") || val("name"),
      description: val("seo_description") || val("description"),
      sku: val("sku"),
      offers: {
        "@type": "Offer",
        price: val("price"),
        priceCurrency: "TRY",
        availability:
          parseInt(val("stock") || "0", 10) > 0
            ? "https://schema.org/InStock"
            : "https://schema.org/OutOfStock"
      }
    };
    if (!data.sku) delete data.sku;
    if (!data.description) delete data.description;
    json.value = JSON.stringify(data, null, 2);
    validate();
  });
})();
