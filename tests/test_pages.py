"""Statik icerik sayfalari (Site Yonetimi) testleri."""
from __future__ import annotations

import pytest

from app.controllers import page_controller as pc
from app.core.exceptions import AppError, NotFoundError


async def test_ensure_default_pages_idempotent(db):
    await pc.ensure_default_pages(db)
    first = await pc.list_all(db)
    assert len(first) == len(pc.DEFAULT_PAGES)
    slugs = {p.slug for p in first}
    assert {"hakkimizda", "iletisim", "mesafeli-satis-sozlesmesi"} <= slugs

    # Ikinci cagri yeni kayit eklememeli (idempotent).
    await pc.ensure_default_pages(db)
    second = await pc.list_all(db)
    assert len(second) == len(first)


async def test_ensure_does_not_overwrite_existing_content(db):
    await pc.ensure_default_pages(db)
    page = await pc.get_active_by_slug(db, "hakkimizda")
    await pc.update(
        db, page.id, title=page.title, content="ozel metin", sort_order=page.sort_order, is_active=True
    )
    await pc.ensure_default_pages(db)
    again = await pc.get_active_by_slug(db, "hakkimizda")
    assert again.content == "ozel metin"


async def test_footer_links_only_active_and_ordered(db):
    await pc.ensure_default_pages(db)
    # Iletisim'i pasiflestir -> footer'da gorunmemeli.
    iletisim = await pc.get_active_by_slug(db, "iletisim")
    await pc.toggle_active(db, iletisim.id)

    links = await pc.footer_links(db)
    slugs = [p.slug for p in links]
    assert "iletisim" not in slugs
    # sort_order'a gore sirali (hakkimizda=10 < mesafeli=30)
    assert slugs == ["hakkimizda", "mesafeli-satis-sozlesmesi"]


async def test_get_active_by_slug_inactive_raises_404(db):
    await pc.ensure_default_pages(db)
    page = await pc.get_active_by_slug(db, "iletisim")
    await pc.toggle_active(db, page.id)
    with pytest.raises(NotFoundError):
        await pc.get_active_by_slug(db, "iletisim")


async def test_create_generates_unique_slug(db):
    p1 = await pc.create(db, title="Kargo Bilgisi", content="x")
    p2 = await pc.create(db, title="Kargo Bilgisi", content="y")
    assert p1.slug == "kargo-bilgisi"
    assert p2.slug == "kargo-bilgisi-2"


async def test_create_requires_title(db):
    with pytest.raises(AppError):
        await pc.create(db, title="   ", content="x")


async def test_default_page_cannot_be_deleted(db):
    await pc.ensure_default_pages(db)
    page = await pc.get_active_by_slug(db, "hakkimizda")
    with pytest.raises(AppError):
        await pc.delete(db, page.id)


async def test_custom_page_can_be_deleted(db):
    p = await pc.create(db, title="Sik Sorulan Sorular", content="x")
    await pc.delete(db, p.id)
    with pytest.raises(NotFoundError):
        await pc.get_by_id(db, p.id)


async def test_system_page_slug_is_stable_on_update(db):
    await pc.ensure_default_pages(db)
    page = await pc.get_active_by_slug(db, "hakkimizda")
    updated = await pc.update(
        db, page.id, title="Biz Kimiz", content="...", sort_order=5, is_active=True
    )
    # Sistem sayfasinin slug'i baslik degisse de sabit kalir.
    assert updated.slug == "hakkimizda"
    assert updated.title == "Biz Kimiz"


async def test_custom_page_slug_follows_title(db):
    p = await pc.create(db, title="Ilk Baslik", content="x")
    assert p.slug == "ilk-baslik"
    updated = await pc.update(
        db, p.id, title="Yeni Baslik", content="x", sort_order=0, is_active=True
    )
    assert updated.slug == "yeni-baslik"
