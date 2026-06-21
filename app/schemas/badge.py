from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

# Inline stilde kullanilacagi icin renk girdisi #RRGGBB hex ile sinirli.
HEX_COLOR = r"^#[0-9A-Fa-f]{6}$"


class BadgeCreate(BaseModel):
    name: str = Field(min_length=1, max_length=60)
    bg_color: str = Field(default="#0d6efd", pattern=HEX_COLOR)
    text_color: str = Field(default="#ffffff", pattern=HEX_COLOR)
    icon: str | None = Field(default=None, max_length=40)
    position: Literal["start", "end"] = "start"
    sort_order: int = 0


class BadgeUpdate(BadgeCreate):
    is_active: bool = True


class BadgeRead(BaseModel):
    id: int
    name: str
    slug: str
    bg_color: str
    text_color: str
    icon: str | None = None
    image_url: str | None = None
    position: str
    sort_order: int
    is_active: bool

    model_config = {"from_attributes": True}
