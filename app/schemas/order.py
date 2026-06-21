from __future__ import annotations

from pydantic import BaseModel, Field


class CheckoutInfo(BaseModel):
    """Checkout adres/alici bilgisi (iyzico buyer + address icin)."""

    full_name: str = Field(min_length=2, max_length=120)
    phone: str = Field(min_length=7, max_length=32)
    identity_number: str = Field(min_length=5, max_length=20)  # iyzico identityNumber
    email: str
    address: str = Field(min_length=5, max_length=400)
    city: str = Field(min_length=2, max_length=80)
    country: str = Field(default="Turkiye", max_length=80)
    zip_code: str | None = Field(default=None, max_length=20)

    def as_address(self) -> dict:
        return {
            "contactName": self.full_name,
            "address": self.address,
            "city": self.city,
            "country": self.country,
            "zipCode": self.zip_code or "",
        }
