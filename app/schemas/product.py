from __future__ import annotations

import json
from decimal import Decimal

from pydantic import BaseModel, Field, field_validator


class _SeoFields(BaseModel):
    """Urun SEO alanlari (admin urun formundan gelir, hepsi opsiyonel).

    Bos string'ler None'a cevrilir; JSON-LD gecerli JSON olmak zorundadir,
    aksi halde magaza sayfasina bozuk bir script gomulurdu.
    """

    seo_title: str | None = Field(default=None, max_length=255)
    seo_description: str | None = Field(default=None, max_length=500)
    seo_keywords: str | None = Field(default=None, max_length=500)
    canonical_url: str | None = Field(default=None, max_length=500)
    structured_data: str | None = None

    @field_validator(
        "seo_title",
        "seo_description",
        "seo_keywords",
        "canonical_url",
        "structured_data",
        mode="before",
    )
    @classmethod
    def _blank_to_none(cls, v):
        if isinstance(v, str):
            v = v.strip()
            return v or None
        return v

    @field_validator("canonical_url")
    @classmethod
    def _check_url(cls, v: str | None) -> str | None:
        if v and not v.startswith(("http://", "https://", "/")):
            raise ValueError("Canonical URL 'https://' veya '/' ile baslamalidir.")
        return v

    @field_validator("structured_data")
    @classmethod
    def _check_json(cls, v: str | None) -> str | None:
        if v is None:
            return None
        try:
            parsed = json.loads(v)
        except ValueError:
            raise ValueError("Yapilandirilmis veri gecerli JSON olmalidir.") from None
        if not isinstance(parsed, (dict, list)):
            raise ValueError("Yapilandirilmis veri bir JSON nesnesi ya da dizisi olmalidir.")
        # Kanonik hale getir: sayfaya gomulmeden once tek bicimde saklanir.
        return json.dumps(parsed, ensure_ascii=False)


class ProductCreate(_SeoFields):
    name: str = Field(min_length=1, max_length=255)
    description: str | None = None
    price: Decimal = Field(gt=0, max_digits=12, decimal_places=2)
    stock: int = Field(ge=0, default=0)
    category_id: int | None = None
    sku: str | None = Field(default=None, max_length=64)
    is_featured: bool = False


class ProductUpdate(_SeoFields):
    name: str = Field(min_length=1, max_length=255)
    description: str | None = None
    price: Decimal = Field(gt=0, max_digits=12, decimal_places=2)
    stock: int = Field(ge=0)
    category_id: int | None = None
    sku: str | None = Field(default=None, max_length=64)
    is_featured: bool = False
    is_active: bool = True


class ProductRead(BaseModel):
    id: int
    name: str
    slug: str
    description: str | None = None
    price: Decimal
    stock: int
    category_id: int | None = None
    sku: str | None = None
    is_featured: bool
    is_active: bool
    seo_title: str | None = None
    seo_description: str | None = None
    seo_keywords: str | None = None
    canonical_url: str | None = None
    structured_data: str | None = None

    model_config = {"from_attributes": True}
