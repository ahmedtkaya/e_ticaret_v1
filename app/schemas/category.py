from __future__ import annotations

from pydantic import BaseModel, Field


class CategoryCreate(BaseModel):
    name: str = Field(min_length=1, max_length=150)
    parent_id: int | None = None
    sort_order: int = 0


class CategoryUpdate(BaseModel):
    name: str = Field(min_length=1, max_length=150)
    parent_id: int | None = None
    sort_order: int = 0
    is_active: bool = True


class CategoryRead(BaseModel):
    id: int
    name: str
    slug: str
    parent_id: int | None = None
    sort_order: int
    is_active: bool

    model_config = {"from_attributes": True}
