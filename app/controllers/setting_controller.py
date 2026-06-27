"""Ayar / key vault is mantigi.

iyzico anahtarlari Fernet ile sifrelenip 'settings' tablosunda saklanir
(CLAUDE.md Bolum 7.1). Degerler asla loglanmaz/frontend'e gonderilmez; UI'da
maskelenir. base_url IYZICO_ENV'e gore varsayilandir, ayar varsa ezer.
"""
from __future__ import annotations

import re
from decimal import Decimal, InvalidOperation

from fastapi import UploadFile
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core import crypto
from app.core.config import settings as app_settings
from app.core.utils import save_image
from app.models.setting import Setting
from app.models.user import User

# Bilinen iyzico anahtarlari (UI sirasi)
IYZICO_KEYS = {
    "iyzico_api_key": {"label": "iyzico API Key", "secret": True},
    "iyzico_secret_key": {"label": "iyzico Secret Key", "secret": True},
    "iyzico_base_url": {"label": "iyzico Base URL (opsiyonel)", "secret": False},
    "iyzico_callback_url": {"label": "Callback URL (HTTPS)", "secret": False},
}

# Ciro hedefi (dashboard ilerleme karti). Non-secret; settings tablosunda saklanir.
REVENUE_GOAL_KEY = "revenue_goal"
REVENUE_GOAL_DEFAULT = Decimal("4000000")

# Site logo ayar anahtarlari (non-secret; settings tablosunda saklanir).
# 'header' ve 'footer' iki ayri slot; footer bos ise storefront header'a duser.
LOGO_KEYS = {"header": "site_logo_header", "footer": "site_logo_footer"}

# Duyuru seridi (header ustu kayan serit) ayar anahtarlari (non-secret).
# Alan adi -> settings.key esleme. enabled "1"/"" olarak saklanir, renkler hex.
ANNOUNCEMENT_KEYS = {
    "enabled": "announcement_enabled",
    "text": "announcement_text",
    "bg_color": "announcement_bg_color",
    "text_color": "announcement_text_color",
}
ANNOUNCEMENT_DEFAULTS = {
    "enabled": False,
    "text": "",
    "bg_color": "#111827",
    "text_color": "#ffffff",
}

# Storefront arama butonu renkleri (non-secret). Yalnizca renk; metin/yapi sabit.
SEARCH_BUTTON_KEYS = {
    "bg_color": "search_button_bg_color",
    "text_color": "search_button_text_color",
}
SEARCH_BUTTON_DEFAULTS = {
    "bg_color": "#0f3d2e",
    "text_color": "#ffffff",
}

# Storefront footer renkleri (non-secret). 8 renk; degerler footer'da style/CSS
# degiskenlerine enjekte edildigi icin (Bolum 7) hep _normalize_color'dan gecer.
# social_bg_color simdilik rezerve (footer'da henuz sosyal ikon yok).
FOOTER_COLOR_KEYS = {
    "bg_color": "footer_bg_color",
    "bottom_bg_color": "footer_bottom_bg_color",
    "heading_color": "footer_heading_color",
    "link_color": "footer_link_color",
    "link_hover_color": "footer_link_hover_color",
    "muted_color": "footer_muted_color",
    "border_color": "footer_border_color",
    "social_bg_color": "footer_social_bg_color",
}
FOOTER_COLOR_DEFAULTS = {
    "bg_color": "#0b1220",
    "bottom_bg_color": "#060b16",
    "heading_color": "#e5e7eb",
    "link_color": "#94a3b8",
    "link_hover_color": "#ffffff",
    "muted_color": "#64748b",
    "border_color": "#1e293b",
    "social_bg_color": "#0f1a2e",
}
_HEX_COLOR_RE = re.compile(r"^#(?:[0-9a-fA-F]{3}|[0-9a-fA-F]{6})$")


def _normalize_color(value: str | None, fallback: str) -> str:
    """Sadece gecerli hex renk (#abc / #aabbcc) kabul eder; degilse fallback.

    Deger style attribute'una enjekte edildigi icin (Bolum 7) sunucu tarafinda
    dogrulanir; gecersiz/zararli girdi varsayilana duser.
    """
    value = (value or "").strip()
    return value if _HEX_COLOR_RE.match(value) else fallback


async def _get(db: AsyncSession, key: str) -> Setting | None:
    return (await db.execute(select(Setting).where(Setting.key == key))).scalar_one_or_none()


async def get_value(db: AsyncSession, key: str) -> str | None:
    row = await _get(db, key)
    if not row or not row.value_encrypted:
        return None
    try:
        return crypto.decrypt(row.value_encrypted)
    except ValueError:
        return None


