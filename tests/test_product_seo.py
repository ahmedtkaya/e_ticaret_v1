"""Urun SEO alanlari: kayit, dogrulama (JSON-LD / canonical) ve varsayilanlar."""
from __future__ import annotations

import json
from decimal import Decimal

import pytest
from pydantic import ValidationError

from app.controllers import product_controller as pc
from app.core.templating import jsonld
from app.schemas.product import ProductCreate, ProductUpdate


async def _make_product(db, **kw):
    data = ProductCreate(name=kw.pop("name", "Urun"), price=Decimal("100.00"), stock=5, **kw)
    return await pc.create(db, data)


async def test_seo_alanlari_kaydedilir(db):
    product = await _make_product(
        db,
        seo_title="En Iyi Urun",
        seo_description="Kisa aciklama",
        seo_keywords="ayakkabi, spor",
        canonical_url="https://ornek.com/urun/en-iyi",
        structured_data='{"@type": "Product"}',
    )
    assert product.seo_title == "En Iyi Urun"
    assert product.seo_keywords == "ayakkabi, spor"
    assert json.loads(product.structured_data) == {"@type": "Product"}


async def test_bos_alanlar_none_olur(db):
    product = await _make_product(db, seo_title="   ", structured_data="")
    assert product.seo_title is None
    assert product.structured_data is None


async def test_gecersiz_jsonld_reddedilir():
    with pytest.raises(ValidationError) as exc:
        ProductCreate(name="Urun", price=Decimal("10"), structured_data="{bozuk json")
    assert "gecerli JSON" in str(exc.value)


async def test_jsonld_skaler_deger_reddedilir():
    with pytest.raises(ValidationError):
        ProductCreate(name="Urun", price=Decimal("10"), structured_data='"sadece metin"')


async def test_gecersiz_canonical_reddedilir():
    with pytest.raises(ValidationError):
        ProductCreate(name="Urun", price=Decimal("10"), canonical_url="ornek.com/urun")


async def test_meta_varsayilanlari_urunden_turer(db):
    product = await _make_product(db, name="Kirmizi Ayakkabi", description="A" * 300)
    assert product.meta_title == "Kirmizi Ayakkabi"
    assert product.meta_description == "A" * 160  # 160 karakterde kesilir


async def test_meta_seo_alanlarini_tercih_eder(db):
    product = await _make_product(db, name="Urun", seo_title="Ozel Baslik", seo_description="Ozel")
    assert product.meta_title == "Ozel Baslik"
    assert product.meta_description == "Ozel"


async def test_guncellemede_seo_alanlari_temizlenebilir(db):
    product = await _make_product(db, seo_title="Eski", seo_keywords="a, b")
    data = ProductUpdate(
        name=product.name, price=product.price, stock=product.stock, seo_title="", seo_keywords=""
    )
    updated = await pc.update(db, product.id, data)
    assert updated.seo_title is None
    assert updated.seo_keywords is None


def test_jsonld_filtresi_script_kacisi_yapar():
    # Admin panelinden gelen icerige </script> gomulup XSS yapilamamali.
    out = str(jsonld('{"name": "</script><img src=x onerror=alert(1)>"}'))
    assert "</script>" not in out
    assert "\\u003c" in out


def test_jsonld_filtresi_gecersiz_veride_bos_doner():
    assert str(jsonld("{bozuk")) == ""
    assert str(jsonld(None)) == ""
