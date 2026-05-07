"""送礼核心业务逻辑。"""

from __future__ import annotations

import uuid

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.card import CardType, LuckyCard
from app.models.gift import GiftTransaction
from app.models.user import User
from app.services.lucky_service import generate_lucky_value_for_gift


async def create_gift_transaction(
    db: AsyncSession,
    *,
    sender_id: uuid.UUID,
    receiver_id: uuid.UUID,
    card_type_id: uuid.UUID,
    message: str | None = None,
) -> GiftTransaction:
    """创建送礼交易：生成幸运卡、注入幸运值、记录送礼。

    Args:
        db: 数据库会话
        sender_id: 送礼人ID
        receiver_id: 收礼人ID
        card_type_id: 卡种ID
        message: 附言

    Returns:
        GiftTransaction 对象
    """
    # 获取卡种信息
    result = await db.execute(
        select(CardType).where(CardType.id == card_type_id, CardType.is_active == True)
    )
    card_type = result.scalar_one_or_none()
    if not card_type:
        raise ValueError("卡种不存在或已下架")

    # 生成幸运值
    lucky_value, lucky_hash, nonce = generate_lucky_value_for_gift(
        sender_id=str(sender_id),
        card_type_id=str(card_type_id),
        base_lucky=card_type.lucky_base,
        lucky_range=card_type.lucky_range,
    )

    # 创建幸运卡实例
    lucky_card = LuckyCard(
        card_type_id=card_type_id,
        owner_id=receiver_id,
        lucky_value=lucky_value,
        lucky_hash=lucky_hash,
        nonce=nonce,
        status="pending",
    )
    db.add(lucky_card)
    await db.flush()

    # 创建送礼记录
    gift_tx = GiftTransaction(
        sender_id=sender_id,
        receiver_id=receiver_id,
        card_type_id=card_type_id,
        card_id=lucky_card.id,
        lucky_value=lucky_value,
        lucky_hash=lucky_hash,
        status="pending",
        message=message,
    )
    db.add(gift_tx)
    await db.flush()

    # 更新幸运卡关联
    lucky_card.gift_tx_id = gift_tx.id

    # 更新用户统计
    sender_result = await db.execute(select(User).where(User.id == sender_id))
    sender = sender_result.scalar_one()
    sender.total_gifts_sent += 1

    receiver = (await db.execute(select(User).where(User.id == receiver_id))).scalar_one()
    if receiver:
        receiver.total_gifts_received += 1
        receiver.lucky_value += lucky_value

    await db.flush()

    return gift_tx


async def open_gift(
    db: AsyncSession,
    *,
    gift_tx_id: uuid.UUID,
    user_id: uuid.UUID,
) -> GiftTransaction:
    """拆卡：将礼物状态改为opened，返回礼物详情。

    Args:
        db: 数据库会话
        gift_tx_id: 送礼记录ID
        user_id: 操作用户ID(必须是收礼人)

    Returns:
        GiftTransaction (含lucky_value)
    """
    result = await db.execute(
        select(GiftTransaction).where(
            GiftTransaction.id == gift_tx_id,
            GiftTransaction.receiver_id == user_id,
        )
    )
    gift_tx = result.scalar_one_or_none()
    if not gift_tx:
        raise ValueError("礼物不存在或无权操作")
    if gift_tx.status != "pending":
        raise ValueError(f"礼物状态异常: {gift_tx.status}")

    # 更新状态
    from datetime import datetime, timezone

    gift_tx.status = "opened"
    gift_tx.opened_at = datetime.now(timezone.utc)

    # 更新幸运卡
    if gift_tx.card_id:
        card_result = await db.execute(
            select(LuckyCard).where(LuckyCard.id == gift_tx.card_id)
        )
        card = card_result.scalar_one()
        card.status = "opened"
        card.opened_at = datetime.now(timezone.utc)

    await db.flush()
    return gift_tx
