"""GiftTransaction model — 送礼记录。"""

from __future__ import annotations

import uuid
from datetime import datetime
from decimal import Decimal

from sqlalchemy import DateTime, ForeignKey, Integer, Numeric, String, Text, func
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base


class GiftTransaction(Base):
    """送礼记录 — 记录A用户购买并赠送幸运卡给B用户。"""

    __tablename__ = "gift_transactions"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    sender_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id"), nullable=False, index=True, comment="送礼人ID"
    )
    receiver_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id"), nullable=False, index=True, comment="收礼人ID"
    )
    card_type_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("card_types.id"), nullable=False, comment="卡种ID"
    )
    card_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("lucky_cards.id"), nullable=True, unique=True, comment="关联幸运卡ID"
    )
    order_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("orders.id"), nullable=True, comment="关联订单ID"
    )
    lucky_value: Mapped[int | None] = mapped_column(
        Integer, nullable=True, comment="注入的幸运值"
    )
    lucky_hash: Mapped[str | None] = mapped_column(
        String(64), nullable=True, comment="幸运值SHA256哈希",
    )
    device_uuid: Mapped[str | None] = mapped_column(\
        String(64), nullable=True, comment="用户设备标识")
    status: Mapped[str] = mapped_column(
        String(16),
        default="pending",
        nullable=False,
        comment="状态: pending(待接收)/opened(已拆看)/expired(已过期)",
    )
    message: Mapped[str | None] = mapped_column(
        String(200), nullable=True, comment="送礼附言"
    )
    opened_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True, comment="收礼人拆看时间"
    )
    expired_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True, comment="过期时间"
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    # relationships
    sender = relationship(
        "User", foreign_keys=[sender_id], back_populates="sent_gifts"
    )
    receiver = relationship(
        "User", foreign_keys=[receiver_id], back_populates="received_gifts"
    )
    card = relationship("LuckyCard", back_populates="gift_tx", uselist=False)
    card_type = relationship("CardType", lazy="joined")

    def __repr__(self) -> str:
        return f"<GiftTx {self.id} {self.sender_id}→{self.receiver_id}>"
