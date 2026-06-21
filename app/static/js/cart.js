// Sepet etkilesimleri: rozet sayaci, sepete ekle, adet guncelle, kalem sil.
// CSRF token cookie'den okunur (double-submit).
(function () {
  "use strict";

  function getCookie(name) {
    const m = document.cookie.match("(^|;)\\s*" + name + "\\s*=\\s*([^;]+)");
    return m ? m.pop() : "";
  }
  const csrfToken = getCookie("csrf_token");

  function setBadge(count) {
    const badge = document.getElementById("cart-badge");
    if (!badge) return;
    if (count > 0) {
      badge.textContent = count;
      badge.classList.remove("d-none");
    } else {
      badge.classList.add("d-none");
    }
  }

  async function refreshCount() {
    try {
      const res = await fetch("/sepet/sayi", { headers: { Accept: "application/json" } });
      if (!res.ok) return;
      const data = await res.json();
      setBadge(data.count || 0);
    } catch (e) { /* sessiz */ }
  }

  async function postForm(url, payload) {
    const body = new URLSearchParams(payload);
    body.append("csrf_token", csrfToken);
    const res = await fetch(url, {
      method: "POST",
      headers: { Accept: "application/json", "Content-Type": "application/x-www-form-urlencoded" },
      body: body.toString(),
    });
    let data = {};
    try { data = await res.json(); } catch (e) {}
    return { ok: res.ok, data };
  }

  // Adet secici (stepper): -/+ butonlari qty-input degerini sinir icinde gunceller
  document.addEventListener("click", function (ev) {
    const stepBtn = ev.target.closest("[data-qty-step]");
    if (!stepBtn) return;
    ev.preventDefault();
    const stepper = stepBtn.closest(".qty-stepper");
    const input = stepper ? stepper.querySelector("input") : document.getElementById("qty-input");
    if (!input) return;
    const delta = parseInt(stepBtn.getAttribute("data-qty-step"), 10) || 0;
    const min = parseInt(input.min, 10) || 1;
    const max = parseInt(input.max, 10) || Infinity;
    let val = (parseInt(input.value, 10) || min) + delta;
    if (val < min) val = min;
    if (val > max) val = max;
    input.value = val;
  });

  // Sepete ekle / hemen satin al butonlari
  document.addEventListener("click", async function (ev) {
    const btn = ev.target.closest("[data-add-to-cart]");
    if (!btn) return;
    ev.preventDefault();
    const productId = btn.getAttribute("data-add-to-cart");
    const variantId = btn.getAttribute("data-variant-id");
    const buyNow = btn.hasAttribute("data-buy-now");
    const qtyInput = document.getElementById("qty-input");
    const quantity = qtyInput ? qtyInput.value : 1;
    const payload = { product_id: productId, quantity };
    if (variantId) payload.variant_id = variantId;
    btn.disabled = true;
    const { ok, data } = await postForm("/sepet/ekle", payload);
    if (ok) {
      setBadge(data.count || 0);
      if (buyNow) {
        // Hemen satin al: sepete ekle, dogrudan odeme adimina yonlendir
        window.location.href = "/odeme";
        return;
      }
      btn.disabled = false;
      btn.classList.add("btn-success");
      const original = btn.innerHTML;
      btn.innerHTML = '<i class="bi bi-check2"></i> Sepete Eklendi';
      setTimeout(() => { btn.innerHTML = original; btn.classList.remove("btn-success"); }, 1500);
    } else {
      btn.disabled = false;
      alert((data && data.detail) || "Sepete eklenemedi.");
    }
  });

  // Sepet sayfasi: adet guncelle / kalem sil (form submit ile tam sayfa yenilenir)
  refreshCount();
  window.cartRefreshCount = refreshCount;
})();
