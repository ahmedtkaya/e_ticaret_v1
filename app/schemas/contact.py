from __future__ import annotations

from pydantic import BaseModel, ConfigDict, EmailStr, Field


class ContactMessageCreate(BaseModel):
    """Storefront iletisim formu giris dogrulamasi (CLAUDE.md Bolum 3).

    Bos/gecersiz girdiler controller'da yakalanip kullaniciya TR mesajla
    gosterilir. str_strip_whitespace ile bastaki/sondaki bosluklar temizlenir.
    """

    model_config = ConfigDict(str_strip_whitespace=True)

    name: str = Field(min_length=1, max_length=120)
    surname: str = Field(min_length=1, max_length=120)
    email: EmailStr
    phone: str = Field(min_length=5, max_length=40)
    subject: str = Field(min_length=1, max_length=200)
    message: str = Field(min_length=3, max_length=4000)
