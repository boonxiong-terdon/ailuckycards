"""User model."""

from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import Boolean, DateTime, Integer, String, Text, func
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base


class User(Base):
    __tablename__ = "users"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    openid: Mapped[str] = mapped_column(
        String(128), unique=True, nullable=False, index=True, comment="微信openid"
    )
    unionid: Mapped[str | None] = mapped_column(
        String(128), nullable=True, comment="微信unionid"
    )
    nickname: Mapped[str | None] = mapped_column(
        String(64), nullable=True, comment="微信昵称"
    )
    avatar_url: Mapped[str | None] = mapped_column(
        String(512), nullable=True, comment="头像URL"
    )
    phone: Mapped[str | None] = mapped_column(
        String(20), nullable=True, comment="手机号"
    )
    lucky_value: Mapped[int] = mapped_column(
        Integer, default=0, nullable=False, comment="累计幸运值"
    )
    total_gifts_received: Mapped[int] = mapped_column(
        Integer, default=0, nullable=False, comment="累计收卡数"
    )
    total_gifts_sent: Mapped[int] = mapped_column(
        Integer, default=0, nullable=False, comment="累计送卡数"
    )
    is_active: Mapped[bool] = mapped_column(
        Boolean, default=True, nullable=False
    )
    is_vip: Mapped[bool] = mapped_column(
        Boolean, default=False, nullable=False, comment="VIP标识"
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
    )

    # relationships
    cards = relationship("LuckyCard", back_populates="owner")
    sent_gifts = relationship(
        "GiftTransaction",
        foreign_keys="GiftTransaction.sender_id",
        back_populates="sender",
    )
    received_gifts = relationship(
        "GiftTransaction",
        foreign_keys="GiftTransaction.receiver_id",
        back_populates="receiver",
    )
    orders = relationship("Order", back_populates="user")
    redemptions = relationship("Redemption", back_populates="user")

    def __repr__(self) -> str:
        return f"<User {self.nickname or self.openid[:8]}>"
