"""Admin dashboard: ozet kartlar + son siparisler + dusuk stok."""
from __future__ import annotations

from fastapi import APIRouter, Depends, Request
from sqlalchemy.ext.asyncio import AsyncSession

from app.controllers import admin_controller
from app.core.database import get_db
from app.core.templating import templates

router = APIRouter()


@router.get("")
async def dashboard(request: Request, db: AsyncSession = Depends(get_db)):
    stats = await admin_controller.dashboard_stats(db)
    return templates.TemplateResponse(
        request, "admin/dashboard.html", {"stats": stats}
    )
