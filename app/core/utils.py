"""Genel yardimcilar: slug, kimlik uretimi, gorsel yukleme.

Dosya yukleme uzanti/MIME/boyut dogrular, ismi sanitize eder (CLAUDE.md Bolum 7.3).
"""
from __future__ import annotations

import re
import secrets
import unicodedata
import uuid
from datetime import datetime, timezone
from pathlib import Path

from fastapi import UploadFile

from app.core.exceptions import AppError

UPLOAD_DIR = Path(__file__).resolve().parent.parent / "static" / "uploads"
ALLOWED_IMAGE_EXT = {".jpg", ".jpeg", ".png", ".webp", ".gif"}
ALLOWED_IMAGE_MIME = {"image/jpeg", "image/png", "image/webp", "image/gif"}
MAX_IMAGE_BYTES = 5 * 1024 * 1024  # 5 MB

_TR_MAP = str.maketrans("çğıöşüÇĞİÖŞÜ", "cgiosuCGIOSU")


def slugify(text: str) -> str:
    text = (text or "").translate(_TR_MAP)
    text = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode()
    text = re.sub(r"[^a-zA-Z0-9]+", "-", text).strip("-").lower()
    return text or secrets.token_hex(4)


def unique_slug(base: str) -> str:
    """Cakisma ihtimaline karsi kisa rastgele ek (DB unique kontrolu cagiranin isi)."""
    return f"{slugify(base)}-{secrets.token_hex(3)}"


def generate_order_number() -> str:
    ts = datetime.now(timezone.utc).strftime("%Y%m%d")
    return f"ORD-{ts}-{secrets.token_hex(4).upper()}"


def generate_conversation_id() -> str:
    return uuid.uuid4().hex


async def save_image(upload: UploadFile, subdir: str = "") -> str:
    """Yuklenen gorseli dogrular ve diske yazar; eristirilebilir URL doner.

    Donen deger: '/static/uploads/<...>'. Hata -> AppError (TR mesaj).
    """
    if not upload or not upload.filename:
        raise AppError("Gorsel secilmedi.")

    ext = Path(upload.filename).suffix.lower()
    if ext not in ALLOWED_IMAGE_EXT:
        raise AppError("Gecersiz dosya turu. Yalnizca JPG/PNG/WEBP/GIF yuklenebilir.")
    if upload.content_type not in ALLOWED_IMAGE_MIME:
        raise AppError("Gecersiz gorsel formati (MIME).")

    data = await upload.read()
    if len(data) > MAX_IMAGE_BYTES:
        raise AppError("Gorsel en fazla 5 MB olabilir.")
    if not data:
        raise AppError("Bos dosya yuklenemez.")

    target_dir = UPLOAD_DIR / subdir if subdir else UPLOAD_DIR
    target_dir.mkdir(parents=True, exist_ok=True)

    safe_name = f"{uuid.uuid4().hex}{ext}"  # ismi tamamen yeniden uret (sanitize)
    (target_dir / safe_name).write_bytes(data)

    rel = f"{subdir}/{safe_name}" if subdir else safe_name
    return f"/static/uploads/{rel}"