async def set_value(
    db: AsyncSession, key: str, value: str, *, is_secret: bool, user: User | None = None
) -> None:
    row = await _get(db, key)
    encrypted = crypto.encrypt(value) if value else None
    if row:
        row.value_encrypted = encrypted
        row.is_secret = is_secret
        row.updated_by = user.id if user else None
    else:
        db.add(
            Setting(
                key=key,
                value_encrypted=encrypted,
                is_secret=is_secret,
                updated_by=user.id if user else None,
            )
        )
    await db.commit()


async def get_revenue_goal(db: AsyncSession) -> Decimal:
    """Ciro hedefini Decimal olarak dondurur; ayar yok/gecersizse varsayilan."""
    value = await get_value(db, REVENUE_GOAL_KEY)
    if not value:
        return REVENUE_GOAL_DEFAULT
    try:
        goal = Decimal(value)
    except (InvalidOperation, ValueError):
        return REVENUE_GOAL_DEFAULT
    return goal if goal > 0 else REVENUE_GOAL_DEFAULT


async def set_revenue_goal(
    db: AsyncSession, goal: Decimal, *, user: User | None = None
) -> None:
    """Ciro hedefini kaydeder (non-secret). Pozitif olmali."""
    await set_value(db, REVENUE_GOAL_KEY, str(goal), is_secret=False, user=user)


async def get_iyzico_config(db: AsyncSession) -> dict:
    """Cozulmus iyzico ayarlari (payment_controller / integrations kullanir)."""
    api_key = await get_value(db, "iyzico_api_key")
    secret_key = await get_value(db, "iyzico_secret_key")
    base_url = await get_value(db, "iyzico_base_url") or app_settings.iyzico_base_url
    callback_url = await get_value(db, "iyzico_callback_url")
    return {
        "api_key": api_key,
        "secret_key": secret_key,
        "base_url": base_url,
        "callback_url": callback_url,
    }


async def is_iyzico_ready(db: AsyncSession) -> bool:
    cfg = await get_iyzico_config(db)
    return bool(cfg["api_key"] and cfg["secret_key"])


async def masked_view(db: AsyncSession) -> dict:
    """UI gosterimi: secret degerler maskeli, digerleri acik."""
    out: dict[str, dict] = {}
    for key, meta in IYZICO_KEYS.items():
        value = await get_value(db, key)
        if value and meta["secret"]:
            display = crypto.mask(value)
        else:
            display = value or ""
        out[key] = {"label": meta["label"], "secret": meta["secret"], "display": display, "has_value": bool(value)}
    return out


# --- Site logosu --------------------------------------------------------
async def get_logos(db: AsyncSession) -> dict:
    """Header/footer logo URL'leri (ham; fallback uygulanmaz).

    Tek sorguda her iki slot'u ceker. Donen deger: {"header": url|None,
    "footer": url|None}. Storefront footer'da deger yoksa header'a duser
    (fallback template tarafinda).
    """
    out = {"header": None, "footer": None}
    rows = (
        await db.execute(select(Setting).where(Setting.key.in_(LOGO_KEYS.values())))
    ).scalars().all()
    by_key = {row.key: row for row in rows}
    for slot, key in LOGO_KEYS.items():
        row = by_key.get(key)
        if row and row.value_encrypted:
            try:
                out[slot] = crypto.decrypt(row.value_encrypted)
            except ValueError:
                out[slot] = None
    return out


async def set_logo(
    db: AsyncSession, *, slot: str, image: UploadFile, user: User | None = None
) -> str:
    """Logo gorselini yukler ve ilgili slot'un URL'ini kaydeder; URL doner."""
    if slot not in LOGO_KEYS:
        raise ValueError(f"Gecersiz logo slot: {slot}")
    url = await save_image(image, subdir="branding")
    await set_value(db, LOGO_KEYS[slot], url, is_secret=False, user=user)
    return url


async def clear_logo(db: AsyncSession, *, slot: str, user: User | None = None) -> None:
    """Slot'taki logoyu temizler (storefront varsayilan metin/ikona doner)."""
    if slot not in LOGO_KEYS:
        raise ValueError(f"Gecersiz logo slot: {slot}")
    await set_value(db, LOGO_KEYS[slot], "", is_secret=False, user=user)


