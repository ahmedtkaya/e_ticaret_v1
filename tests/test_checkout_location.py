"""Checkout il/ilce dogrulamasi + adres ayrimi (iyzico vs DB)."""
from __future__ import annotations

import pytest

from app.core import geo
from app.core.exceptions import AppError
from app.schemas.order import CheckoutInfo

BASE = dict(
    full_name="Ahmet Kaya",
    phone="+905551112233",
    identity_number="12345678901",
    email="a@b.c",
    address="Ornek Mah. Test Sok. No:1",
)


def _info(**over) -> CheckoutInfo:
    return CheckoutInfo(**{**BASE, "city": "İstanbul", "district": "Kadıköy", **over})


def test_kanonik_yazima_cevrilir():
    info = _info(city="istanbul", district="kadikoy")
    assert (info.city, info.district) == ("İstanbul", "Kadıköy")


def test_koordinat_sunucuda_yazilir():
    info = _info()
    province = geo.find_province("İstanbul")
    assert (info.latitude, info.longitude) == (province.lat, province.lng)


def test_koordinat_formdan_alinmaz():
    # Istemci koordinat gondermeye calisirsa yok sayilir (forge korumasi).
    info = CheckoutInfo(**BASE, city="İstanbul", district="Kadıköy",
                        latitude=0.0, longitude=0.0)
    assert (info.latitude, info.longitude) != (0.0, 0.0)


@pytest.mark.parametrize(
    "city,district",
    [
        ("İstanbul", "Çankaya"),   # ilce baska ile ait
        ("İstanbul", "YokBoyle"),
        ("Berlin", "Mitte"),
        ("İstanbul", ""),
    ],
)
def test_gecersiz_il_ilce_reddedilir(city, district):
    with pytest.raises((AppError, ValueError)):
        _info(city=city, district=district)


def test_iyzico_adresi_yalnizca_beklenen_alanlari_icerir():
    # iyzico istegi kati; bilinmeyen alan gonderilmez (CLAUDE.md Bolum 5).
    address = _info().as_iyzico_address()
    assert set(address) == {"contactName", "address", "city", "country", "zipCode"}
    assert "latitude" not in address and "district" not in address
    # Ilce iyzico'da ayri alan olmadigi icin adres metnine eklenir
    assert "Kadıköy" in address["address"]


def test_saklanan_adres_ilce_ve_koordinat_icerir():
    address = _info().as_stored_address()
    assert address["district"] == "Kadıköy"
    assert address["latitude"] and address["longitude"]
    assert address["city"] == "İstanbul"


def test_tum_illerin_ilk_ilcesi_dogrulanir():
    for province in geo.PROVINCES:
        info = _info(city=province.name, district=province.districts[0])
        assert info.city == province.name
        assert (info.latitude, info.longitude) == (province.lat, province.lng)


def test_dropdown_verisi_sablon_icin_hazir():
    mapping = geo.districts_by_province()
    assert len(mapping) == 81
    assert mapping["İstanbul"][0] == "Adalar"
    # Anahtar sirasi plaka kodu sirasi
    assert list(mapping)[0] == "Adana"
