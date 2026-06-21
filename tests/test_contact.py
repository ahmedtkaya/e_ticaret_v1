"""Iletisim controller testleri: harita turetme/whitelist, ayar kaydi, mesaj akisi."""
from __future__ import annotations

import pytest
from pydantic import ValidationError

from app.controllers import contact_controller as cc


# --- Pure helpers (harita guvenligi / turetme) ---------------------------
def test_safe_url_accepts_google_maps_embed():
    url = "https://www.google.com/maps/embed?pb=abc"
    assert cc._safe_url(url, cc._MAP_EMBED_PREFIXES) == url


def test_safe_url_rejects_foreign_iframe():
    # Zararli/yabanci kaynak iframe src'ye enjekte edilemez -> bos doner.
    assert cc._safe_url("https://evil.example.com/x", cc._MAP_EMBED_PREFIXES) == ""
    assert cc._safe_url("javascript:alert(1)", cc._MAP_EMBED_PREFIXES) == ""


def test_derive_map_embed_from_address():
    embed = cc._derive_map_embed("Gebze Kocaeli")
    assert embed.startswith("https://maps.google.com/maps?q=")
    assert "output=embed" in embed
    assert "Gebze" in embed


def test_derive_empty_when_no_address():
    assert cc._derive_map_embed("   ") == ""
    assert cc._derive_directions("") == ""


# --- Ayarlar (settings tablosu) ------------------------------------------
async def test_defaults_when_unset(db):
    cfg = await cc.get_public(db)
    assert cfg["title"] == cc.CONTACT_DEFAULTS["title"]
    # Konu listesi varsayilandan parse edilir
    assert "Genel" in cfg["subject_list"]
    # Adres yokken harita da bos
    assert cfg["map_embed_url"] == ""


async def test_save_and_derive_map_from_address(db):
    await cc.save_settings(
        db,
        title="Bize Yazin",
        intro="merhaba",
        address_title="Magaza",
        address="Osman Yilmaz, Gebze/Kocaeli",
        phone="0500",
        email="a@b.com",
        map_embed="",  # bos -> adresten turetilmeli
        directions_url="",
        subjects="A\nB\nC",
    )
    cfg = await cc.get_public(db)
    assert cfg["title"] == "Bize Yazin"
    assert cfg["subject_list"] == ["A", "B", "C"]
    assert cfg["map_embed_url"].startswith("https://maps.google.com/maps?q=")
    assert cfg["directions_link"].startswith("https://www.google.com/maps/dir/")


async def test_save_strips_unsafe_map_embed(db):
    await cc.save_settings(
        db,
        title="X",
        intro="",
        address_title="",
        address="",
        phone="",
        email="",
        map_embed="https://evil.example.com/iframe",
        directions_url="https://evil.example.com/dir",
        subjects="",
    )
    raw = await cc.get_settings(db)
    # Gecersiz URL'ler saklanmaz
    assert raw["map_embed"] == ""
    assert raw["directions_url"] == ""


# --- Mesajlar -------------------------------------------------------------
async def test_create_message_and_unread_flow(db):
    msg = await cc.create_message(
        db,
        name="Ali",
        surname="Veli",
        email="ali@example.com",
        phone="05001112233",
        subject="Genel",
        message="Merhaba, bir sorum var.",
    )
    assert msg.id is not None
    assert msg.is_read is False
    assert msg.full_name == "Ali Veli"

    assert await cc.unread_count(db) == 1

    await cc.mark_read(db, msg.id)
    assert await cc.unread_count(db) == 0

    await cc.delete_message(db, msg.id)
    assert await cc.list_messages(db) == []


async def test_create_message_rejects_invalid(db):
    with pytest.raises(ValidationError):
        await cc.create_message(
            db, name="", surname="", email="not-an-email", phone="", subject="", message=""
        )
