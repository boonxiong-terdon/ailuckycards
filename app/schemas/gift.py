"""Gift schemas."""

from __future__ import annotations

import uuid
from datetime import datetime
from decimal import Decimal

from pydantic import BaseModel, Field


class GiftSendRequest(BaseModel):
    """赠送幸运卡请求。"""
    card_type_id: uuid.UUID
    receiver_openid: str = Field(..., description="收礼人微信openid")
    message: str | None = Field(None, max_length=200, description="附言")
    quantity: int = Field(default=1, ge=1, le=99)


class GiftSendResponse(BaseModel):
    gift_tx_id: uuid.UUID
    card_id: uuid.UUID
    status: str
    lucky_value: int
    lucky_hash: str
    message: str | None = None
    created_at: datetime


class GiftOpenRequest(BaseModel):
    """拆卡请求。"""
    gift_tx_id: uuid.UUID


class GiftOpenResponse(BaseModel):
    card_id: uuid.UUID
    card_type_name: str
    lucky_value: int
    lucky_hash: str
    reward_type: str | None = None
    reward_name: str | None = None
    reward_value: str | None = None


class GiftReceivedItem(BaseModel):
    """收到的礼物列表项。"""
    id: uuid.UUID
    sender_nickname: str | None = None
    card_type_name: str
    lucky_value: int | None = None
    status: str
    message: str | None = None
    created_at: datetime

    model_config = {"from_attributes": True}


class GiftReceivedListResponse(BaseModel):
    gifts: list[GiftReceivedItem]
    total: int
