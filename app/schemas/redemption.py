"""Redemption schemas."""

from __future__ import annotations

import uuid
from datetime import datetime

from pydantic import BaseModel


class RedeemConfirmRequest(BaseModel):
    card_id: uuid.UUID


class RedeemConfirmResponse(BaseModel):
    redemption_id: uuid.UUID
    card_id: uuid.UUID
    lucky_value: int
    reward_type: str
    reward_name: str
    reward_value: str
    status: str
    created_at: datetime


class RedemptionRecord(BaseModel):
    id: uuid.UUID
    card_id: uuid.UUID
    lucky_value: int
    reward_type: str
    reward_name: str
    reward_value: str
    status: str
    created_at: datetime
    completed_at: datetime | None = None

    model_config = {"from_attributes": True}


class RedemptionListResponse(BaseModel):
    items: list[RedemptionRecord]
    total: int