# --- Duyuru seridi (header ustu kayan serit) ----------------------------
async def get_announcement(db: AsyncSession) -> dict:
    """Duyuru seridi ayarlari: {enabled: bool, text, bg_color, text_color}.

    Tek sorguda tum anahtarlari ceker; eksik/bozuk deger varsayilana duser.
    Storefront header'inin ustunde gosterilir (middleware -> context).
    """
    out = dict(ANNOUNCEMENT_DEFAULTS)
    rows = (
        await db.execute(select(Setting).where(Setting.key.in_(ANNOUNCEMENT_KEYS.values())))
    ).scalars().all()
    by_key = {row.key: row for row in rows}
    for field, key in ANNOUNCEMENT_KEYS.items():
        row = by_key.get(key)
        if not row or not row.value_encrypted:
            continue
        try:
            value = crypto.decrypt(row.value_encrypted)
        except ValueError:
            continue
        if field == "enabled":
            out[field] = value == "1"
        elif field in ("bg_color", "text_color"):
            out[field] = _normalize_color(value, ANNOUNCEMENT_DEFAULTS[field])
        else:
            out[field] = value
    return out


async def set_announcement(
    db: AsyncSession,
    *,
    enabled: bool,
    text: str,
    bg_color: str,
    text_color: str,
    user: User | None = None,
) -> None:
    """Duyuru seridi ayarlarini kaydeder (non-secret). Renkler hex'e zorlanir."""
    values = {
        "announcement_enabled": "1" if enabled else "",
        "announcement_text": (text or "").strip(),
        "announcement_bg_color": _normalize_color(bg_color, ANNOUNCEMENT_DEFAULTS["bg_color"]),
        "announcement_text_color": _normalize_color(text_color, ANNOUNCEMENT_DEFAULTS["text_color"]),
    }
    for key, value in values.items():
        await set_value(db, key, value, is_secret=False, user=user)


# --- Storefront arama butonu rengi --------------------------------------
async def get_search_button(db: AsyncSession) -> dict:
    """Arama butonu renkleri: {bg_color, text_color}.

    Tek sorguda tum anahtarlari ceker; eksik/bozuk deger varsayilana duser.
    Renkler header'da style attribute'una enjekte edildigi icin (Bolum 7)
    _normalize_color ile hex'e zorlanir. Middleware -> context ile header'a gider.
    """
    out = dict(SEARCH_BUTTON_DEFAULTS)
    rows = (
        await db.execute(select(Setting).where(Setting.key.in_(SEARCH_BUTTON_KEYS.values())))
    ).scalars().all()
    by_key = {row.key: row for row in rows}
    for field, key in SEARCH_BUTTON_KEYS.items():
        row = by_key.get(key)
        if not row or not row.value_encrypted:
            continue
        try:
            value = crypto.decrypt(row.value_encrypted)
        except ValueError:
            continue
        out[field] = _normalize_color(value, SEARCH_BUTTON_DEFAULTS[field])
    return out


async def set_search_button(
    db: AsyncSession,
    *,
    bg_color: str,
    text_color: str,
    user: User | None = None,
) -> None:
    """Arama butonu renklerini kaydeder (non-secret). Renkler hex'e zorlanir."""
    values = {
        "search_button_bg_color": _normalize_color(bg_color, SEARCH_BUTTON_DEFAULTS["bg_color"]),
        "search_button_text_color": _normalize_color(text_color, SEARCH_BUTTON_DEFAULTS["text_color"]),
    }
    for key, value in values.items():
        await set_value(db, key, value, is_secret=False, user=user)


# --- Storefront footer renkleri -----------------------------------------
async def get_footer_colors(db: AsyncSession) -> dict:
    """Footer renkleri: 8 alanli sozluk (bkz. FOOTER_COLOR_KEYS).

    Tek sorguda tum anahtarlari ceker; eksik/bozuk deger varsayilana duser.
    Renkler footer'da style/CSS degiskenlerine enjekte edildigi icin (Bolum 7)
    _normalize_color ile hex'e zorlanir. Middleware -> context ile footer'a gider.
    """
    out = dict(FOOTER_COLOR_DEFAULTS)
    rows = (
        await db.execute(select(Setting).where(Setting.key.in_(FOOTER_COLOR_KEYS.values())))
    ).scalars().all()
    by_key = {row.key: row for row in rows}
    for field, key in FOOTER_COLOR_KEYS.items():
        row = by_key.get(key)
        if not row or not row.value_encrypted:
            continue
        try:
            value = crypto.decrypt(row.value_encrypted)
        except ValueError:
            continue
        out[field] = _normalize_color(value, FOOTER_COLOR_DEFAULTS[field])
    return out


async def set_footer_colors(
    db: AsyncSession, *, user: User | None = None, **colors: str
) -> None:
    """Footer renklerini kaydeder (non-secret). Tum renkler hex'e zorlanir.

    `colors` FOOTER_COLOR_KEYS alan adlariyla gelir; bilinmeyen anahtar yok sayilir,
    eksik alan varsayilana duser.
    """
    for field, key in FOOTER_COLOR_KEYS.items():
        value = _normalize_color(colors.get(field), FOOTER_COLOR_DEFAULTS[field])
        await set_value(db, key, value, is_secret=False, user=user)
