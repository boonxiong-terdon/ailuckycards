"""微信支付工具 — MVP阶段Mock实现，后续对接微信支付APIv3。"""

from __future__ import annotations

import uuid
from decimal import Decimal
from typing import Any


async def create_payment(
    order_id: str,
    openid: str,
    total_fee: Decimal,
    description: str = "幸运卡",
) -> dict[str, Any]:
    """创建微信支付订单(mock实现)。

    Args:
        order_id: 订单ID
        openid: 用户微信openid
        total_fee: 订单金额(分)
        description: 商品描述

    Returns:
        Mock支付参数
    """
    # Mock返回
    return {
        "prepay_id": f"wx{mock_id(28)}",
        "appId": "mock_appid",
        "timeStamp": str(int(__import__("time").time())),
        "nonceStr": mock_id(32),
        "package": "prepay_id=mock_prepay_id",
        "signType": "RSA",
        "paySign": "mock_signature",
    }


async def query_payment(transaction_id: str) -> dict[str, Any]:
    """查询支付结果(mock实现)。"""
    return {
        "transaction_id": transaction_id,
        "trade_state": "SUCCESS",
        "payer_total": 100,
    }


async def refund_payment(
    transaction_id: str,
    refund_amount: Decimal,
    total_amount: Decimal,
    reason: str = "",
) -> dict[str, Any]:
    """退款(mock实现)。"""
    return {
        "refund_id": f"refund{mock_id(24)}",
        "status": "SUCCESS",
    }


def mock_id(length: int) -> str:
    """生成mock ID。"""
    import random
    import string

    return "".join(random.choices(string.hexdigits.lower(), k=length))
