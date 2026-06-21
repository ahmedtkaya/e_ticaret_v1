"""Iletisim sayfasi is mantigi: admin'den duzenlenebilir icerik ayarlari +
ziyaretci mesajlari (gelen kutusu).

- Ayarlar (baslik, adres, harita, konu listesi...) settings tablosunda
  NON-SECRET olarak saklanir (setting_controller.get_value/set_value
  primitive'leri; CLAUDE.md Bolum 7.1 — gizli olmayan icerik, Fernet yine
  kullanilir ama maskelenmez).
- Mesajlar contact_messages tablosunda; admin gelen kutusunda listelenir.
- Harita embed/yol tarifi URL'leri iframe/href'e enjekte edildigi icin
  sunucu tarafinda Google Haritalar host'una whitelist edilir (Bolum 7).
  Admin acik bir URL girmezse adresten otomatik turetilir.
"""
from __future__ import annotations

from urllib.parse import quote_plus

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.controllers.setting_controller import get_value, set_value
from app.models.contact_message import ContactMessage
from app.models.user import User
from app.schemas.contact import ContactMessageCreate

# Alan adi -> settings.key esleme (hepsi non-secret).
CONTACT_KEYS = {
    "title": "contact_title",
    "intro": "contact_intro",
    "address_title": "contact_address_title",
    "address": "contact_address",
    "phone": "contact_phone",
    "email": "contact_email",
    "map_embed": "contact_map_embed",
    "directions_url": "contact_directions_url",
    "subjects": "contact_subjects",
}

CONTACT_DEFAULTS = {
    "title": "BİZE YAZIN & DANIŞIN",
    "intro": (
        "Talebinizi aşağıya bırakınız. Mahremiyet içerisinde inceleyip "
        "size en kısa sürede dönüş yapacağız..."
    ),
    "address_title": "Adresimiz",
    "address": "",
    "phone": "",
    "email": "",
    "map_embed": "",
    "directions_url": "",
    "subjects": "Genel\nSiparişim Hakkında\nİade / Değişim\nÖneri / Şikayet",
}

# iframe src icin izinli (guvenli) Google Haritalar embed onekleri.
_MAP_EMBED_PREFIXES = (
    "https://www.google.com/maps/embed",
    "https://maps.google.com/maps?",
    "https://www.google.com/maps?",
)
# "Yol Tarifi Al" linki icin izinli Google Haritalar onekleri.
_DIRECTIONS_PREFIXES = (
    "https://www.google.com/maps",
    "https://maps.google.com",
    "https://maps.app.goo.gl/",
    "https://goo.gl/maps/",
)


def _safe_url(value: str | None, prefixes: tuple[str, ...]) -> str:
    """Yalnizca izinli oneklerden biriyle baslayan https URL'i kabul eder;
    aksi halde bos string doner (gecersiz/zararli girdi gosterilmez)."""
    value = (value or "").strip()
    return value if value.startswith(prefixes) else ""


def _derive_map_embed(address: str) -> str:
    """Adres metninden API anahtari gerektirmeyen embed harita URL'i uretir."""
    if not address.strip():
        return ""
    return f"https://maps.google.com/maps?q={quote_plus(address.strip())}&z=16&output=embed"


def _derive_directions(address: str) -> str:
    """Adres metninden Google Haritalar yol tarifi linki uretir."""
    if not address.strip():
        return ""
    return f"https://www.google.com/maps/dir/?api=1&destination={quote_plus(address.strip())}"


# --- Ayarlar (settings tablosu) -----------------------------------------
async def _get_raw(db: AsyncSession) -> dict[str, str]:
    """Kayitli ham ayarlar (yoksa varsayilan). Admin formu ve public bunu kullanir."""
    out = dict(CONTACT_DEFAULTS)
    for field, key in CONTACT_KEYS.items():
        value = await get_value(db, key)
        if value is not None:
            out[field] = value
    return out


async def get_settings(db: AsyncSession) -> dict[str, str]:
    """Admin duzenleme formu icin ham ayar degerleri."""
    return await _get_raw(db)


async def get_public(db: AsyncSession) -> dict:
    """Storefront /iletisim icin hazir ayarlar: konu listesi + guvenli/
    turetilmis harita ve yol tarifi URL'leri."""
    data = await _get_raw(db)
    data["subject_list"] = [s.strip() for s in data["subjects"].splitlines() if s.strip()]
    data["map_embed_url"] = _safe_url(data["map_embed"], _MAP_EMBED_PREFIXES) or _derive_map_embed(
        data["address"]
    )
    data["directions_link"] = _safe_url(
        data["directions_url"], _DIRECTIONS_PREFIXES
    ) or _derive_directions(data["address"])
    return data


async def save_settings(
    db: AsyncSession,
    *,
    title: str,
    intro: str,
    address_title: str,
    address: str,
    phone: str,
    email: str,
    map_embed: str,
    directions_url: str,
    subjects: str,
    user: User | None = None,
) -> None:
    """Iletisim ayarlarini kaydeder (non-secret). URL'ler whitelist'lenip
    saklanir; bos/gecersiz harita URL'i kaydedilmez (public'te adresten turetilir)."""
    values = {
        "contact_title": (title or "").strip() or CONTACT_DEFAULTS["title"],
        "contact_intro": (intro or "").strip(),
        "contact_address_title": (address_title or "").strip() or CONTACT_DEFAULTS["address_title"],
        "contact_address": (address or "").strip(),
        "contact_phone": (phone or "").strip(),
        "contact_email": (email or "").strip(),
        "contact_map_embed": _safe_url(map_embed, _MAP_EMBED_PREFIXES),
        "contact_directions_url": _safe_url(directions_url, _DIRECTIONS_PREFIXES),
        "contact_subjects": (subjects or "").strip() or CONTACT_DEFAULTS["subjects"],
    }
    for key, value in values.items():
        await set_value(db, key, value, is_secret=False, user=user)


# --- Mesajlar (contact_messages tablosu) --------------------------------
async def create_message(
    db: AsyncSession,
    *,
    name: str,
    surname: str,
    email: str,
    phone: str,
    subject: str,
    message: str,
) -> ContactMessage:
    """Form gonderimini dogrular ve kaydeder. Gecersizse ValidationError firlatir."""
    data = ContactMessageCreate(
        name=name,
        surname=surname,
        email=email,
        phone=phone,
        subject=subject,
        message=message,
    )
    msg = ContactMessage(
        name=data.name,
        surname=data.surname,
        email=str(data.email),
        phone=data.phone,
        subject=data.subject,
        message=data.message,
    )
    db.add(msg)
    await db.commit()
    await db.refresh(msg)
    return msg


async def list_messages(db: AsyncSession, *, limit: int = 100) -> list[ContactMessage]:
    """Gelen kutusu: en yeni mesajlar once."""
    stmt = select(ContactMessage).order_by(ContactMessage.created_at.desc()).limit(limit)
    return list((await db.execute(stmt)).scalars().all())


async def unread_count(db: AsyncSession) -> int:
    stmt = select(func.count(ContactMessage.id)).where(ContactMessage.is_read.is_(False))
    return int((await db.execute(stmt)).scalar_one())


async def mark_read(db: AsyncSession, message_id: int, *, read: bool = True) -> None:
    msg = await db.get(ContactMessage, message_id)
    if msg:
        msg.is_read = read
        await db.commit()


async def delete_message(db: AsyncSession, message_id: int) -> None:
    msg = await db.get(ContactMessage, message_id)
    if msg:
        await db.delete(msg)
        await db.commit()
