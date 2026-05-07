"""AI schemas."""

from __future__ import annotations

from pydantic import BaseModel, Field


class AILuckyAnalysisRequest(BaseModel):
    """AI幸运分析请求。"""
    card_type_id: str
    lucky_value: int
    lucky_hash: str


class AILuckyAnalysisResponse(BaseModel):
    """AI幸运分析返回(mock)。"""
    lucky_score: float = Field(..., ge=0, le=100)
    fortune_level: str  # 大吉/吉/中吉/小吉/末吉
    interpretation: str
    lucky_colors: list[str]
    lucky_directions: list[str]
    advice: str
