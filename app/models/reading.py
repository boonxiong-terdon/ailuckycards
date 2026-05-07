"""LuckyReading model — AI生成的运势签文 + AI对话记录。"""

from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, Integer, String, Text, func
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base


class LuckyReading(Base):
    __tablename__ = "lucky_readings"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    card_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("lucky_cards.id"),
        nullable=True,  # nullable for chat-only records
    )
    reading_text: Mapped[str | None] = mapped_column(
        Text, nullable=True, comment="运势签文正文 / AI对话内容"
    )
    lucky_score: Mapped[int | None] = mapped_column(
        Integer, default=50, nullable=True, comment="幸运分 1-99"
    )
    poem: Mapped[str | None] = mapped_column(Text, nullable=True, comment="签诗(四句)")
    interpretation: Mapped[str | None] = mapped_column(
        Text, nullable=True, comment="白话解读"
    )
    category: Mapped[str | None] = mapped_column(
        String(16),
        default="fortune",
        nullable=True,
        comment="类型: fortune/love/career/wealth / chat",
    )
    ai_model: Mapped[str | None] = mapped_column(String(32), default="deepseek", nullable=True)
    # v0.4 — AI对话新增字段
    model_used: Mapped[str | None] = mapped_column(
        String(255), nullable=True, comment="使用的模型名"
    )
    prompt_tokens: Mapped[int] = mapped_column(
        Integer, default=0, nullable=False, comment="输入的 token 数"
    )
    completion_tokens: Mapped[int] = mapped_column(
        Integer, default=0, nullable=False, comment="输出的 token 数"
    )
    device_uuid: Mapped[str | None] = mapped_column(
        String(64), nullable=True, comment="设备标识，关联查询用"
    )
    is_user_message: Mapped[bool | None] = mapped_column(
        nullable=True, comment="True=用户消息, False=AI回复, None=运势签文"
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    lucky_card = relationship("LuckyCard", backref="reading")

    def __repr__(self) -> str:
        return f"<LuckyReading id={self.id} card={self.card_id}>"
