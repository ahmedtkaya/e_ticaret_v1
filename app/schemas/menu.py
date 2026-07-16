from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field, model_validator


class MenuItemBase(BaseModel):
    label: str = Field(min_length=1, max_length=100)
    link_type: Literal["category", "page", "blog"]
    category_id: int | None = None
    page_id: int | None = None
    parent_id: int | None = None
    sort_order: int = 0

    @model_validator(mode="after")
    def _hedef_tutarli(self) -> "MenuItemBase":
        # Hedef tipine gore ilgili FK zorunlu; digeri temizlenir (tek dogruluk).
        if self.link_type == "category":
            if not self.category_id:
                raise ValueError("Kategori secilmeli")
            self.page_id = None
        elif self.link_type == "blog":
            # Blog listesine (/blog) sabit link; hedef FK gerekmez.
            self.category_id = None
            self.page_id = None
        else:  # page
            if not self.page_id:
                raise ValueError("Sayfa secilmeli")
            self.category_id = None
        return self


class MenuItemCreate(MenuItemBase):
    pass


class MenuItemUpdate(MenuItemBase):
    is_active: bool = True


class MenuItemRead(BaseModel):
    id: int
    label: str
    link_type: str
    category_id: int | None = None
    page_id: int | None = None
    parent_id: int | None = None
    sort_order: int
    is_active: bool

    model_config = {"from_attributes": True}
