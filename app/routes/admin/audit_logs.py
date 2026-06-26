"""Admin denetim kayitlari (audit log): filtreli + istatistikli sayfali liste (CLAUDE.md Bolum 3)."""
from __future__ import annotations

from fastapi import APIRouter, Depends, Request
from sqlalchemy.ext.asyncio import AsyncSession

from app.controllers import audit_controller
from app.core.database import get_db
from app.core.templating import templates

router = APIRouter()


@router.get("")
async def list_audit_logs(
    request: Request,
    page: int = 1,
    kategori: str | None = None,
    kaynak: str | None = None,
    q: str | None = None,
    baslangic: str | None = None,
    bitis: str | None = None,
    db: AsyncSession = Depends(get_db),
):
    result = await audit_controller.list_logs(
        db,
        page=page,
        kategori=kategori,
        kaynak=kaynak,
        q=q,
        baslangic=baslangic,
        bitis=bitis,
    )
    return templates.TemplateResponse(
        request,
        "admin/audit_logs/list.html",
        {
            "result": result,
            "categories": audit_controller.ACTION_CATEGORIES,
            "all_categories": {
                **audit_controller.ACTION_CATEGORIES,
                "other": audit_controller.OTHER_CATEGORY,
            },
            "categorize": audit_controller.categorize,
            "filters": {
                "kategori": kategori,
                "kaynak": kaynak,
                "q": q,
                "baslangic": baslangic,
                "bitis": bitis,
            },
        },
    )
