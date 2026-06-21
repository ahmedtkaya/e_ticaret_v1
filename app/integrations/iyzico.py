"""iyzico (iyzipay SDK) sarmalayicisi.

SDK senkrondur (http.client kullanir); "async her yerde" kuralini bozmamak icin
tum cagrilar run_in_threadpool ile sarilir (CLAUDE.md Bolum 9 + 5.1). HMAC imzasi
SDK tarafindan otomatik uretilir; elle hesaplanmaz.
"""
from __future__ import annotations

import json
from typing import Any

from starlette.concurrency import run_in_threadpool


def _normalize_base_url(base_url: str | None) -> str:
    """iyzipay SDK base_url'i http.client.HTTPSConnection'a HOST olarak verir;
    bu yuzden sema (https://) ve sondaki slash temizlenir. Aksi halde
    'nonnumeric port' hatasi ile istek patlar (500).
    """
    url = (base_url or "").strip()
    for prefix in ("https://", "http://"):
        if url.lower().startswith(prefix):
            url = url[len(prefix):]
            break
    return url.strip("/").split("/")[0]


def _options(cfg: dict) -> dict:
    return {
        "api_key": cfg["api_key"],
        "secret_key": cfg["secret_key"],
        "base_url": _normalize_base_url(cfg["base_url"]),
    }


def _parse(raw_response) -> dict[str, Any]:
    return json.loads(raw_response.read().decode("utf-8"))


async def initialize_checkout_form(cfg: dict, payload: dict) -> dict:
    """CF Baslatma: token, paymentPageUrl, checkoutFormContent doner."""

    def _call() -> dict:
        import iyzipay

        resp = iyzipay.CheckoutFormInitialize().create(payload, _options(cfg))
        return _parse(resp)

    return await run_in_threadpool(_call)


async def retrieve_checkout_form(cfg: dict, conversation_id: str, token: str) -> dict:
    """CF Sorgulama: paymentStatus, paidPrice, itemTransactions, fraudStatus ..."""

    def _call() -> dict:
        import iyzipay

        request = {"locale": "tr", "conversationId": conversation_id, "token": token}
        resp = iyzipay.CheckoutForm().retrieve(request, _options(cfg))
        return _parse(resp)

    return await run_in_threadpool(_call)


async def refund(
    cfg: dict,
    *,
    conversation_id: str,
    payment_transaction_id: str,
    price: str,
    currency: str = "TRY",
    ip: str = "127.0.0.1",
) -> dict:
    """Kirilim (paymentTransactionId) bazinda iade (CLAUDE.md Bolum 5.6)."""

    def _call() -> dict:
        import iyzipay

        request = {
            "locale": "tr",
            "conversationId": conversation_id,
            "paymentTransactionId": payment_transaction_id,
            "price": price,
            "ip": ip,
            "currency": currency,
        }
        resp = iyzipay.Refund().create(request, _options(cfg))
        return _parse(resp)

    return await run_in_threadpool(_call)
