"""iyzico CheckoutForm odeme akisini yonetir (CLAUDE.md Bolum 5).

Akis:
  start_checkout  -> CF Baslatma (initialize) + Payment(initialized) + siparis taslagi
  handle_result   -> CF Sorgulama (retrieve) + idempotent finalize
  finalize        -> YALNIZCA SUCCESS'te siparisi olusturur (Bolum 5.1)
  refund_order    -> kirilim (paymentTransactionId) bazinda iade

Siparis, odeme onaylanana kadar DB'ye yazilmaz; icerigi `payments.draft`
snapshot'inda bekler.

KRITIK tutar kurali (5.3): price == paidPrice == Σ basketItems.price. Sepet/kupon
indirimi kalem fiyatlarina yansitilir (_build_basket_items).
"""
from __future__ import annotations

import hashlib
import hmac
from datetime import datetime, timedelta, timezone
from decimal import Decimal

from sqlalchemy import delete, select
from sqlalchemy.exc import IntegrityError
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

# Tamamlanmamis odeme denemeleri (siparis olusmamis Payment satirlari) bu sure
# sonunda temizlenir. Esik, iyzico sayfasinda bekleyen kullaniciyi kesmeyecek
# kadar uzun tutulur.
DRAFT_TTL_MINUTES = 30


def _split_name(full_name: str) -> tuple[str, str]:
    parts = (full_name or "").strip().split()
    if len(parts) == 1:
        return parts[0], parts[0]
    return " ".join(parts[:-1]), parts[-1]


def _build_basket_items(items: list[dict], total: Decimal) -> list[dict]:
    """Kalem fiyatlari toplam tutara esit olacak sekilde basketItems uretir.

    items: siparis taslagi kalemleri ({"ref", "product_name", "line_total"}).
    Kupon (sepet bazli) indirimi kalemlere oransal dagitilir; yuvarlama farki
    son kaleme yazilir -> Σ price == total garanti.
    """
    subtotal = sum((Decimal(str(i["line_total"])) for i in items), Decimal("0.00"))
    total = Decimal(str(total))
    coupon_discount = max(subtotal - total, Decimal("0.00"))

    basket: list[dict] = []
    allocated = Decimal("0.00")
    n = len(items)
    for idx, item in enumerate(items):
        line_total = Decimal(str(item["line_total"]))
        if idx < n - 1 and subtotal > 0:
            share = (line_total / subtotal) * coupon_discount
            net = q(line_total - share)
        else:
            net = q(total - allocated)  # son kalem: kalani al
        allocated += net
        basket.append(
            {
                "id": str(item["ref"]),
                "name": str(item["product_name"])[:200],
                "category1": "Genel",
                "itemType": "PHYSICAL",
                "price": f"{net:.2f}",
            }
        )
    return basket


def _build_request(
    draft: dict, user: User, info: CheckoutInfo, *, conversation_id: str, callback_url: str, client_ip: str
) -> dict:
    name, surname = _split_name(info.full_name)
    total_str = f"{Decimal(draft['total']):.2f}"
    # iyzico'ya YALNIZCA onun bekledigi alanlar gider; ilce/koordinat gibi bize
    # ozel alanlar `as_stored_address()` ile sadece DB'ye yazilir (Bolum 5).
    address = info.as_iyzico_address()
    return {
        "locale": "tr",
        "conversationId": conversation_id,
        "price": total_str,        # Σ basketItems.price
        "paidPrice": total_str,    # tahsil edilecek
        "currency": draft.get("currency", "TRY"),
        "basketId": draft["order_number"],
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
        "basketItems": _build_basket_items(draft["items"], Decimal(draft["total"])),
    }


async def purge_abandoned_drafts(
    db: AsyncSession, *, user_id: int | None = None, older_than_minutes: int = DRAFT_TTL_MINUTES
) -> int:
    """Siparise donusmemis eski odeme denemelerini siler.

    Yalnizca `order_id IS NULL` satirlar silinir; basarili odemeye bagli
    kayitlar (denetim izi) korunur. Donen: silinen kayit sayisi.
    """
    cutoff = datetime.now(timezone.utc) - timedelta(minutes=older_than_minutes)
    conditions = [Payment.order_id.is_(None), Payment.created_at < cutoff]
    if user_id is not None:
        conditions.append(Payment.user_id == user_id)

    stale_ids = list((await db.execute(select(Payment.id).where(*conditions))).scalars().all())
    if not stale_ids:
        return 0
    await db.execute(delete(Payment).where(Payment.id.in_(stale_ids)))
    await db.commit()
    return len(stale_ids)


