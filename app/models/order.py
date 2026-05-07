"""Order model — 购买卡片的订单。"""

from __future__ import annotations

import uuid
from datetime import datetime
from decimal import Decimal

from sqlalchemy import DateTime, ForeignKey, Integer, Numeric, String, Text, func
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base


class Order(Base):
    __tablename__ = "orders"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id"), nullable=False, index=True, comment="购买用户ID"
    )
    card_type_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("card_types.id"), nullable=False, comment="卡种ID"
    )
    quantity: Mapped[int] = mapped_column(
        Integer, default=1, nullable=False, comment="购买数量"
    )
    total_amount: Mapped[Decimal] = mapped_column(
        Numeric(10, 2), nullable=False, comment="总金额(元)"
    )
    pay_amount: Mapped[Decimal] = mapped_column(
        Numeric(10, 2), nullable=False, comment="实际支付金额(元)"
    )
    status: Mapped[str] = mapped_column(
        String(16),
        default="pending",
        nullable=False,
        comment="状态: pending(待支付)/paid(已支付)/refunded(已退款)/closed(已关闭)",
    )
    pay_channel: Mapped[str | None] = mapped_column(
        String(32), nullable=True, comment="支付渠道: wechat/alipay"
    )
    transaction_id: Mapped[str | None] = mapped_column(
        String(64), nullable=True, comment="微信/支付宝交易号"
    )
    paid_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True, comment="支付时间"
    )
    remark: Mapped[str | None] = mapped_column(
        Text, nullable=True, comment="备注"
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

    user = relationship("User", back_populates="orders")

    def __repr__(self) -> str:
        return f"<Order {self.id} ¥{self.pay_amount} status={self.status}>"
