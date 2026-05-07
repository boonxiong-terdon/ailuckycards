"""AI Activation model — AI体验激活记录。"""

from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, String, Text, func
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base


class AIActivation(Base):
    __tablename__ = "ai_activations"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    card_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("lucky_cards.id"),
        nullable=False,
        unique=True,
    )
    user_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id"), nullable=True
    )
    device_uuid: Mapped[str | None] = mapped_column(
        String(64), nullable=True, comment="激活人设备标识"
    )
    activation_code: Mapped[str] = mapped_column(
        String(32), unique=True, nullable=False, comment="激活码"
    )
    status: Mapped[str] = mapped_column(
        String(16),
        default="pending",
        nullable=False,
        comment="pending/activated/expired",
    )
    activated_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    expires_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, comment="过期时间"
    )
    wx_contact: Mapped[str | None] = mapped_column(
        String(64), nullable=True, comment="激活人微信号"
    )
    remark: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    lucky_card = relationship("LuckyCard", backref="activation")

    def __repr__(self) -> str:
        return f"<AIActivation {self.activation_code} status={self.status}>"
