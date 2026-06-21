from __future__ import annotations

from pydantic import BaseModel, Field


class AddToCart(BaseModel):
    product_id: int
    quantity: int = Field(ge=1, le=999, default=1)


class UpdateCartItem(BaseModel):
    item_id: int
    quantity: int = Field(ge=0, le=999)
