"""Rank API — 幸运排行榜（MVP简洁实现）。"""

from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.models.user import User

router = APIRouter(prefix="/api/rank", tags=["排行榜"])


@router.get("/lucky")
async def lucky_rank(
    limit: int = 10,
    db: AsyncSession = Depends(get_db),
):
    """幸运值排行榜。"""
    result = await db.execute(
        select(User)
        .order_by(User.lucky_value.desc())
        .limit(limit)
    )
    users = result.scalars().all()

    return {
        "rank": [
            {
                "user_id": str(u.id),
                "nickname": u.nickname,
                "avatar_url": u.avatar_url,
                "lucky_value": u.lucky_value,
                "total_gifts_received": u.total_gifts_received,
            }
            for u in users
        ]
    }


@router.get("/gifts")
async def gift_rank(
    limit: int = 10,
    db: AsyncSession = Depends(get_db),
):
    """收卡排行榜。"""
    result = await db.execute(
        select(User)
        .order_by(User.total_gifts_received.desc())
        .limit(limit)
    )
    users = result.scalars().all()

    return {
        "rank": [
            {
                "user_id": str(u.id),
                "nickname": u.nickname,
                "avatar_url": u.avatar_url,
                "total_gifts_received": u.total_gifts_received,
                "lucky_value": u.lucky_value,
            }
            for u in users
        ]
    }
