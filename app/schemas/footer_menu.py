from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field, model_validator


class FooterMenuItemBase(BaseModel):
    label: str = Field(min_length=1, max_length=100)
    # "heading" = sutun basligi (ust seviye, hedefsiz); "category"/"page" = link.
    link_type: Literal["heading", "category", "page"]
    category_id: int | None = None
    page_id: int | None = None
    parent_id: int | None = None
    sort_order: int = 0

    @model_validator(mode="after")
    def _hedef_tutarli(self) -> "FooterMenuItemBase":
        # Hedef tipine gore ilgili FK zorunlu; digerleri temizlenir (tek dogruluk).
        if self.link_type == "heading":
            # Baslik ust seviye olmali; hedefi yoktur.
            if self.parent_id is not None:
                raise ValueError("Sutun basligi alt oge olamaz (ust seviye olmali)")
            self.category_id = None
            self.page_id = None
        elif self.link_type == "category":
            if not self.category_id:
                raise ValueError("Kategori secilmeli")
            if not self.parent_id:
                raise ValueError("Link bir sutuna baglanmali")
            self.page_id = None
        else:  # page
            if not self.page_id:
                raise ValueError("Sayfa secilmeli")
            if not self.parent_id:
                raise ValueError("Link bir sutuna baglanmali")
            self.category_id = None
        return self


class FooterMenuItemCreate(FooterMenuItemBase):
    pass


class FooterMenuItemUpdate(FooterMenuItemBase):
    is_active: bool = True


class FooterMenuItemRead(BaseModel):
    id: int
    label: str
    link_type: str
    category_id: int | None = None
    page_id: int | None = None
    parent_id: int | None = None
    sort_order: int
    is_active: bool

    model_config = {"from_attributes": True}
