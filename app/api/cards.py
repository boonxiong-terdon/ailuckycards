"""Cards API — 在售卡种列表、我的卡片等。"""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import joinedload

from app.database import get_db
from app.models.card import CardType, LuckyCard
from app.schemas.card import CardTypeListResponse, CardTypeOut, LuckyCardOut

router = APIRouter(prefix="/api/cards", tags=["卡片"])


@router.get("/list", response_model=CardTypeListResponse)
async def list_card_types(
    db: AsyncSession = Depends(get_db),
):
    """获取在售卡种列表。"""
    result = await db.execute(
        select(CardType)
        .where(CardType.is_active == True)
        .order_by(CardType.sort_order, CardType.created_at.desc())
    )
    cards = result.scalars().all()
    out = []
    import re
    for c in cards:
        o = CardTypeOut.model_validate(c)
        # Extract duration from name like "AI智享家 3天尝鲜卡"
        m = re.search(r'(\d+)天', o.name)
        if m:
            o.duration_days = int(m.group(1))
        out.append(o)
    return CardTypeListResponse(cards=out)


@router.get("/my", response_model=list[LuckyCardOut])
async def my_cards(
    user_id: str,
    db: AsyncSession = Depends(get_db),
):
    """获取我的幸运卡列表。"""
    try:
        uid = uuid.UUID(user_id)
    except ValueError:
        raise HTTPException(status_code=400, detail="无效用户ID")

    result = await db.execute(
        select(LuckyCard)
        .options(joinedload(LuckyCard.card_type))
        .where(LuckyCard.owner_id == uid)
        .order_by(LuckyCard.created_at.desc())
    )
    cards = result.scalars().all()
    return [LuckyCardOut.model_validate(c) for c in cards]
