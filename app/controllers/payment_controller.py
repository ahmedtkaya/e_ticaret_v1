"""iyzico CheckoutForm odeme akisini yonetir (CLAUDE.md Bolum 5).

Akis:
  start_checkout  -> CF Baslatma (initialize) + Payment(initialized) kaydi
  handle_result   -> CF Sorgulama (retrieve) + idempotent finalize
  refund_order    -> kirilim (paymentTransactionId) bazinda iade

KRITIK tutar kurali (5.3): price == paidPrice == Σ basketItems.price. Sepet/kupon
indirimi kalem fiyatlarina yansitilir (_build_basket_items).
"""
from __future__ import annotations

import hashlib
import hmac
from decimal import ROUND_HALF_UP, Decimal

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.controllers import order_controller, setting_controller
from app.controllers.discount_controller import q
from app.core.exceptions import AppError
from app.core.utils import generate_conversation_id
from app.integrations import iyzico
from app.models.order import Order, OrderStatus
from app.models.payment import Payment, PaymentStatus
from app.models.user import User
from app.schemas.order import CheckoutInfo


def _split_name(full_name: str) -> tuple[str, str]:
    parts = (full_name or "").strip().split()
    if len(parts) == 1:
        return parts[0], parts[0]
    return " ".join(parts[:-1]), parts[-1]


def _build_basket_items(order: Order) -> list[dict]:
    """Kalem fiyatlari order.total'a esit olacak sekilde basketItems uretir.

    Kupon (sepet bazli) indirimi kalemlere oransal dagitilir; yuvarlama farki
    son kaleme yazilir -> Σ price == order.total garanti.
    """
    items = list(order.items)
    subtotal = sum((i.line_total for i in items), Decimal("0.00"))
    total = Decimal(order.total)
    coupon_discount = max(subtotal - total, Decimal("0.00"))

    basket: list[dict] = []
    allocated = Decimal("0.00")
    n = len(items)
    for idx, item in enumerate(items):
        if idx < n - 1 and subtotal > 0:
            share = (Decimal(item.line_total) / subtotal) * coupon_discount
            net = q(Decimal(item.line_total) - share)
        else:
            net = q(total - allocated)  # son kalem: kalani al
        allocated += net
        basket.append(
            {
                "id": str(item.id),
                "name": item.product_name[:200],
                "category1": "Genel",
                "itemType": "PHYSICAL",
                "price": f"{net:.2f}",
            }
        )
    return basket


def _build_request(
    order: Order, user: User, info: CheckoutInfo, *, conversation_id: str, callback_url: str, client_ip: str
) -> dict:
    name, surname = _split_name(info.full_name)
    total_str = f"{Decimal(order.total):.2f}"
    address = info.as_address()
    return {
        "locale": "tr",
        "conversationId": conversation_id,
        "price": total_str,        # Σ basketItems.price
        "paidPrice": total_str,    # tahsil edilecek
        "currency": "TRY",
        "basketId": order.order_number,
        "paymentGroup": "PRODUCT",
        "callbackUrl": callback_url,
        "enabledInstallments": [1, 2, 3, 6, 9],
        "buyer": {
            "id": str(user.id),
            "name": name,
            "surname": surname,
            "gsmNumber": info.phone,
            "email": info.email,
            "identityNumber": info.identity_number,
            "registrationAddress": info.address,
            "city": info.city,
            "country": info.country,
            "ip": client_ip,
        },
        "shippingAddress": address,
        "billingAddress": address,
        "basketItems": _build_basket_items(order),
    }


async def start_checkout(
    db: AsyncSession,
    *,
    order: Order,
    user: User,
    info: CheckoutInfo,
    client_ip: str,
) -> dict:
    """CF Baslatma. checkoutFormContent + token + paymentPageUrl doner."""
    cfg = await setting_controller.get_iyzico_config(db)
    if not cfg["api_key"] or not cfg["secret_key"]:
        raise AppError("Odeme altyapisi henuz yapilandirilmamis. Lutfen yonetici ile iletisime gecin.")
    if not cfg["callback_url"]:
        raise AppError("Odeme callback adresi tanimli degil (Admin > Ayarlar).")

    conversation_id = generate_conversation_id()
    payload = _build_request(
        order, user, info,
        conversation_id=conversation_id,
        callback_url=cfg["callback_url"],
        client_ip=client_ip,
    )
    try:
        result = await iyzico.initialize_checkout_form(cfg, payload)
    except Exception as exc:  # noqa: BLE001 - ag/SDK hatasini kullaniciya dostca yansit
        raise AppError("Odeme saglayicisina ulasilamadi. Lutfen daha sonra tekrar deneyin.") from exc

    if result.get("status") != "success":
        msg = result.get("errorMessage") or "Odeme baslatilamadi."
        raise AppError(f"iyzico: {msg}")

    payment = Payment(
        order_id=order.id,
        provider="iyzico",
        conversation_id=conversation_id,
        token=result.get("token"),
        status=PaymentStatus.initialized,
    )
    db.add(payment)
    await db.commit()

    return {
        "token": result.get("token"),
        "checkoutFormContent": result.get("checkoutFormContent"),
        "paymentPageUrl": result.get("paymentPageUrl"),
    }


async def _find_payment_by_token(db: AsyncSession, token: str) -> Payment | None:
    return (
        await db.execute(select(Payment).where(Payment.token == token).order_by(Payment.id.desc()))
    ).scalars().first()


