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
from app.models.order import Order
from app.models.card import LuckyCard, CardType

router = APIRouter(prefix="/api/admin", tags=["管理后台"])

# Simple token-based auth (not JWT for simplicity)
ADMIN_SECRET = "lucky_admin_20260507"
_tokens: dict[str, float] = {}

# 支付确认模式: True=需要管理员确认, False=免确认直接生成
PAYMENT_REQUIRE_CONFIRM = True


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


@router.post("/orders/create")
async def create_order(data: dict):
    """用户提交付款确认，创建待审核订单。"""
    try:
        device_uuid = data.get("device_uuid", "")
        card_name = data.get("card_name", "")
        customer = data.get("customer", "")
        blessing = data.get("blessing", "")
        amount = float(data.get("amount", 0))
        
        if not device_uuid or not card_name:
            raise HTTPException(400, "缺少参数")
        
        import uuid as uuid_mod
        async with async_session_factory() as session:
            result = await session.execute(
                select(CardType).where(CardType.name == card_name)
            )
            ct = result.scalar_one_or_none()
            if not ct:
                result = await session.execute(
                    select(CardType).where(CardType.name.like(f"%{card_name}%"))
                )
                ct = result.scalar_one_or_none()
            
            SYSTEM_USER = uuid_mod.UUID("00000000-0000-0000-0000-000000000001")
            ct_id = ct.id if ct else uuid_mod.UUID("97560399-3c8a-492d-b846-b61eada7dae4")
            
            order = Order(
                id=uuid_mod.uuid4(),
                user_id=SYSTEM_USER,
                card_type_id=ct_id,
                quantity=1,
                total_amount=amount,
                pay_amount=amount,
                status="pending",
                pay_channel="merchant_qr",
                remark=f"{customer}|{blessing}|{device_uuid}"
            )
            session.add(order)
            await session.commit()
            return {"status": "ok", "order_id": str(order.id)}
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(500, str(e))


@router.get("/orders/pending")
async def admin_pending_orders(token: str = Query(None)):
    """管理员查看待审核订单。"""
    if not _verify_token(token):
        raise HTTPException(401, "未登录")
    try:
        async with async_session_factory() as session:
            result = await session.execute(
                select(Order, CardType)
                .join(CardType, Order.card_type_id == CardType.id)
                .where(Order.status == "pending")
                .order_by(Order.created_at.desc())
                .limit(50)
            )
            rows = result.all()
            return {
                "orders": [
                    {
                        "order_id": str(r[0].id),
                        "card_name": r[1].name if r[1] else "未知",
                        "amount": float(r[0].pay_amount or 0),
                        "remark": r[0].remark or "",
                        "created_at": r[0].created_at.isoformat() if r[0].created_at else None,
                    }
                    for r in rows
                ]
            }
    except Exception as e:
        raise HTTPException(500, str(e))


