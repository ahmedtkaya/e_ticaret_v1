"""Admin blog yazisi yonetimi (CRUD + kapak gorseli + soft delete). Router ince."""
from __future__ import annotations

from fastapi import APIRouter, Depends, File, Form, Request, UploadFile, status
from fastapi.responses import RedirectResponse
from pydantic import ValidationError
from sqlalchemy.ext.asyncio import AsyncSession

from app.controllers import audit_controller, blog_controller
from app.core.database import get_db
from app.core.deps import require_admin, verify_csrf
from app.core.exceptions import AppError
from app.core.templating import templates
from app.models.user import User
from app.schemas.blog import BlogPostCreate, BlogPostUpdate

router = APIRouter()


@router.get("")
async def list_posts(
    request: Request,
    page: int = 1,
    q: str = "",
    kategori: str = "",
    durum: str = "",
    db: AsyncSession = Depends(get_db),
):
    result = await blog_controller.list_for_admin(
        db,
        page=page,
        q=q or None,
        category_id=int(kategori) if kategori else None,
        status=durum or None,
    )
    categories = await blog_controller.list_categories(db)
    return templates.TemplateResponse(
        request,
        "admin/blog/list.html",
        {
            "result": result,
            "categories": categories,
            "f": {"q": q, "kategori": kategori, "durum": durum},
        },
    )


@router.get("/yeni")
async def new_form(request: Request, db: AsyncSession = Depends(get_db)):
    categories = await blog_controller.list_categories(db)
    return templates.TemplateResponse(
        request, "admin/blog/form.html", {"categories": categories, "post": None}
    )


@router.post("/yeni")
async def create_post(
    request: Request,
    title: str = Form(...),
    body: str = Form(""),
    excerpt: str = Form(""),
    category_id: str = Form(""),
    cover: UploadFile = File(default=None),
    _: None = Depends(verify_csrf),
    admin: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
):
    try:
        data = BlogPostCreate(
            title=title,
            body=body,
            excerpt=excerpt or None,
            category_id=int(category_id) if category_id else None,
        )
        post = await blog_controller.create_post(db, data, cover=cover)
    except (ValidationError, AppError) as exc:
        categories = await blog_controller.list_categories(db)
        msg = exc.message if isinstance(exc, AppError) else "Lutfen baslik ve yazi alanlarini doldurun."
        return templates.TemplateResponse(
            request,
            "admin/blog/form.html",
            {"categories": categories, "post": None, "error": msg},
            status_code=status.HTTP_400_BAD_REQUEST,
        )
    await audit_controller.log(db, admin, "blog.create", "blog", post.id, {"title": post.title})
    return RedirectResponse("/admin/blog?ok=Blog yazisi olusturuldu", status_code=status.HTTP_303_SEE_OTHER)


@router.get("/{post_id}/duzenle")
async def edit_form(request: Request, post_id: int, db: AsyncSession = Depends(get_db)):
    post = await blog_controller.get_for_admin(db, post_id)
    categories = await blog_controller.list_categories(db)
    return templates.TemplateResponse(
        request, "admin/blog/form.html", {"categories": categories, "post": post}
    )


@router.post("/{post_id}/duzenle")
async def update_post(
    request: Request,
    post_id: int,
    title: str = Form(...),
    body: str = Form(""),
    excerpt: str = Form(""),
    category_id: str = Form(""),
    is_active: bool = Form(False),
    cover: UploadFile = File(default=None),
    _: None = Depends(verify_csrf),
    admin: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
):
    try:
        data = BlogPostUpdate(
            title=title,
            body=body,
            excerpt=excerpt or None,
            category_id=int(category_id) if category_id else None,
            is_active=is_active,
        )
        await blog_controller.update_post(db, post_id, data, cover=cover)
    except (ValidationError, AppError) as exc:
        post = await blog_controller.get_for_admin(db, post_id)
        categories = await blog_controller.list_categories(db)
        msg = exc.message if isinstance(exc, AppError) else "Lutfen baslik ve yazi alanlarini doldurun."
        return templates.TemplateResponse(
            request,
            "admin/blog/form.html",
            {"categories": categories, "post": post, "error": msg},
            status_code=status.HTTP_400_BAD_REQUEST,
        )
    await audit_controller.log(db, admin, "blog.update", "blog", post_id)
    return RedirectResponse("/admin/blog?ok=Blog yazisi guncellendi", status_code=status.HTTP_303_SEE_OTHER)


@router.post("/{post_id}/durum")
async def toggle_status(
    post_id: int,
    _: None = Depends(verify_csrf),
    admin: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
):
    new_state = await blog_controller.toggle_post_active(db, post_id)
    await audit_controller.log(db, admin, "blog.toggle_active", "blog", post_id, {"is_active": new_state})
    return RedirectResponse("/admin/blog?ok=Durum guncellendi", status_code=status.HTTP_303_SEE_OTHER)


@router.post("/{post_id}/sil")
async def soft_delete(
    post_id: int,
    _: None = Depends(verify_csrf),
    admin: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
):
    await blog_controller.soft_delete_post(db, post_id)
    await audit_controller.log(db, admin, "blog.soft_delete", "blog", post_id)
    return RedirectResponse("/admin/blog?ok=Blog yazisi pasiflestirildi", status_code=status.HTTP_303_SEE_OTHER)
