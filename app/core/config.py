"""Uygulama ayarlari (Pydantic Settings).

Tum yapilandirma ortam degiskenlerinden (.env) okunur. iyzico api/secret
anahtarlari BURADA DEGIL; admin panelden girilir ve DB'de sifreli durur
(bkz. CLAUDE.md Bolum 7.1, app/core/crypto.py, app/controllers/setting_controller.py).
"""
from __future__ import annotations

from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    # --- App ---
    APP_ENV: str = "development"
    SECRET_KEY: str = "change-me-jwt-secret"
    ENCRYPTION_KEY: str = ""  # Fernet master key; iyzico anahtarlarini sifreler

    # --- Database ---
    # Supabase baglanti dizesini kullanici .env'e girer (postgresql+asyncpg://...).
    DATABASE_URL: str = "postgresql+asyncpg://postgres:postgres@localhost:5432/ecommerce"
    DB_USE_PGBOUNCER: bool = False  # Supabase Transaction Pooler (6543) icin true
    DB_SSL_REQUIRE: bool = False    # Supabase'de true (SSL zorunlu)
    # Supabase pooler kendi (self-signed) CA'sini sunar; pooler'da false yapilir
    # (baglanti yine sifreli, yalnizca sertifika dogrulamasi kapanir).
    DB_SSL_VERIFY: bool = True
    DB_ECHO: bool = False

    # --- Redis (opsiyonel) ---
    REDIS_URL: str | None = None

    # --- Auth / Cookie ---
    JWT_ALGORITHM: str = "HS256"
    JWT_EXPIRE_MINUTES: int = 60 * 24 * 7  # 7 gun
    AUTH_COOKIE_NAME: str = "access_token"
    SESSION_COOKIE_NAME: str = "cart_session"
    CSRF_COOKIE_NAME: str = "csrf_token"

    # --- iyzico ---
    IYZICO_ENV: str = "sandbox"  # sandbox | production

    # ----------------------------------------------------------------
    @property
    def is_production(self) -> bool:
        return self.APP_ENV.lower() == "production"

    @property
    def cookie_secure(self) -> bool:
        """HTTPS zorunlu cookie bayragi. Yerelde (dev) kapali kalir."""
        return self.is_production

    @property
    def iyzico_base_url(self) -> str:
        """IYZICO_ENV'e gore varsayilan base URL.

        Admin ayarlarinda 'iyzico_base_url' tanimliysa setting_controller onu
        ezer; bu yalnizca varsayilandir (CLAUDE.md Bolum 5.2).
        """
        if self.IYZICO_ENV.lower() == "production":
            return "https://api.iyzipay.com"
        return "https://sandbox-api.iyzipay.com"


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
