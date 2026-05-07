"""Redemption model — 核销记录。"""

from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, String, Text, func
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base


class Redemption(Base):
    """核销记录 — 用户拆卡后，使用幸运值兑换奖品/权益。"""

    __tablename__ = "redemptions"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id"), nullable=False, index=True, comment="核销用户ID"
    )
    card_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("lucky_cards.id"), nullable=False, comment="关联幸运卡ID"
    )
    lucky_value: Mapped[int] = mapped_column(
        nullable=False, comment="核销时使用的幸运值"
    )
    reward_type: Mapped[str] = mapped_column(
        String(32), nullable=False, comment="奖品类型: coupon/goods/points/cash"
    )
    reward_name: Mapped[str] = mapped_column(
        String(128), nullable=False, comment="奖品名称"
    )
    reward_value: Mapped[str] = mapped_column(
        String(64), nullable=False, comment="奖品面值/数量"
    )
    status: Mapped[str] = mapped_column(
        String(16),
        default="pending",
        nullable=False,
        comment="状态: pending(待发放)/completed(已发放)/failed(失败)",
    )
    remark: Mapped[str | None] = mapped_column(
        Text, nullable=True, comment="备注"
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    completed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True, comment="完成时间"
    )

    user = relationship("User", back_populates="redemptions")

    def __repr__(self) -> str:
        return f"<Redemption {self.id} {self.reward_type} {self.lucky_value}>"
