"""Storefront iletisim sayfasi (/iletisim) - ince router.

GET: form + harita (ayarlar admin'den duzenlenir).
POST: form gonderimi -> contact_controller.create_message (verify_csrf +
rate limit). Is mantigi controller'da (CLAUDE.md Bolum 3).
"""
from __future__ import annotations

from fastapi import APIRouter, Depends, Form, Request, status
from fastapi.responses import RedirectResponse
from pydantic import ValidationError
from sqlalchemy.ext.asyncio import AsyncSession

from app.controllers import contact_controller
from app.core.database import get_db
from app.core.deps import verify_csrf
from app.core.rate_limit import limiter
from app.core.templating import templates

router = APIRouter()


@router.get("/iletisim")
async def contact_page(request: Request, db: AsyncSession = Depends(get_db)):
    cfg = await contact_controller.get_public(db)
    return templates.TemplateResponse(request, "shop/contact.html", {"cfg": cfg})


@router.post("/iletisim")
@limiter.limit("5/minute")
async def contact_submit(
    request: Request,
    name: str = Form(""),
    surname: str = Form(""),
    email: str = Form(""),
    phone: str = Form(""),
    subject: str = Form(""),
    message: str = Form(""),
    _: None = Depends(verify_csrf),
    db: AsyncSession = Depends(get_db),
):
    try:
        await contact_controller.create_message(
            db,
            name=name,
            surname=surname,
            email=email,
            phone=phone,
            subject=subject,
            message=message,
        )
    except ValidationError:
        cfg = await contact_controller.get_public(db)
        return templates.TemplateResponse(
            request,
            "shop/contact.html",
            {
                "cfg": cfg,
                "error": "Lütfen tüm alanları eksiksiz ve geçerli bir e-posta ile doldurun.",
                "form": {
                    "name": name,
                    "surname": surname,
                    "email": email,
                    "phone": phone,
                    "subject": subject,
                    "message": message,
                },
            },
            status_code=status.HTTP_400_BAD_REQUEST,
        )
    return RedirectResponse(
        "/iletisim?ok=Talebiniz alındı. En kısa sürede size dönüş yapacağız.",
        status_code=status.HTTP_303_SEE_OTHER,
    )
