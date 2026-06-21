// Urun detay sayfasi varyant secimi: secilen renk/olcu -> eslesen varyant,
// fiyat/stok guncellenir ve "Sepete Ekle" butonuna data-variant-id yazilir.
// Sepete ekleme cart.js tarafindan yapilir (data-variant-id payload'a eklenir).
(function () {
  "use strict";

  const root = document.getElementById("variant-selectors");
  if (!root) return;

  let variants = [];
  try {
    variants = JSON.parse(root.getAttribute("data-variants") || "[]");
  } catch (e) {
    variants = [];
  }

  // Sepete Ekle + Hemen Satin Al butonlarinin ikisi de varyant secimine baglidir.
  const actionBtns = Array.prototype.slice.call(
    document.querySelectorAll(".variant-action")
  );
  const priceEl = document.getElementById("variant-price");
  const origEl = document.getElementById("variant-original");
  const stockEl = document.getElementById("variant-stock");
  const hintEl = document.getElementById("variant-hint");
  const qtyInput = document.getElementById("qty-input");

  const totalGroups = root.querySelectorAll(".variant-group").length;
  const selected = {}; // attrId -> valueId

  // Detay sayfasina ozel: "TL" yerine yesil renklenebilir "₺" simgesi (Bolum 3 CSS).
  // Donen deger innerHTML ile yazilir; sayi numerik oldugu icin guvenli.
  function fmt(num) {
    return (
      Number(num).toLocaleString("tr-TR", {
        minimumFractionDigits: 2,
        maximumFractionDigits: 2,
      }) + ' <span class="lira">₺</span>'
    );
  }

  function findVariant() {
    const ids = Object.values(selected)
      .map(Number)
      .sort((a, b) => a - b);
    const key = JSON.stringify(ids);
    return variants.find(
      (v) =>
        JSON.stringify((v.value_ids || []).slice().sort((a, b) => a - b)) === key
    );
  }

  function setButtons(enabled, variantId) {
    actionBtns.forEach(function (b) {
      b.disabled = !enabled;
      b.setAttribute("data-variant-id", enabled ? variantId : "");
    });
  }

  function reset(message) {
    setButtons(false, "");
    priceEl.textContent = "";
    origEl.classList.add("d-none");
    stockEl.textContent = "";
    hintEl.textContent = message;
    hintEl.classList.remove("d-none");
  }

  function update() {
    if (Object.keys(selected).length !== totalGroups) {
      reset("Lutfen tum secenekleri secin.");
      return;
    }
    const v = findVariant();
    if (!v) {
      reset("Bu kombinasyon mevcut degil.");
      return;
    }

    priceEl.innerHTML = fmt(v.price);
    if (v.has_discount && v.original_price > v.price) {
      origEl.innerHTML = fmt(v.original_price);
      origEl.classList.remove("d-none");
    } else {
      origEl.classList.add("d-none");
    }

    if (v.stock > 0) {
      stockEl.textContent = "Stokta (" + v.stock + " adet)";
      stockEl.className = "small mb-2 text-success";
      qtyInput.max = v.stock;
      if (Number(qtyInput.value) > v.stock) qtyInput.value = v.stock;
      setButtons(true, v.id);
      hintEl.classList.add("d-none");
    } else {
      stockEl.textContent = "Stokta yok";
      stockEl.className = "small mb-2 text-danger";
      setButtons(false, "");
      hintEl.classList.add("d-none");
    }
  }

  root.addEventListener("click", function (ev) {
    const opt = ev.target.closest(".variant-option");
    if (!opt) return;
    ev.preventDefault();
    selected[opt.getAttribute("data-attr")] = opt.getAttribute("data-value");

    const group = opt.closest(".variant-group");
    group.querySelectorAll(".variant-option").forEach(function (b) {
      const on = b === opt;
      b.classList.toggle("active", on);
      b.classList.toggle("btn-secondary", on);
      b.classList.toggle("btn-outline-secondary", !on);
    });
    update();
  });
})();