async def finalize(db: AsyncSession, payment: Payment, detail: dict) -> tuple[Order, bool]:
    """CF Sorgulama yanitini isler. IDEMPOTENT (callback + webhook iki kez gelebilir).

    Donen: (order, success)
    """
    order = await order_controller.get_with_items(db, payment.order_id)

    payment.raw_response = detail
    payment.iyzico_payment_id = detail.get("paymentId")
    paid = detail.get("paidPrice")
    if paid is not None:
        try:
            payment.paid_price = Decimal(str(paid))
        except Exception:  # noqa: BLE001
            pass

    if detail.get("paymentStatus") == "SUCCESS":
        # itemId -> paymentTransactionId (iade icin sakla)
        tx_map: dict[int, str] = {}
        for it in detail.get("itemTransactions", []) or []:
            try:
                tx_map[int(it["itemId"])] = it["paymentTransactionId"]
            except (KeyError, ValueError, TypeError):
                continue
        await order_controller.mark_paid(db, order, transaction_map=tx_map)
        payment.status = PaymentStatus.success
        await db.commit()
        return order, True

    payment.status = PaymentStatus.failure
    await db.commit()
    return order, False


async def handle_result(db: AsyncSession, token: str) -> tuple[Order | None, bool, str]:
    """Callback/redirect sonrasi token ile sorgulama yapip finalize eder."""
    if not token:
        return None, False, "Gecersiz odeme yaniti (token yok)."

    payment = await _find_payment_by_token(db, token)
    if not payment:
        return None, False, "Odeme kaydi bulunamadi."

    # Zaten basariyla sonuclanmissa tekrar sorgulama yapmadan don (idempotency).
    if payment.status == PaymentStatus.success:
        order = await order_controller.get_with_items(db, payment.order_id)
        return order, True, "Odeme zaten onaylanmis."

    cfg = await setting_controller.get_iyzico_config(db)
    detail = await iyzico.retrieve_checkout_form(cfg, payment.conversation_id, token)
    order, success = await finalize(db, payment, detail)
    if success:
        return order, True, "Odeme basarili."
    return order, False, detail.get("errorMessage") or "Odeme basarisiz veya tamamlanmadi."


# --- Webhook (V3 imza) ---------------------------------------------------
def verify_webhook_signature(
    secret_key: str,
    *,
    event_type: str,
    payment_id: str,
    token: str,
    conversation_id: str,
    payment_status: str,
    signature_header: str | None,
) -> bool:
    """X-IYZ-SIGNATURE-V3 dogrulamasi (CLAUDE.md Bolum 5.5).

    key = secretKey + iyziEventType + iyziPaymentId + token
          + paymentConversationId + status
    signature = HMAC_SHA256(message=key, key=secretKey)  -> hex, lowercase
    Yalnizca V3 desteklenir; -V2 / X-Iyz-Signature kabul edilmez.
    """
    if not secret_key or not signature_header:
        return False
    key = f"{secret_key}{event_type}{payment_id}{token}{conversation_id}{payment_status}"
    computed = hmac.new(secret_key.encode(), key.encode(), hashlib.sha256).hexdigest()
    return hmac.compare_digest(computed.lower(), signature_header.strip().lower())


async def process_webhook(db: AsyncSession, payload: dict, signature_header: str | None) -> bool:
    """Webhook'u dogrular ve idempotent finalize tetikler.

    Donen: True -> imza gecerli ve islendi; False -> imza gecersiz (reddet).
    Agir is (retrieve+finalize) burada yapilir; cagiran handler hizli 200 doner.
    """
    cfg = await setting_controller.get_iyzico_config(db)
    secret_key = cfg.get("secret_key") or ""

    token = str(payload.get("token", ""))
    valid = verify_webhook_signature(
        secret_key,
        event_type=str(payload.get("iyziEventType", "")),
        payment_id=str(payload.get("iyziPaymentId", "")),
        token=token,
        conversation_id=str(payload.get("paymentConversationId", "")),
        payment_status=str(payload.get("status", "")),
        signature_header=signature_header,
    )
    if not valid:
        return False

    # Idempotent: handle_result zaten paid ise no-op yapar.
    if token:
        await handle_result(db, token)
    return True


# --- Iade ----------------------------------------------------------------
async def refund_order(db: AsyncSession, order: Order, *, client_ip: str = "127.0.0.1") -> None:
    """Siparisin tum kirilimlarini iade eder ve order'i refunded yapar."""
    if order.status not in (OrderStatus.paid, OrderStatus.preparing, OrderStatus.shipped, OrderStatus.delivered):
        raise AppError("Bu siparis iade edilebilir durumda degil.")

    cfg = await setting_controller.get_iyzico_config(db)
    if not cfg["api_key"]:
        raise AppError("iyzico yapilandirmasi eksik.")

    conversation_id = generate_conversation_id()
    refunded_any = False
    for item in order.items:
        if not item.iyzico_payment_transaction_id:
            continue
        price = f"{Decimal(item.line_total):.2f}"
        result = await iyzico.refund(
            cfg,
            conversation_id=conversation_id,
            payment_transaction_id=item.iyzico_payment_transaction_id,
            price=price,
            ip=client_ip,
        )
        if result.get("status") == "success":
            refunded_any = True

    if not refunded_any:
        raise AppError("Iade yapilamadi (kirilim ID bulunamadi veya iyzico reddetti).")

    order.status = OrderStatus.refunded
    # Stok geri yukle (varyantli kalemde varyant stogu, degilse urun stogu).
    from app.models.product import Product
    from app.models.variant import ProductVariant

    for item in order.items:
        if item.variant_id:
            variant = await db.get(ProductVariant, item.variant_id)
            if variant:
                variant.stock += item.quantity
        elif item.product_id:
            product = await db.get(Product, item.product_id)
            if product:
                product.stock += item.quantity
    await db.commit()
