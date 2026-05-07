"""Admin API — 管理后台接口（v0.5）。"""

from __future__ import annotations

import hmac
import json
import time
import hashlib
from datetime import datetime, timezone

from fastapi import APIRouter, Query, HTTPException, Header
from sqlalchemy import select, func, and_, or_

from app.database import async_session_factory
from app.models.activation import AIActivation
from app.models.gift import GiftTransaction

router = APIRouter(prefix="/api/admin", tags=["管理后台"])

# Simple token-based auth (not JWT for simplicity)
ADMIN_SECRET = "lucky_admin_20260507"
_tokens: dict[str, float] = {}


def _make_token() -> str:
    raw = f"{time.time()}:{ADMIN_SECRET}:{time.time() % 1000}"
    return hashlib.sha256(raw.encode()).hexdigest()[:32]


def _verify_token(token: str | None) -> bool:
    if not token:
        return False
    return token in _tokens and _tokens[token] > time.time() - 86400


def _clean_tokens():
    now = time.time()
    expired = [k for k, v in _tokens.items() if v < now - 86400]
    for k in expired:
        _tokens.pop(k, None)


@router.post("/login")
async def admin_login(data: dict):
    """管理员登录。"""
    pwd = data.get("password", "")
    if pwd != "888888":
        raise HTTPException(403, "密码错误")
    token = _make_token()
    _tokens[token] = time.time()
    return {"token": token, "expires_in": 86400}


@router.get("/stats")
async def admin_stats(token: str = Query(None)):
    """获取统计数据。"""
    if not _verify_token(token):
        raise HTTPException(401, "未登录")
    try:
        async with async_session_factory() as session:
            # Activation counts
            total_act = await session.execute(select(func.count(AIActivation.id)))
            total = total_act.scalar() or 0

            active_now = await session.execute(
                select(func.count(AIActivation.id)).where(
                    AIActivation.expires_at > datetime.now(timezone.utc)
                )
            )
            active = active_now.scalar() or 0

            expired = await session.execute(
                select(func.count(AIActivation.id)).where(
                    AIActivation.expires_at <= datetime.now(timezone.utc)
                )
            )
            expired_count = expired.scalar() or 0

            # Unique devices
            devices = await session.execute(
                select(func.count(func.distinct(AIActivation.device_uuid)))
            )
            unique_devices = devices.scalar() or 0

            # Gift counts
            total_gifts = await session.execute(select(func.count(GiftTransaction.id)))
            gifts = total_gifts.scalar() or 0

            # Pending gifts (not activated)
            pending_gifts = await session.execute(
                select(func.count(GiftTransaction.id)).where(
                    GiftTransaction.status == "pending"
                )
            )
            pending = pending_gifts.scalar() or 0

            # Recent activations (last 7 days)
            week_ago = datetime.now(timezone.utc)
            recent = await session.execute(
                select(func.count(AIActivation.id)).where(
                    AIActivation.activated_at > week_ago
                )
            )
            recent_act = recent.scalar() or 0

            return {
                "total_activations": total,
                "active_now": active,
                "expired": expired_count,
                "unique_devices": unique_devices,
                "total_gifts": gifts,
                "pending_gifts": pending,
                "recent_7d": recent_act
            }
    except Exception as e:
        raise HTTPException(500, str(e))


@router.get("/records")
async def admin_records(
    token: str = Query(None),
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
):
    """获取激活记录。"""
    if not _verify_token(token):
        raise HTTPException(401, "未登录")
    try:
        from app.models.card import LuckyCard, CardType
        async with async_session_factory() as session:
            result = await session.execute(
                select(AIActivation, CardType)
                .join(LuckyCard, AIActivation.card_id == LuckyCard.id)
                .join(CardType, LuckyCard.card_type_id == CardType.id)
                .order_by(AIActivation.activated_at.desc())
                .offset(offset).limit(limit)
            )
            rows = result.all()
            return {
                "records": [
                    {
                        "device_uuid": r[0].device_uuid[:12] + "...",
                        "card_type": r[1].name if r[1] else "未知",
                        "activated_at": r[0].activated_at.isoformat() if r[0].activated_at else None,
                        "expires_at": r[0].expires_at.isoformat() if r[0].expires_at else None,
                        "is_active": r[0].expires_at and r[0].expires_at > datetime.now(timezone.utc)
                    }
                    for r in rows
                ],
                "total": len(rows)
            }
    except Exception as e:
        raise HTTPException(500, str(e))


@router.get("/gifts")
async def admin_gifts(
    token: str = Query(None),
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
):
    """获取礼物记录。"""
    if not _verify_token(token):
        raise HTTPException(401, "未登录")
    try:
        async with async_session_factory() as session:
            result = await session.execute(
                select(GiftTransaction)
                .order_by(GiftTransaction.created_at.desc())
                .offset(offset).limit(limit)
            )
            rows = result.scalars().all()
            return {
                "records": [
                    {
                        "gift_id": str(r.id),
                        "card_type": r.card_type.name if r.card_type else "未知",
                        "status": r.status,
                        "message": (r.message or "")[:80],
                        "opened": r.opened_at is not None,
                        "created_at": r.created_at.isoformat() if r.created_at else None,
                    }
                    for r in rows
                ],
                "total": len(rows)
            }
    except Exception as e:
        raise HTTPException(500, str(e))
