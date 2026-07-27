"""Dashboard siparis haritasi: il cozumleme + gruplama."""
from __future__ import annotations

from decimal import Decimal

import pytest

from app.controllers import admin_controller
from app.core.geo import PROVINCES, resolve_city
from app.models.order import Order, OrderStatus


def _order(no: str, city: str | None, total: str, status=OrderStatus.paid, **extra) -> Order:
    address = None if city is None and not extra else {"city": city, **extra}
    return Order(
        order_number=no,
        status=status,
        subtotal=Decimal(total),
        total=Decimal(total),
        shipping_address=address,
    )


def test_tum_iller_kendine_cozulur():
    for province in PROVINCES:
        assert (resolve_city(province.name) or (None,))[0] == province.name


def test_veri_seti_butun():
    assert len(PROVINCES) == 81
    assert sum(len(p.districts) for p in PROVINCES) == 973
    # Koordinat il seviyesinde ZORUNLU (harita buna bagli)
    assert all(p.lat and p.lng for p in PROVINCES)
    assert all(p.districts for p in PROVINCES)


@pytest.mark.parametrize(
    "raw,expected",
    [
        ("İSTANBUL", "İstanbul"),
        ("istanbul", "İstanbul"),
        ("Istanbul", "İstanbul"),
        ("  şanlıurfa ", "Şanlıurfa"),
        ("URFA", "Şanlıurfa"),
        ("Afyon", "Afyonkarahisar"),
        ("K. Maraş", "Kahramanmaraş"),
        ("İçel", "Mersin"),
        ("İzmir / Karşıyaka", "İzmir"),
        ("Bursa Nilüfer", "Bursa"),
    ],
)
def test_yazim_varyantlari(raw, expected):
    assert (resolve_city(raw) or (None,))[0] == expected


@pytest.mark.parametrize("raw", ["Karşıyaka", "Berlin", "", "   ", None])
def test_taninmayan_sehirler(raw):
    # "Karsiyaka" prefix eslesmesiyle "Kars" sanilmamali.
    assert resolve_city(raw) is None


@pytest.mark.asyncio
async def test_siparisler_ile_gore_gruplanir(db):
    db.add_all(
        [
            _order("A1", "İstanbul", "100.00"),
            _order("A2", "istanbul", "50.00"),
            _order("A3", "Ankara", "70.00"),
        ]
    )
    await db.commit()

    result = await admin_controller.order_map_points(db)

    assert result["unresolved"] == 0
    assert result["total_mapped"] == 3
    # Cok siparisli il basta
    assert [p["city"] for p in result["points"]] == ["İstanbul", "Ankara"]
    ist = result["points"][0]
    assert ist["count"] == 2
    assert ist["total"] == Decimal("150.00")
    assert (round(ist["lat"], 2), round(ist["lng"], 2)) == (41.01, 28.98)


@pytest.mark.asyncio
async def test_pending_siparis_haritaya_girmez(db):
    db.add_all(
        [
            _order("B1", "Ankara", "10.00", status=OrderStatus.pending),
            _order("B2", "Ankara", "20.00", status=OrderStatus.delivered),
        ]
    )
    await db.commit()

    result = await admin_controller.order_map_points(db)
    assert result["total_mapped"] == 1
    assert result["points"][0]["total"] == Decimal("20.00")


@pytest.mark.asyncio
async def test_taninmayan_ve_adressiz_siparisler_sayilir(db):
    db.add_all(
        [
            _order("C1", "Berlin", "10.00"),
            _order("C2", None, "20.00"),
            _order("C3", "Bursa", "30.00"),
        ]
    )
    await db.commit()

    result = await admin_controller.order_map_points(db)
    assert result["unresolved"] == 2
    assert result["total_mapped"] == 1
    assert result["points"][0]["city"] == "Bursa"


@pytest.mark.asyncio
async def test_siparis_yoksa_bos_sonuc(db):
    result = await admin_controller.order_map_points(db)
    assert result == {"points": [], "unresolved": 0, "total_mapped": 0}


@pytest.mark.asyncio
async def test_saklanan_koordinat_kullanilir(db):
    # Dropdown'dan gelen siparis: koordinat adreste saklanir, isim cozumlemesi
    # yapilmamalidir.
    db.add(
        _order("D1", "İstanbul", "10.00", district="Kadıköy", latitude=40.99, longitude=29.03)
    )
    await db.commit()

    point = (await admin_controller.order_map_points(db))["points"][0]
    assert (point["lat"], point["lng"]) == (40.99, 29.03)


@pytest.mark.asyncio
async def test_eski_siparis_isimden_cozulur(db):
    # Koordinatsiz (dropdown oncesi) kayit -> il merkezine dusulur.
    db.add(_order("E1", "istanbul", "10.00"))
    await db.commit()

    point = (await admin_controller.order_map_points(db))["points"][0]
    assert point["city"] == "İstanbul"
    assert round(point["lat"], 1) == 41.0
