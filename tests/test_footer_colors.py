"""Footer renk ayarlari (admin > Footer Renkleri) testleri.

Renkler 'settings' tablosunda non-secret anahtarlar olarak saklanir
(setting_controller.FOOTER_COLOR_KEYS). Degerler footer'da style/CSS
degiskenlerine enjekte edildigi icin _normalize_color ile hex'e zorlanir:
gecersiz/eksik girdi varsayilana duser (Bolum 7).
"""
from __future__ import annotations

from app.controllers import setting_controller as sc


async def test_footer_colors_defaults_when_empty(db):
    # Hic ayar yokken get_footer_colors varsayilanlari doner.
    colors = await sc.get_footer_colors(db)
    assert colors == sc.FOOTER_COLOR_DEFAULTS


async def test_footer_colors_round_trip(db):
    await sc.set_footer_colors(
        db,
        bg_color="#101010",
        bottom_bg_color="#020202",
        heading_color="#abcdef",
        link_color="#123456",
        link_hover_color="#ffffff",
        muted_color="#777777",
        border_color="#333333",
        social_bg_color="#0a0a0a",
    )
    colors = await sc.get_footer_colors(db)
    assert colors["bg_color"] == "#101010"
    assert colors["bottom_bg_color"] == "#020202"
    assert colors["heading_color"] == "#abcdef"
    assert colors["social_bg_color"] == "#0a0a0a"


async def test_footer_colors_invalid_hex_falls_back(db):
    # Gecersiz / bos / zararli girdi varsayilana duser; kayit kirilmaz.
    await sc.set_footer_colors(
        db,
        bg_color="javascript:alert(1)",
        link_color="",
        heading_color="not-a-color",
    )
    colors = await sc.get_footer_colors(db)
    assert colors["bg_color"] == sc.FOOTER_COLOR_DEFAULTS["bg_color"]
    assert colors["link_color"] == sc.FOOTER_COLOR_DEFAULTS["link_color"]
    assert colors["heading_color"] == sc.FOOTER_COLOR_DEFAULTS["heading_color"]


async def test_footer_colors_accepts_short_hex(db):
    # _normalize_color hem #abc hem #aabbcc kabul eder.
    await sc.set_footer_colors(db, bg_color="#abc")
    colors = await sc.get_footer_colors(db)
    assert colors["bg_color"] == "#abc"
