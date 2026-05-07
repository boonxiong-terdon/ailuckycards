"""User schemas."""

from __future__ import annotations

import uuid
from datetime import datetime

from pydantic import BaseModel, Field


class WxLoginRequest(BaseModel):
    """微信登录请求。"""
    code: str = Field(..., description="微信临时登录code")
    nickname: str | None = Field(None, description="微信昵称")
    avatar_url: str | None = Field(None, description="头像URL")


class WxLoginResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user_id: uuid.UUID
    nickname: str | None = None
    avatar_url: str | None = None
    is_new_user: bool = False


class UserProfile(BaseModel):
    id: uuid.UUID
    nickname: str | None = None
    avatar_url: str | None = None
    lucky_value: int = 0
    total_gifts_received: int = 0
    total_gifts_sent: int = 0
    is_vip: bool = False
    created_at: datetime

    model_config = {"from_attributes": True}
