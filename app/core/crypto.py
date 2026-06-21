"""Fernet ile simetrik sifreleme (iyzico key vault icin).

iyzico api/secret anahtarlari bu modul ile sifrelenip 'settings' tablosuna
yazilir, kullanilacagi an cozulur. Master key .env'de ENCRYPTION_KEY (CLAUDE.md
Bolum 7.1). Anahtarlar ASLA loglanmaz / frontend'e gonderilmez.
"""
from __future__ import annotations

from functools import lru_cache

from cryptography.fernet import Fernet, InvalidToken

from app.core.config import settings


@lru_cache
def _fernet() -> Fernet:
    key = settings.ENCRYPTION_KEY
    if not key:
        raise RuntimeError(
            "ENCRYPTION_KEY tanimli degil. Fernet key uretin: "
            "python -c \"from cryptography.fernet import Fernet; "
            "print(Fernet.generate_key().decode())\""
        )
    return Fernet(key.encode())


def encrypt(plaintext: str) -> str:
    """Duz metni sifreler, base64 string dondurur."""
    return _fernet().encrypt(plaintext.encode()).decode()


def decrypt(ciphertext: str) -> str:
    """Sifreli metni cozer. Bozuk/yanlis anahtar -> ValueError."""
    try:
        return _fernet().decrypt(ciphertext.encode()).decode()
    except InvalidToken as exc:  # pragma: no cover - savunma amacli
        raise ValueError("Sifre cozulemedi (gecersiz token veya anahtar).") from exc


def mask(value: str, visible: int = 4) -> str:
    """UI gosterimi icin maskeler: '****1234' (CLAUDE.md Bolum 7.1)."""
    if not value:
        return ""
    if len(value) <= visible:
        return "*" * len(value)
    return "*" * (len(value) - visible) + value[-visible:]