@router.post("/orders/{order_id}/confirm")
async def admin_confirm_order(order_id: str, token: str = Query(None)):
    """管理员确认付款，自动生成礼物。"""
    if not _verify_token(token):
        raise HTTPException(401, "未登录")
    try:
        import uuid as uuid_mod
        import random
        from datetime import timedelta
        
        async with async_session_factory() as session:
            result = await session.execute(
                select(Order).where(Order.id == order_id)
            )
            order = result.scalar_one_or_none()
            if not order:
                raise HTTPException(404, "订单不存在")
            if order.status != "pending":
                raise HTTPException(400, "订单状态错误")
            
            parts = (order.remark or "").split("|")
            customer = parts[0] if len(parts) > 0 else "好友"
            blessing = parts[1] if len(parts) > 1 else ""
            device_uuid = parts[2] if len(parts) > 2 else ""
            
            result_ct = await session.execute(
                select(CardType).where(CardType.id == order.card_type_id)
            )
            ct = result_ct.scalar_one_or_none()
            if not ct:
                raise HTTPException(404, "卡种不存在")
            
            # 优先查找已有的 awaiting 礼物，直接解锁
            result_gift = await session.execute(
                select(GiftTransaction).where(
                    GiftTransaction.device_uuid == device_uuid,
                    GiftTransaction.status == "awaiting"
                ).order_by(GiftTransaction.created_at.desc()).limit(1)
            )
            awaiting_gift = result_gift.scalar_one_or_none()
            
            if awaiting_gift:
                # 已有 awaiting 礼物 → 解锁即可
                awaiting_gift.status = "pending"
                actual_gift_id = str(awaiting_gift.id)
            else:
                # 没有预创建的礼物 → 新建
                raw_val = ct.lucky_base + random.randint(-ct.lucky_range // 2, ct.lucky_range // 2)
                raw_val = max(1, min(999, raw_val))
                card_id = uuid_mod.uuid4()
                card = LuckyCard(
                    id=card_id,
                    card_type_id=ct.id,
                    status="opened",
                    lucky_value=raw_val,
                    nonce=uuid_mod.uuid4().hex[:8],
                )
                session.add(card)
                await session.flush()
                
                MERCHANT_ID = uuid_mod.UUID("00000000-0000-0000-0000-000000000002")
                SYSTEM_ID = uuid_mod.UUID("00000000-0000-0000-0000-000000000001")
                gift_id = uuid_mod.uuid4()
                gift = GiftTransaction(
                    id=gift_id,
                    sender_id=MERCHANT_ID,
                    receiver_id=SYSTEM_ID,
                    card_id=card_id,
                    card_type_id=ct.id,
                    status="pending",
                    message=f"{customer}||AI智享家|{blessing}|{ct.name}",
                    device_uuid=device_uuid,
                )
                session.add(gift)
                actual_gift_id = str(gift_id)
            
            order.status = "confirmed"
            order.paid_at = datetime.now(timezone.utc)
            
            await session.commit()
            
            return {
                "status": "ok",
                "order_id": order_id,
                "gift_id": actual_gift_id,
                "open_url": f"https://ai.pangoozn.com/?open={actual_gift_id}",
            }
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(500, str(e))


@router.post("/orders/create-with-gift")
async def create_order_with_gift(data: dict):
    """创建订单的同时生成礼物（status=awaiting，不可拆）。skip_confirm=True 时跳过审核直接生成。"""
    try:
        device_uuid = data.get("device_uuid", "")
        card_name = data.get("card_name", "")
        customer = data.get("customer", "")
        blessing = data.get("blessing", "")
        amount = float(data.get("amount", 0))
        skip_confirm = data.get("skip_confirm", False)
        
        if not device_uuid or not card_name:
            raise HTTPException(400, "缺少参数")
        
        import uuid as uuid_mod
        import random
        from datetime import timedelta
        
        async with async_session_factory() as session:
            result = await session.execute(
                select(CardType).where(CardType.name == card_name)
            )
            ct = result.scalar_one_or_none()
            if not ct:
                result = await session.execute(
                    select(CardType).where(CardType.name.like(f"%{card_name}%"))
                )
                ct = result.scalar_one_or_none()
            
            fallback_ct_id = uuid_mod.UUID("97560399-3c8a-492d-b846-b61eada7dae4")
            ct_id = ct.id if ct else fallback_ct_id
            ct_name = ct.name if ct else card_name
            
            SYSTEM_USER = uuid_mod.UUID("00000000-0000-0000-0000-000000000001")
            MERCHANT_ID = uuid_mod.UUID("00000000-0000-0000-0000-000000000002")
            
            # 1. Create Order
            order_id = uuid_mod.uuid4()
            order = Order(
                id=order_id,
                user_id=SYSTEM_USER,
                card_type_id=ct_id,
                quantity=1,
                total_amount=amount,
                pay_amount=amount,
                status="confirmed" if skip_confirm else "pending",
                pay_channel="merchant_qr",
                remark=f"{customer}|{blessing}|{device_uuid}"
            )
            session.add(order)
            
            # 2. Create LuckyCard
            raw_val = (ct.lucky_base + random.randint(-ct.lucky_range // 2, ct.lucky_range // 2)) if ct else 50
            raw_val = max(1, min(999, raw_val))
            card_id = uuid_mod.uuid4()
            card = LuckyCard(
                id=card_id,
                card_type_id=ct_id,
                status="pending",
                lucky_value=raw_val,
                nonce=uuid_mod.uuid4().hex[:8],
            )
            session.add(card)
            await session.flush()
            
            # 3. Create GiftTransaction (status="awaiting" blocks opening)
            gift_id = uuid_mod.uuid4()
            structured_msg = f"{customer}||AI智享家|{blessing}|{ct_name}"
            gift = GiftTransaction(
                id=gift_id,
                sender_id=MERCHANT_ID,
                receiver_id=SYSTEM_USER,
                card_id=card_id,
                card_type_id=ct_id,
                status="pending" if skip_confirm else "awaiting",
                message=structured_msg,
                device_uuid=device_uuid,
            )
            session.add(gift)
            
            await session.commit()
            
            return {
                "status": "ok",
                "order_id": str(order_id),
                "gift_id": str(gift_id),
                "open_url": f"https://ai.pangoozn.com/?open={gift_id}"
            }
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(500, str(e))


@router.get("/payment-mode")
async def get_payment_mode(token: str = Query(None)):
    """查询支付确认模式（需登录）"""
    if not _verify_token(token):
        raise HTTPException(401, "未登录")
    return {"require_confirm": PAYMENT_REQUIRE_CONFIRM}


@router.post("/payment-mode")
async def set_payment_mode(data: dict, token: str = Query(None)):
    """切换支付确认模式（需登录）"""
    if not _verify_token(token):
        raise HTTPException(401, "未登录")
    global PAYMENT_REQUIRE_CONFIRM
    PAYMENT_REQUIRE_CONFIRM = bool(data.get("require_confirm", True))
    return {"require_confirm": PAYMENT_REQUIRE_CONFIRM}
