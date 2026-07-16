from __future__ import annotations

from pydantic import BaseModel, Field


# --- Blog kategorisi ----------------------------------------------------
class BlogCategoryCreate(BaseModel):
    name: str = Field(min_length=1, max_length=150)
    sort_order: int = 0


class BlogCategoryUpdate(BaseModel):
    name: str = Field(min_length=1, max_length=150)
    sort_order: int = 0
    is_active: bool = True


class BlogCategoryRead(BaseModel):
    id: int
    name: str
    slug: str
    sort_order: int
    is_active: bool

    model_config = {"from_attributes": True}


# --- Blog yazisi --------------------------------------------------------
class BlogPostCreate(BaseModel):
    title: str = Field(min_length=1, max_length=255)
    body: str = Field(min_length=1)
    excerpt: str | None = Field(default=None, max_length=500)
    category_id: int | None = None


class BlogPostUpdate(BaseModel):
    title: str = Field(min_length=1, max_length=255)
    body: str = Field(min_length=1)
    excerpt: str | None = Field(default=None, max_length=500)
    category_id: int | None = None
    is_active: bool = True


class BlogPostRead(BaseModel):
    id: int
    title: str
    slug: str
    body: str
    excerpt: str | None = None
    cover_image: str | None = None
    category_id: int | None = None
    is_active: bool

    model_config = {"from_attributes": True}
