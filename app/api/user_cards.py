"""用户卡包 API — 查询个人卡片、激活状态、时间叠加。"""

from __future__ import annotations

from datetime import datetime, timezone, timedelta

from fastapi import APIRouter, Query, HTTPException
from sqlalchemy import select, and_, or_
from sqlalchemy.orm import joinedload

from app.database import async_session_factory
from app.models.gift import GiftTransaction
from app.models.card import LuckyCard, CardType
from app.models.activation import AIActivation

router = APIRouter(prefix="/api/user", tags=["用户卡包"])


def _parse_customer(msg: str | None) -> dict:
    result = {"name": msg or "未知", "phone": "", "sender": "AI智享家", "card_type_name": None}
    if msg and "|" in msg:
        parts = msg.split("|")
        result["name"] = parts[0] if len(parts) > 0 else "未知"
        result["phone"] = parts[1] if len(parts) > 1 else ""
        result["sender"] = parts[2] if len(parts) > 2 else "AI智享家"
        if len(parts) >= 5:
            result["card_type_name"] = parts[4]
    return result


def _get_card_days(card_type_name: str) -> int:
    if "30天" in card_type_name or "月卡" in card_type_name:
        return 30
    if "15天" in card_type_name:
        return 15
    return 3


@router.get("/cards")
async def get_user_cards(
    device_uuid: str = Query(..., min_length=8, max_length=64, description="设备标识"),
):
    """查询用户的卡包：待激活卡列表 + 已激活卡列表 + 总时长统计。"""
    try:
        async with async_session_factory() as session:
            # 1) 查找该设备关联的所有 gift_transactions
            result = await session.execute(
                select(GiftTransaction)
                .options(joinedload(GiftTransaction.card))
                .where(GiftTransaction.device_uuid == device_uuid)
                .order_by(GiftTransaction.created_at.desc())
            )
            gifts = result.unique().scalars().all()

            # 2) 查找该设备的所有激活记录
            result = await session.execute(
                select(AIActivation)
                .where(AIActivation.device_uuid == device_uuid)
                .order_by(AIActivation.created_at.desc())
            )
            activations = result.scalars().all()

            # Build map: card_id → AIActivation
            act_by_card = {str(a.card_id): a for a in activations}

            pending_list = []
            activated_list = []
            total_seconds = 0.0

            for g in gifts:
                info = _parse_customer(g.message)
                card_type_name = info.get("card_type_name") or (g.card_type.name if g.card_type else "AI体验卡")
                sender = info.get("sender", "AI智享家")
                days = _get_card_days(card_type_name)
                lucky_val = g.card.lucky_value if g.card else None

                item = {
                    "gift_id": str(g.id),
                    "card_type": card_type_name,
                    "sender": sender,
                    "status": g.status,
                    "created_at": g.created_at.isoformat() if g.created_at else None,
                    "lucky_value": lucky_val,
                    "card_days": days,
                }

                gid_str = str(g.id)
                cid_str = str(g.card_id) if g.card_id else None

                if cid_str and cid_str in act_by_card:
                    a = act_by_card[cid_str]
                    remaining = (a.expires_at - datetime.now(timezone.utc)).total_seconds()
                    item["activated_at"] = a.activated_at.isoformat() if a.activated_at else None
                    item["expires_at"] = a.expires_at.isoformat()
                    item["remaining_days"] = max(0, round(remaining / 86400, 1))
                    item["activation_status"] = a.status

                    if a.status == "activated" and remaining > 0:
                        total_seconds += remaining

                    activated_list.append(item)
                else:
                    # Not yet activated — show in pending
                    pending_list.append(item)

            total_days = round(total_seconds / 86400, 1)

            return {
                "summary": {
                    "total_activated": len(activated_list),
                    "total_pending": len(pending_list),
                    "total_remaining_days": total_days,
                    "has_active": total_seconds > 0,
                },
                "pending": pending_list,
                "activated": activated_list,
            }

    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/activate")
