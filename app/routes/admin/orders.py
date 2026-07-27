"""Admin siparis yonetimi: listele/filtrele, durum degistir, iade."""
from __future__ import annotations

from fastapi import APIRouter, Depends, Form, Request, status
from fastapi.responses import RedirectResponse
from sqlalchemy.ext.asyncio import AsyncSession

from app.controllers import audit_controller, order_controller, payment_controller
from app.core.database import get_db
from app.core.deps import require_admin, verify_csrf
from app.core.exceptions import AppError
from app.core.templating import templates
from app.models.order import OrderStatus
from app.models.user import User

router = APIRouter()


@router.get("")
async def list_orders(
    request: Request,
    status: str | None = None,
    page: int = 1,
    db: AsyncSession = Depends(get_db),
):
    status_filter = None
    if status:
        try:
            status_filter = OrderStatus(status)
        except ValueError:
            status_filter = None
    # Tamamlanmamis odeme denemelerini ve (eski akistan kalan) odenmemis
    # siparisleri firsat buldukca temizle.
    await payment_controller.purge_abandoned_drafts(db)
    await order_controller.purge_stale_pending(db)
    result = await order_controller.list_orders(db, status_filter=status_filter, page=page)
    return templates.TemplateResponse(
        request,
        "admin/orders/list.html",
        {"result": result, "current_status": status, "statuses": list(OrderStatus)},
    )


@router.get("/{order_id}")
async def order_detail(request: Request, order_id: int, db: AsyncSession = Depends(get_db)):
    order = await order_controller.get_with_items(db, order_id)
    return templates.TemplateResponse(
        request, "admin/orders/detail.html", {"order": order, "statuses": list(OrderStatus)}
    )


@router.post("/{order_id}/durum")
async def change_status(
    order_id: int,
    new_status: str = Form(...),
    _: None = Depends(verify_csrf),
    admin: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
):
    try:
        await order_controller.change_status(db, order_id, OrderStatus(new_status))
    except (AppError, ValueError) as exc:
        msg = exc.message if isinstance(exc, AppError) else "Gecersiz durum."
        return RedirectResponse(f"/admin/siparisler/{order_id}?err={msg}", status_code=status.HTTP_303_SEE_OTHER)
    await audit_controller.log(db, admin, "order.status_change", "order", order_id, {"to": new_status})
    return RedirectResponse(f"/admin/siparisler/{order_id}?ok=Durum guncellendi", status_code=status.HTTP_303_SEE_OTHER)


@router.post("/{order_id}/iade")
async def refund_order(
    request: Request,
    order_id: int,
    _: None = Depends(verify_csrf),
    admin: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
):
    order = await order_controller.get_with_items(db, order_id)
    client_ip = request.client.host if request.client else "127.0.0.1"
    try:
        await payment_controller.refund_order(db, order, client_ip=client_ip)
    except AppError as exc:
        return RedirectResponse(f"/admin/siparisler/{order_id}?err={exc.message}", status_code=status.HTTP_303_SEE_OTHER)
    await audit_controller.log(db, admin, "order.refund", "order", order_id)
    return RedirectResponse(f"/admin/siparisler/{order_id}?ok=Siparis iade edildi", status_code=status.HTTP_303_SEE_OTHER)
