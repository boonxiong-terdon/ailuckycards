"""Orders API — 购买卡种的订单管理。"""

from __future__ import annotations

from datetime import datetime, timezone
from decimal import Decimal

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.models.card import CardType
from app.models.order import Order
from app.schemas.card import CreateOrderRequest, CreateOrderResponse

router = APIRouter(prefix="/api/orders", tags=["订单"])


@router.post("/create", response_model=CreateOrderResponse)
async def create_order(
    req: CreateOrderRequest,
    user_id: str,
    db: AsyncSession = Depends(get_db),
):
    """创建订单（mock支付）。"""
    from app.models.user import User
    import uuid

    # 验证用户
    uid = uuid.UUID(user_id)
    user_result = await db.execute(select(User).where(User.id == uid))
    if not user_result.scalar_one_or_none():
        raise HTTPException(status_code=404, detail="用户不存在")

    # 验证卡种
    card_result = await db.execute(
        select(CardType).where(CardType.id == req.card_type_id, CardType.is_active == True)
    )
    card_type = card_result.scalar_one_or_none()
    if not card_type:
        raise HTTPException(status_code=404, detail="卡种不存在或已下架")

    total_amount = card_type.price * req.quantity

    # 创建订单
    order = Order(
        user_id=uid,
        card_type_id=card_type.id,
        quantity=req.quantity,
        total_amount=total_amount,
        pay_amount=total_amount,
        status="pending",
        remark=req.remark,
    )
    db.add(order)
    await db.flush()

    return CreateOrderResponse(
        order_id=order.id,
        total_amount=order.total_amount,
        pay_amount=order.pay_amount,
        status=order.status,
        created_at=order.created_at,
    )


@router.post("/pay")
async def pay_order(
    order_id: str,
    user_id: str,
    db: AsyncSession = Depends(get_db),
):
    """模拟支付（mock直接成功）。"""
    import uuid

    result = await db.execute(
        select(Order).where(
            Order.id == uuid.UUID(order_id),
            Order.user_id == uuid.UUID(user_id),
        )
    )
    order = result.scalar_one_or_none()
    if not order:
        raise HTTPException(status_code=404, detail="订单不存在")
    if order.status != "pending":
        raise HTTPException(status_code=400, detail=f"订单状态异常: {order.status}")

    order.status = "paid"
    order.pay_channel = "wechat"
    order.transaction_id = f"mock_tx_{order_id[:12]}"
    order.paid_at = datetime.now(timezone.utc)

    # 更新卡种销量
    card_result = await db.execute(
        select(CardType).where(CardType.id == order.card_type_id)
    )
    card_type = card_result.scalar_one()
    card_type.stock_sold += order.quantity

    await db.flush()

    return {"order_id": str(order.id), "status": "paid", "paid_at": order.paid_at.isoformat()}