async def activate_card(
    gift_id: str = Query(..., description="送礼记录ID"),
    device_uuid: str = Query(..., min_length=8, max_length=64, description="设备标识"),
):
    """激活卡片 — 将卡片的AI体验激活，支持多卡时间叠加。
    
    时间叠加规则：
    - 首次激活：expires_at = now + card_days
    - 已有激活：找到该设备最晚的 expiry，新卡从最晚时间向后延长
    """
    try:
        async with async_session_factory() as session:
            # 1) 查找 gift_transaction
            result = await session.execute(
                select(GiftTransaction)
                .options(joinedload(GiftTransaction.card))
                .where(GiftTransaction.id == gift_id)
            )
            gift = result.unique().scalar_one_or_none()
            if not gift:
                raise HTTPException(status_code=404, detail="记录不存在")

            # 2) 检查是否已激活
            if gift.card_id:
                existing = await session.execute(
                    select(AIActivation).where(AIActivation.card_id == gift.card_id)
                )
                existing_act = existing.scalar_one_or_none()
                if existing_act:
                    return {
                        "status": "already_activated",
                        "expires_at": existing_act.expires_at.isoformat(),
                    }

            # 3) 计算体验天数
            info = _parse_customer(gift.message)
            card_type_name = info.get("card_type_name") or (
                gift.card_type.name if gift.card_type else "AI体验卡"
            )
            days = _get_card_days(card_type_name)

            # 4) 时间叠加：找到该设备最晚的 expiry
            now = datetime.now(timezone.utc)
            result = await session.execute(
                select(AIActivation)
                .where(
                    and_(
                        AIActivation.device_uuid == device_uuid,
                        AIActivation.status == "activated",
                    )
                )
                .order_by(AIActivation.expires_at.desc())
                .limit(1)
            )
            latest = result.scalar_one_or_none()

            if latest and latest.expires_at > now:
                # 叠加：从现有到期时间往后加
                base_time = latest.expires_at
            else:
                base_time = now

            expires_at = base_time + timedelta(days=days)

            # 5) 创建激活记录
            import uuid as uuid_mod
            activation = AIActivation(
                id=uuid_mod.uuid4(),
                card_id=gift.card_id,
                device_uuid=device_uuid,
                activation_code=uuid_mod.uuid4().hex[:12].upper(),
                status="activated",
                activated_at=now,
                expires_at=expires_at,
            )
            session.add(activation)

            # 6) 更新 gift_transaction 状态
            if gift.status != "activated":
                gift.status = "activated"
            if not gift.device_uuid:
                gift.device_uuid = device_uuid

            await session.commit()

            return {
                "status": "ok",
                "activated": True,
                "card_type": card_type_name,
                "card_days": days,
                "expires_at": expires_at.isoformat(),
                "stacked": bool(latest and latest.expires_at > now),
                "previous_expiry": latest.expires_at.isoformat() if (latest and latest.expires_at > now) else None,
            }

    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/activation-summary")
async def get_activation_summary(
    device_uuid: str = Query(..., min_length=8, max_length=64, description="设备标识"),
):
    """查询该设备的总激活时长摘要。"""
    try:
        async with async_session_factory() as session:
            result = await session.execute(
                select(AIActivation)
                .where(
                    and_(
                        AIActivation.device_uuid == device_uuid,
                        AIActivation.status == "activated",
                    )
                )
            )
            activations = result.scalars().all()

            now = datetime.now(timezone.utc)
            total_seconds = 0.0
            latest_expiry = None

            for a in activations:
                remaining = (a.expires_at - now).total_seconds()
                if remaining > 0:
                    total_seconds += remaining
                    if latest_expiry is None or a.expires_at > latest_expiry:
                        latest_expiry = a.expires_at

            return {
                "total_remaining_days": round(total_seconds / 86400, 1),
                "total_remaining_hours": round(total_seconds / 3600, 1),
                "has_active": total_seconds > 0,
                "latest_expiry": latest_expiry.isoformat() if latest_expiry else None,
                "active_activation_count": len(activations),
            }

    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/quick-activate")