async def start_checkout(
    db: AsyncSession,
    *,
    draft: dict,
    user: User,
    info: CheckoutInfo,
    client_ip: str,
) -> dict:
    """CF Baslatma. checkoutFormContent + token + paymentPageUrl doner.

    Siparis DB'ye YAZILMAZ; taslak Payment.draft icinde bekler ve ancak odeme
    onaylandiginda siparise donusur (finalize).
    """
    cfg = await setting_controller.get_iyzico_config(db)
    if not cfg["api_key"] or not cfg["secret_key"]:
        raise AppError("Odeme altyapisi henuz yapilandirilmamis. Lutfen yonetici ile iletisime gecin.")
    if not cfg["callback_url"]:
        raise AppError("Odeme callback adresi tanimli degil (Admin > Ayarlar).")

    # Bu kullanicinin terk edilmis onceki denemelerini temizle.
    await purge_abandoned_drafts(db, user_id=user.id)

    conversation_id = generate_conversation_id()
    payload = _build_request(
        draft, user, info,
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
        order_id=None,  # siparis odeme onaylaninca olusur (Bolum 5.1)
        user_id=user.id,
        draft=draft,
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


async def finalize(db: AsyncSession, payment: Payment, detail: dict) -> tuple[Order | None, bool]:
    """CF Sorgulama yanitini isler. IDEMPOTENT (callback + webhook iki kez gelebilir).

    Siparis YALNIZCA burada, paymentStatus == SUCCESS ise olusturulur. Basarisiz
    odemede DB'ye siparis yazilmaz; yalnizca odeme denemesi failure isaretlenir.
    Donen: (order | None, success)
    """
    payment.raw_response = detail
    payment.iyzico_payment_id = detail.get("paymentId")
    paid = detail.get("paidPrice")
    if paid is not None:
        try:
            payment.paid_price = Decimal(str(paid))
        except Exception:  # noqa: BLE001
            pass

    if detail.get("paymentStatus") != "SUCCESS":
        payment.status = PaymentStatus.failure
        await db.commit()
        return None, False

    # Zaten siparise donusmusse tekrar olusturma (callback + webhook yarisi).
    if payment.order_id:
        order = await order_controller.get_with_items(db, payment.order_id)
        payment.status = PaymentStatus.success
        await db.commit()
        return order, True

    draft = payment.draft or {}
    order_number = draft.get("order_number")

    # basketItem id (taslak kalem ref'i) -> paymentTransactionId (iade icin sakla)
    tx_map: dict[str, str] = {}
    for it in detail.get("itemTransactions", []) or []:
        try:
            tx_map[str(it["itemId"])] = it["paymentTransactionId"]
        except (KeyError, TypeError):
            continue

    # Ayni taslak baska bir istek tarafindan siparise cevrilmis olabilir.
    existing = await order_controller.get_by_number(db, order_number) if order_number else None
    if existing is not None:
        order = await order_controller.get_with_items(db, existing.id)
    else:
        try:
            order = await order_controller.create_paid_order(db, draft, transaction_map=tx_map)
        except IntegrityError:
            # order_number unique -> es zamanli ikinci istek kazandi; onu kullan.
            await db.rollback()
            existing = await order_controller.get_by_number(db, order_number)
            if existing is None:
                raise
            order = await order_controller.get_with_items(db, existing.id)
            payment.raw_response = detail
            payment.iyzico_payment_id = detail.get("paymentId")

    payment.order_id = order.id
    payment.status = PaymentStatus.success
    await db.commit()
    return order, True


async def handle_result(db: AsyncSession, token: str) -> tuple[Order | None, bool, str]:
    """Callback/redirect sonrasi token ile sorgulama yapip finalize eder."""
    if not token:
        return None, False, "Gecersiz odeme yaniti (token yok)."

    payment = await _find_payment_by_token(db, token)
    if not payment:
        return None, False, "Odeme kaydi bulunamadi."

    # Zaten basariyla sonuclanmissa tekrar sorgulama yapmadan don (idempotency).
    if payment.status == PaymentStatus.success and payment.order_id:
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
