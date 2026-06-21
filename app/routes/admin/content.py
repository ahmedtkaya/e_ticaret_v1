"""Admin icerik yonetimi: slider banner'lari + story highlights."""
from __future__ import annotations

from fastapi import APIRouter, Depends, File, Form, Request, UploadFile, status
from fastapi.responses import RedirectResponse
from sqlalchemy.ext.asyncio import AsyncSession

from app.controllers import audit_controller, content_controller
from app.core.database import get_db
from app.core.deps import require_admin, verify_csrf
from app.core.exceptions import AppError
from app.core.templating import templates
from app.models.user import User

router = APIRouter()


@router.get("")
async def content_page(request: Request, db: AsyncSession = Depends(get_db)):
    sliders = await content_controller.list_sliders(db)
    stories = await content_controller.list_stories(db)
    return templates.TemplateResponse(
        request, "admin/content/index.html", {"sliders": sliders, "stories": stories}
    )


# --- Slider --------------------------------------------------------------
@router.post("/slider/yeni")
async def create_slider(
    request: Request,
    title: str = Form(""),
    link_url: str = Form(""),
    sort_order: int = Form(0),
    image: UploadFile = File(...),
    _: None = Depends(verify_csrf),
    admin: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
):
    try:
        await content_controller.create_slider(
            db, title=title, link_url=link_url, sort_order=sort_order, image=image
        )
    except AppError as exc:
        return RedirectResponse(f"/admin/icerik?err={exc.message}", status_code=status.HTTP_303_SEE_OTHER)
    await audit_controller.log(db, admin, "content.slider.create", "slider")
    return RedirectResponse("/admin/icerik?ok=Slider eklendi", status_code=status.HTTP_303_SEE_OTHER)


@router.post("/slider/{slider_id}/durum")
async def toggle_slider(slider_id: int, _: None = Depends(verify_csrf), db: AsyncSession = Depends(get_db)):
    await content_controller.toggle_slider(db, slider_id)
    return RedirectResponse("/admin/icerik", status_code=status.HTTP_303_SEE_OTHER)


@router.post("/slider/{slider_id}/sil")
async def delete_slider(slider_id: int, _: None = Depends(verify_csrf), db: AsyncSession = Depends(get_db)):
    await content_controller.delete_slider(db, slider_id)
    return RedirectResponse("/admin/icerik?ok=Slider silindi", status_code=status.HTTP_303_SEE_OTHER)


# --- Story ---------------------------------------------------------------
@router.post("/story/yeni")
async def create_story(
    request: Request,
    title: str = Form(...),
    link_url: str = Form(""),
    sort_order: int = Form(0),
    image: UploadFile = File(...),
    _: None = Depends(verify_csrf),
    admin: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
):
    try:
        await content_controller.create_story(
            db, title=title, link_url=link_url, sort_order=sort_order, image=image
        )
    except AppError as exc:
        return RedirectResponse(f"/admin/icerik?err={exc.message}", status_code=status.HTTP_303_SEE_OTHER)
    await audit_controller.log(db, admin, "content.story.create", "story")
    return RedirectResponse("/admin/icerik?ok=Story eklendi", status_code=status.HTTP_303_SEE_OTHER)


@router.post("/story/{story_id}/durum")
async def toggle_story(story_id: int, _: None = Depends(verify_csrf), db: AsyncSession = Depends(get_db)):
    await content_controller.toggle_story(db, story_id)
    return RedirectResponse("/admin/icerik", status_code=status.HTTP_303_SEE_OTHER)


@router.post("/story/{story_id}/sil")
async def delete_story(story_id: int, _: None = Depends(verify_csrf), db: AsyncSession = Depends(get_db)):
    await content_controller.delete_story(db, story_id)
    return RedirectResponse("/admin/icerik?ok=Story silindi", status_code=status.HTTP_303_SEE_OTHER)
