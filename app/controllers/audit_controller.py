"""Denetim kaydi (audit log) yardimcisi.

Admin islemleri (urun silme, key guncelleme, siparis durumu...) buradan loglanir
(CLAUDE.md Bolum 4 audit_logs + 6.2). Gizli anahtar DEGERLERI asla loglanmaz.
"""
from __future__ import annotations

from datetime import datetime, time

from sqlalchemy import distinct, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.audit_log import AuditLog
from app.models.user import User

# --- Islem (action) kategorileri (CLAUDE.md Bolum 6.2) ---
# action string'i "entity.fiil" formatinda (orn. "product.soft_delete"). Fiildeki
# anahtar kelimelere gore renk/etiket atanir. Bu yapilandirma hem rozet hem istatistik
# hem de filtre icin TEK dogruluk kaynagidir; sira onemli (create -> update -> delete).
ACTION_CATEGORIES: dict[str, dict] = {
    "create": {"label": "Oluşturma", "color": "success", "icon": "plus-circle", "patterns": ["create", "add"]},
    "update": {"label": "Güncelleme", "color": "warning", "icon": "pencil-square", "patterns": ["update", "change", "set", "toggle"]},
    "delete": {"label": "Silme/İade", "color": "danger", "icon": "trash", "patterns": ["delete", "remove", "refund"]},
}
OTHER_CATEGORY: dict = {"label": "Diğer", "color": "secondary", "icon": "three-dots"}


def categorize(action: str) -> str:
    """action string'ini bir kategori anahtarina ('create'/'update'/'delete'/'other') esler."""
    a = action.lower()
    for key, cfg in ACTION_CATEGORIES.items():
        if any(p in a for p in cfg["patterns"]):
            return key
    return "other"


def _category_condition(key: str):
    """Bir kategori icin SQLAlchemy where kosulu (categorize() ile ayni mantik)."""
    if key == "other":
        all_patterns = [p for cfg in ACTION_CATEGORIES.values() for p in cfg["patterns"]]
        return ~or_(*[AuditLog.action.ilike(f"%{p}%") for p in all_patterns])
    cfg = ACTION_CATEGORIES.get(key)
    if not cfg:
        return None
    return or_(*[AuditLog.action.ilike(f"%{p}%") for p in cfg["patterns"]])


def _parse_date(value: str | None, *, end: bool = False) -> datetime | None:
    """'YYYY-MM-DD' string'ini datetime'a cevirir; gecersizse None (hata sizdirma — Bolum 7.3).

    end=True ise gun sonu (23:59:59) — bitis tarihi dahil olsun diye.
    """
    if not value:
        return None
    try:
        d = datetime.strptime(value.strip(), "%Y-%m-%d").date()
    except ValueError:
        return None
    return datetime.combine(d, time.max if end else time.min)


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


async def list_logs(
    db: AsyncSession,
    *,
    page: int = 1,
    per_page: int = 30,
    kategori: str | None = None,
    kaynak: str | None = None,
    q: str | None = None,
    baslangic: str | None = None,
    bitis: str | None = None,
) -> dict:
    """Denetim kayitlarini filtreli + sayfali listeler, istatistik kartlarini hesaplar.

    Filtreler: kategori (islem turu), kaynak (entity_type), q (serbest arama),
    baslangic/bitis (tarih araligi, 'YYYY-MM-DD'). AuditLog'da user relationship'i yok
    (CLAUDE.md Bolum 4 — sema degismez); kullanici email'leri ayri sorguyla eslenir.
    """
    # --- Base kosullar (kategori HARIC — kart sayilari bu filtreyi yansitir) ---
    base = []
    start_dt = _parse_date(baslangic)
    end_dt = _parse_date(bitis, end=True)
    if start_dt:
        base.append(AuditLog.created_at >= start_dt)
    if end_dt:
        base.append(AuditLog.created_at <= end_dt)
    if kaynak:
        base.append(AuditLog.entity_type == kaynak)
    if q:
        like = f"%{q.strip()}%"
        base.append(
            or_(
                AuditLog.action.ilike(like),
                AuditLog.entity_type.ilike(like),
                AuditLog.entity_id.ilike(like),
                AuditLog.ip_address.ilike(like),
            )
        )

    # --- Liste kosulu = base + (varsa) kategori ---
    conditions = list(base)
    cat_cond = _category_condition(kategori) if kategori else None
    if cat_cond is not None:
        conditions.append(cat_cond)

    total = (
        await db.execute(select(func.count()).select_from(AuditLog).where(*conditions))
    ).scalar_one()
    stmt = (
        select(AuditLog)
        .where(*conditions)
        .order_by(AuditLog.created_at.desc())
        .offset((page - 1) * per_page)
        .limit(per_page)
    )
    items = list((await db.execute(stmt)).scalars().all())

    # --- Istatistik kartlari (base filtre uzerinden, kategori bazinda count) ---
    stats: dict[str, int] = {
        "tum": (
            await db.execute(select(func.count()).select_from(AuditLog).where(*base))
        ).scalar_one()
    }
    for key in list(ACTION_CATEGORIES) + ["other"]:
        stats[key] = (
            await db.execute(
                select(func.count())
                .select_from(AuditLog)
                .where(*base, _category_condition(key))
            )
        ).scalar_one()

    # --- Kaynak (entity_type) listesi — dropdown icin (tum veri uzerinden) ---
    kaynaklar = [
        row[0]
        for row in (
            await db.execute(
                select(distinct(AuditLog.entity_type))
                .where(AuditLog.entity_type.isnot(None))
                .order_by(AuditLog.entity_type)
            )
        ).all()
    ]

    # --- Kullanici email eslemesi ---
    user_ids = {log.user_id for log in items if log.user_id}
    users: dict[int, str] = {}
    if user_ids:
        rows = (
            await db.execute(
                select(User.id, User.email).where(User.id.in_(user_ids))
            )
        ).all()
        users = {uid: email for uid, email in rows}

    pages = max(1, (total + per_page - 1) // per_page)
    return {
        "items": items,
        "total": total,
        "page": page,
        "pages": pages,
        "users": users,
        "stats": stats,
        "kaynaklar": kaynaklar,
    }
