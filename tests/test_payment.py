"""iyzico odeme yardimcilari: basket tutar kurali + webhook V3 imza."""
from __future__ import annotations

import hashlib
import hmac
from decimal import Decimal

from app.controllers import payment_controller as pc
from app.models.order import Order, OrderItem


def _order_with_items(items: list[tuple[str, str, int]], total: str) -> Order:
    """items: (name, line_total, quantity)."""
    order = Order(order_number="ORD-TEST", subtotal=Decimal("0"), total=Decimal(total))
    order.items = []
    for idx, (name, line_total, qty) in enumerate(items, start=1):
        oi = OrderItem(
            product_name=name,
            unit_price=Decimal(line_total) / qty,
            quantity=qty,
            line_total=Decimal(line_total),
        )
        oi.id = idx
        order.items.append(oi)
    return order


def test_basket_sum_equals_total_no_coupon():
    order = _order_with_items([("A", "100.00", 1), ("B", "50.00", 1)], total="150.00")
    basket = pc._build_basket_items(order)
    total = sum(Decimal(b["price"]) for b in basket)
    assert total == Decimal("150.00")


def test_basket_sum_equals_total_with_coupon_distribution():
    # subtotal 150, kupon -25 -> total 125. Kalemlere oransal dagit, Σ == 125.
    order = _order_with_items([("A", "100.00", 1), ("B", "50.00", 1)], total="125.00")
    basket = pc._build_basket_items(order)
    total = sum(Decimal(b["price"]) for b in basket)
    assert total == Decimal("125.00")
    # iyzico her kalemde pozitif fiyat ister
    assert all(Decimal(b["price"]) > 0 for b in basket)


def test_basket_rounding_edge():
    # 3 esit kalem, kupon ile bolunmesi kusurat yaratir; toplam yine tam tutmali.
    order = _order_with_items(
        [("A", "33.33", 1), ("B", "33.33", 1), ("C", "33.34", 1)], total="90.00"
    )
    basket = pc._build_basket_items(order)
    total = sum(Decimal(b["price"]) for b in basket)
    assert total == Decimal("90.00")


def test_webhook_signature_valid():
    secret = "sandbox-secret-key"
    payload = {
        "iyziEventType": "CHECKOUT_FORM_AUTH",
        "iyziPaymentId": "12345",
        "token": "tok-abc",
        "paymentConversationId": "conv-1",
        "status": "SUCCESS",
    }
    key = f"{secret}{payload['iyziEventType']}{payload['iyziPaymentId']}{payload['token']}{payload['paymentConversationId']}{payload['status']}"
    sig = hmac.new(secret.encode(), key.encode(), hashlib.sha256).hexdigest()

    assert pc.verify_webhook_signature(
        secret,
        event_type=payload["iyziEventType"],
        payment_id=payload["iyziPaymentId"],
        token=payload["token"],
        conversation_id=payload["paymentConversationId"],
        payment_status=payload["status"],
        signature_header=sig,
    ) is True


def test_webhook_signature_invalid():
    assert pc.verify_webhook_signature(
        "secret",
        event_type="E",
        payment_id="1",
        token="t",
        conversation_id="c",
        payment_status="SUCCESS",
        signature_header="deadbeef",
    ) is False
