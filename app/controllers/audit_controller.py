"""Denetim kaydi (audit log) yardimcisi.

Admin islemleri (urun silme, key guncelleme, siparis durumu...) buradan loglanir
(CLAUDE.md Bolum 4 audit_logs + 6.2). Gizli anahtar DEGERLERI asla loglanmaz.
"""
from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.audit_log import AuditLog
from app.models.user import User


async def log(
    db: AsyncSession,
    user: User | None,
    action: str,
    entity_type: str | None = None,
    entity_id: int | str | None = None,
    detail: dict | None = None,
    ip_address: str | None = None,
) -> None:
    entry = AuditLog(
        user_id=user.id if user else None,
        action=action,
        entity_type=entity_type,
        entity_id=str(entity_id) if entity_id is not None else None,
        detail=detail,
        ip_address=ip_address,
    )
    db.add(entry)
    await db.commit()


async def recent(db: AsyncSession, limit: int = 100) -> list[AuditLog]:
    stmt = select(AuditLog).order_by(AuditLog.created_at.desc()).limit(limit)
    return list((await db.execute(stmt)).scalars().all())
