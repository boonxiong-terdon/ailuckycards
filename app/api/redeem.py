"""Redemption API — 核销幸运卡兑换奖品。"""

from __future__ import annotations

import random
import uuid
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.models.card import CardType, LuckyCard
from app.models.redemption import Redemption
from app.models.user import User
from app.schemas.redemption import (
    RedeemConfirmRequest,
    RedeemConfirmResponse,
    RedemptionListResponse,
    RedemptionRecord,
)

router = APIRouter(prefix="/api/redeem", tags=["核销"])

# Mock奖品池
_REWARD_POOL = [
    {"type": "cash", "name": "现金红包", "min_value": 0.5, "max_value": 8.88},
    {"type": "coupon", "name": "优惠券", "min_value": 5, "max_value": 50},
    {"type": "points", "name": "积分", "min_value": 10, "max_value": 500},
    {"type": "goods", "name": "小礼品", "min_value": 1, "max_value": 1},
]


def _mock_reward(lucky_value: int) -> tuple[str, str, str]:
    """根据幸运值返回mock奖品。"""
    pool = _REWARD_POOL.copy()
    # 幸运值越高，高价值奖品概率越大
    if lucky_value >= 80:
        pool = pool[:2]  # 现金 + 优惠券
    reward = random.choice(pool)
    value = round(random.uniform(reward["min_value"], reward["max_value"]) * (lucky_value / 50), 2)
    return reward["type"], reward["name"], str(value)


@router.post("/confirm", response_model=RedeemConfirmResponse)
async def confirm_redeem(
    req: RedeemConfirmRequest,
    user_id: str,
    db: AsyncSession = Depends(get_db),
):
    """核销幸运卡 — 使用幸运值兑换奖品。"""
    try:
        uid = uuid.UUID(user_id)
        card_uid = req.card_id
    except ValueError:
        raise HTTPException(status_code=400, detail="无效ID")

    # 验证卡片
    card_result = await db.execute(
        select(LuckyCard).where(
            LuckyCard.id == card_uid,
            LuckyCard.owner_id == uid,
        )
    )
    card = card_result.scalar_one_or_none()
    if not card:
        raise HTTPException(status_code=404, detail="卡片不存在或不属于您")

    if card.status != "opened":
        raise HTTPException(status_code=400, detail=f"卡片状态异常，无法核销: {card.status}")

    lucky_value = card.lucky_value or 0
    if lucky_value <= 0:
        raise HTTPException(status_code=400, detail="幸运值无效")

    # 生成mock奖品
    reward_type, reward_name, reward_value = _mock_reward(lucky_value)

    # 创建核销记录
    redemption = Redemption(
        user_id=uid,
        card_id=card_uid,
        lucky_value=lucky_value,
        reward_type=reward_type,
        reward_name=reward_name,
        reward_value=reward_value,
        status="completed",
        completed_at=datetime.now(timezone.utc),
    )
    db.add(redemption)

    # 更新卡片状态
    card.status = "redeemed"

    await db.flush()

    return RedeemConfirmResponse(
        redemption_id=redemption.id,
        card_id=card_uid,
        lucky_value=lucky_value,
        reward_type=reward_type,
        reward_name=reward_name,
        reward_value=reward_value,
        status=redemption.status,
        created_at=redemption.created_at,
    )


@router.get("/records", response_model=RedemptionListResponse)
async def redemption_records(
    user_id: str,
    page: int = 1,
    page_size: int = 20,
    db: AsyncSession = Depends(get_db),
):
    """获取核销记录。"""
    try:
        uid = uuid.UUID(user_id)
    except ValueError:
        raise HTTPException(status_code=400, detail="无效用户ID")

    offset = (page - 1) * page_size

    result = await db.execute(
        select(Redemption)
        .where(Redemption.user_id == uid)
        .order_by(Redemption.created_at.desc())
        .offset(offset)
        .limit(page_size)
    )
    records = result.scalars().all()

    # 总数
    count_result = await db.execute(
        select(Redemption).where(Redemption.user_id == uid)
    )
    total = len(count_result.scalars().all())

    return RedemptionListResponse(
        items=[RedemptionRecord.model_validate(r) for r in records],
        total=total,
    )
