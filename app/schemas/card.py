"""Card schemas."""

from __future__ import annotations

import uuid
from datetime import datetime
from decimal import Decimal

from pydantic import BaseModel, Field


class CardTypeOut(BaseModel):
    """卡种信息返回。"""
    id: uuid.UUID
    name: str
    description: str | None = None
    price: Decimal
    image_url: str | None = None
    rarity: int
    lucky_base: int
    lucky_range: int
    stock_total: int
    stock_sold: int
    is_active: bool
    sort_order: int
    created_at: datetime
    duration_days: int = 0

    model_config = {"from_attributes": True}


class CardTypeListResponse(BaseModel):
    cards: list[CardTypeOut]


class LuckyCardOut(BaseModel):
    """幸运卡实例返回。"""
    id: uuid.UUID
    card_type: CardTypeOut | None = None
    status: str
    lucky_value: int | None = None
    lucky_hash: str | None = None
    created_at: datetime
    opened_at: datetime | None = None

    model_config = {"from_attributes": True}


class CreateOrderRequest(BaseModel):
    card_type_id: uuid.UUID
    quantity: int = Field(default=1, ge=1, le=100)
    remark: str | None = None


class CreateOrderResponse(BaseModel):
    order_id: uuid.UUID
    total_amount: Decimal
    pay_amount: Decimal
    status: str
    created_at: datetime


class PayOrderRequest(BaseModel):
    order_id: uuid.UUID
    pay_channel: str = "wechat"
