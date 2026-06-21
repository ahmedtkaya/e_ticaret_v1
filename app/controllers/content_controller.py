"""Icerik (slider + story highlights) is mantigi.

Magaza tarafi okuma + admin tarafi CRUD (CLAUDE.md Bolum 6.1, 11).
"""
from __future__ import annotations

from fastapi import UploadFile
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import NotFoundError
from app.core.utils import save_image
from app.models.slider import Slider
from app.models.story import Story


# --- Magaza (okuma) ------------------------------------------------------
async def active_sliders(db: AsyncSession) -> list[Slider]:
    stmt = (
        select(Slider)
        .where(Slider.is_active.is_(True))
        .order_by(Slider.sort_order, Slider.id)
    )
    return list((await db.execute(stmt)).scalars().all())


async def active_stories(db: AsyncSession) -> list[Story]:
    stmt = (
        select(Story)
        .where(Story.is_active.is_(True))
        .order_by(Story.sort_order, Story.id)
    )
    return list((await db.execute(stmt)).scalars().all())


# --- Admin (CRUD) --------------------------------------------------------
async def list_sliders(db: AsyncSession) -> list[Slider]:
    return list((await db.execute(select(Slider).order_by(Slider.sort_order))).scalars().all())


async def list_stories(db: AsyncSession) -> list[Story]:
    return list((await db.execute(select(Story).order_by(Story.sort_order))).scalars().all())


async def create_slider(
    db: AsyncSession, *, title: str | None, link_url: str | None, sort_order: int, image: UploadFile
) -> Slider:
    url = await save_image(image, subdir="sliders")
    slider = Slider(title=title or None, image_url=url, link_url=link_url or None, sort_order=sort_order)
    db.add(slider)
    await db.commit()
    return slider


async def delete_slider(db: AsyncSession, slider_id: int) -> None:
    slider = await db.get(Slider, slider_id)
    if not slider:
        raise NotFoundError("Slider bulunamadi.")
    await db.delete(slider)
    await db.commit()


async def toggle_slider(db: AsyncSession, slider_id: int) -> None:
    slider = await db.get(Slider, slider_id)
    if not slider:
        raise NotFoundError("Slider bulunamadi.")
    slider.is_active = not slider.is_active
    await db.commit()


async def create_story(
    db: AsyncSession, *, title: str, link_url: str | None, sort_order: int, image: UploadFile
) -> Story:
    url = await save_image(image, subdir="stories")
    story = Story(title=title, image_url=url, link_url=link_url or None, sort_order=sort_order)
    db.add(story)
    await db.commit()
    return story


async def delete_story(db: AsyncSession, story_id: int) -> None:
    story = await db.get(Story, story_id)
    if not story:
        raise NotFoundError("Story bulunamadi.")
    await db.delete(story)
    await db.commit()


async def toggle_story(db: AsyncSession, story_id: int) -> None:
    story = await db.get(Story, story_id)
    if not story:
        raise NotFoundError("Story bulunamadi.")
    story.is_active = not story.is_active
    await db.commit()
