"""CardType (卡种定义) and LuckyCard (幸运卡实例) models."""

from __future__ import annotations

import uuid
from datetime import datetime
from decimal import Decimal

from sqlalchemy import DateTime, ForeignKey, Integer, Numeric, String, Text, func
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base


class CardType(Base):
    """卡种定义 — 每种卡的模板，包含价格、图案、稀有度等固定属性。"""

    __tablename__ = "card_types"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    name: Mapped[str] = mapped_column(
        String(64), nullable=False, comment="卡种名称(如'招财进宝')"
    )
    description: Mapped[str | None] = mapped_column(
        Text, nullable=True, comment="卡种描述"
    )
    price: Mapped[Decimal] = mapped_column(
        Numeric(10, 2), nullable=False, comment="售价(元)"
    )
    image_url: Mapped[str | None] = mapped_column(
        String(512), nullable=True, comment="卡片图案URL"
    )
    rarity: Mapped[int] = mapped_column(
        Integer, default=1, nullable=False, comment="稀有度1-5(5最高)"
    )
    lucky_base: Mapped[int] = mapped_column(
        Integer, default=10, nullable=False, comment="基础幸运值"
    )
    lucky_range: Mapped[int] = mapped_column(
        Integer, default=50, nullable=False, comment="幸运值波动范围(±)"
    )
    stock_total: Mapped[int] = mapped_column(
        Integer, default=0, nullable=False, comment="总发行量(0=无限)"
    )
    stock_sold: Mapped[int] = mapped_column(
        Integer, default=0, nullable=False, comment="已售数量"
    )
    is_active: Mapped[bool] = mapped_column(default=True, nullable=False)
    sort_order: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    # relationships
    cards = relationship("LuckyCard", back_populates="card_type")

    def __repr__(self) -> str:
        return f"<CardType {self.name} ¥{self.price}>"


class LuckyCard(Base):
    """幸运卡实例 — 每张发送出去/被拆开的卡片。"""

    __tablename__ = "lucky_cards"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    card_type_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("card_types.id"),
        nullable=False,
        comment="关联卡种ID",
    )
    owner_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id"),
        nullable=True,
        index=True,
        comment="当前所有者(拆开后绑定)",
    )
    gift_tx_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        nullable=True,
        unique=True,
        comment="关联送礼记录",
    )
    lucky_value: Mapped[int | None] = mapped_column(
        Integer, nullable=True, comment="幸运值(SHA256生成)"
    )
    lucky_hash: Mapped[str | None] = mapped_column(
        String(64), nullable=True, comment="幸运值SHA256哈希(可审计)"
    )
    nonce: Mapped[str | None] = mapped_column(
        String(32), nullable=True, comment="幸运值随机数"
    )
    status: Mapped[str] = mapped_column(
        String(16),
        default="pending",
        nullable=False,
        comment="状态: pending(待拆)/opened(已拆)/redeemed(已核销)/expired(已过期)",
    )
    opened_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True, comment="拆卡时间"
    )
    expired_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True, comment="过期时间"
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    # relationships
    card_type = relationship("CardType", back_populates="cards", lazy="joined")
    owner = relationship("User", back_populates="cards")
    gift_tx = relationship("GiftTransaction", back_populates="card", uselist=False)

    def __repr__(self) -> str:
        return f"<LuckyCard {self.id} status={self.status}>"
