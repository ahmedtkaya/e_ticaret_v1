from __future__ import annotations

from pydantic import BaseModel, Field, model_validator

from app.core import geo
from app.core.exceptions import AppError


class CheckoutInfo(BaseModel):
    """Checkout adres/alici bilgisi (iyzico buyer + address icin).

    `city`/`district` checkout formunda dropdown'dan gelir ama POST forge
    edilebilir; bu yuzden cift sunucuda `geo` ile dogrulanir ve kanonik yazima
    cevrilir. Koordinat FORMDAN ALINMAZ — dogrulanmis ilin merkez koordinati
    sunucuda yazilir (bkz. geo.resolve_location).
    """

    full_name: str = Field(min_length=2, max_length=120)
    phone: str = Field(min_length=7, max_length=32)
    identity_number: str = Field(min_length=5, max_length=20)  # iyzico identityNumber
    email: str
    address: str = Field(min_length=5, max_length=400)
    city: str = Field(min_length=2, max_length=80)
    district: str = Field(min_length=2, max_length=80)
    country: str = Field(default="Türkiye", max_length=80)
    zip_code: str | None = Field(default=None, max_length=20)
    # Formdan gelse bile validator tarafindan uzerine yazilir.
    latitude: float | None = None
    longitude: float | None = None

    @model_validator(mode="after")
    def _resolve_location(self) -> "CheckoutInfo":
        hit = geo.resolve_location(self.city, self.district)
        if hit is None:
            raise AppError("Lutfen listeden gecerli bir il ve ilce secin.")
        self.city = hit["city"]
        self.district = hit["district"]
        self.latitude = hit["latitude"]
        self.longitude = hit["longitude"]
        return self

    def as_iyzico_address(self) -> dict:
        """iyzico address objesi — SADECE iyzico'nun bekledigi alanlar.

        iyzico istegi katidir (CLAUDE.md Bolum 5); bilinmeyen alan eklenmez.
        Ilce, iyzico'da ayri alan olmadigi icin adres metnine eklenir.
        """
        return {
            "contactName": self.full_name,
            "address": f"{self.address} ({self.district})",
            "city": self.city,
            "country": self.country,
            "zipCode": self.zip_code or "",
        }

    def as_stored_address(self) -> dict:
        """DB'ye yazilan adres: iyzico alanlari + ilce ve koordinat.

        Koordinat siparisle birlikte saklanir ki admin haritasi okuma aninda
        yeniden isim cozumlemesi yapmasin.
        """
        return {
            "contactName": self.full_name,
            "address": self.address,
            "city": self.city,
            "district": self.district,
            "country": self.country,
            "zipCode": self.zip_code or "",
            "latitude": self.latitude,
            "longitude": self.longitude,
        }