async def quick_activate(body: dict):
    """快捷激活 — 直接为当前设备创建并激活一张体验卡（不用送礼流程）。"""
    device_uuid = body.get("device_uuid", "")
    card_name = body.get("card_name", "OpenClaw 3天尝鲜卡")
    duration_days = int(body.get("duration_days", 3))
    
    if not device_uuid or len(device_uuid) < 8:
        raise HTTPException(status_code=400, detail="无效设备标识")
    
    try:
        async with async_session_factory() as session:
            from app.models.gift import GiftTransaction
            from app.models.card import LuckyCard, CardType
            import uuid as uuid_mod
            from datetime import timezone, timedelta, datetime
            
            # 1) 找卡种
            result = await session.execute(
                select(CardType).where(CardType.name == card_name)
            )
            ct = result.scalar_one_or_none()
            if not ct:
                # 从名称找
                result = await session.execute(
                    select(CardType).where(CardType.name.like(f"%{card_name}%"))
                )
                ct = result.scalar_one_or_none()
            if not ct:
                # 优先用3天卡
                result = await session.execute(
                    select(CardType).order_by(CardType.duration_days.asc()).limit(1)
                )
                ct = result.scalar_one_or_none()
            if not ct:
                raise HTTPException(status_code=404, detail="无可用卡种")
            
            # 2) 创建 LuckyCard
            import random, hashlib
            raw_val = ct.lucky_base + random.randint(-ct.lucky_range // 2, ct.lucky_range // 2)
            raw_val = max(1, min(999, raw_val))
            nonce = uuid_mod.uuid4().hex[:8]
            
            card_id = uuid_mod.uuid4()
            card = LuckyCard(
                id=card_id,
                card_type_id=ct.id,
                status="pending",
                lucky_value=raw_val,
                nonce=nonce,
                expired_at=datetime.now(timezone.utc) + timedelta(days=365),
            )
            session.add(card)
            await session.flush()
            
            # 3) 创建 GiftTransaction
            MERCHANT_ID = uuid_mod.UUID("00000000-0000-0000-0000-000000000002")
            SYSTEM_ID = uuid_mod.UUID("00000000-0000-0000-0000-000000000001")
            gift_id = uuid_mod.uuid4()
            structured_msg = f"我|{device_uuid[:8]}|AI智享家|马上开始AI之旅！|{ct.name}"
            gift = GiftTransaction(
                id=gift_id,
                sender_id=MERCHANT_ID,
                receiver_id=SYSTEM_ID,
                card_id=card_id,
                card_type_id=ct.id,
                status="pending",
                message=structured_msg,
                device_uuid=device_uuid,
            )
            session.add(gift)
            await session.flush()
            
            # 4) 激活（时间叠加）
            now = datetime.now(timezone.utc)
            result = await session.execute(
                select(AIActivation)
                .where(
                    and_(
                        AIActivation.device_uuid == device_uuid,
                        AIActivation.status == "activated",
                    )
                )
                .order_by(AIActivation.expires_at.desc())
                .limit(1)
            )
            latest = result.scalar_one_or_none()
            
            days = duration_days if duration_days > 0 else (ct.duration_days or 3)
            base_time = latest.expires_at if (latest and latest.expires_at > now) else now
            expires_at = base_time + timedelta(days=days)
            
            activation = AIActivation(
                id=uuid_mod.uuid4(),
                card_id=card_id,
                device_uuid=device_uuid,
                activation_code=uuid_mod.uuid4().hex[:12].upper(),
                status="activated",
                activated_at=now,
                expires_at=expires_at,
            )
            session.add(activation)
            
            # 更新 gift 和 card 状态
            gift.status = "activated"
            card.status = "opened"
            card.opened_at = now
            
            await session.commit()
            
            return {
                "status": "ok",
                "activated": True,
                "card_name": ct.name,
                "card_days": days,
                "expires_at": expires_at.isoformat(),
                "remaining_days": days,
                "gift_id": str(gift_id),
            }
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"快捷激活失败: {str(e)}")
