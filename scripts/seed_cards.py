#!/usr/bin/env python3
"""数据库种子脚本 — 初始化纯AI体验卡卡种。

v0.2: 清理旧的实体卡数据，插入纯AI卡种：
- OpenClaw 3天尝鲜卡 ¥0.01
- OpenClaw 15天标准卡 ¥9.9

用法:
    python scripts/seed_cards.py

注意:
    需要先创建数据库表结构 (alembic upgrade head)。
    如果已有数据则先清空卡种和相关记录。
"""

from __future__ import annotations

import asyncio
import uuid
from datetime import datetime, timedelta, timezone

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import async_session_factory
from app.models.card import CardType, LuckyCard


AI_CARD_TYPES = [
    {
        "name": "OpenClaw 3天尝鲜卡",
        "description": "AI体验卡 · 3天尝鲜版。赠送好友3天AI助理体验，感受智能生活的魅力。",
        "price": 0.01,
        "image_url": None,
        "rarity": 1,
        "lucky_base": 15,
        "lucky_range": 30,
        "stock_total": 0,  # 无限
        "stock_sold": 0,
        "is_active": True,
        "sort_order": 1,
    },
    {
        "name": "OpenClaw 15天标准卡",
        "description": "AI体验卡 · 15天标准版。赠送好友15天AI助理体验，完整感受日常陪伴与高效助手。",
        "price": 9.90,
        "image_url": None,
        "rarity": 2,
        "lucky_base": 30,
        "lucky_range": 50,
        "stock_total": 0,  # 无限
        "stock_sold": 0,
        "is_active": True,
        "sort_order": 2,
    },
]


async def seed():
    async with async_session_factory() as session:
        # 1) 清理旧的卡种相关数据（按外键依赖顺序）
        print("🧹 清理旧数据...")
        await session.execute(text("DELETE FROM ai_activations"))
        await session.execute(text("DELETE FROM lucky_readings"))
        await session.execute(text("DELETE FROM lucky_cards"))
        await session.execute(text("DELETE FROM card_types"))
        await session.commit()
        print("   ✅ 旧数据已清理")

        # 2) 插入新的AI卡种
        print("🌱 插入AI卡种...")
        for ct_data in AI_CARD_TYPES:
            card_type = CardType(**ct_data)
            session.add(card_type)

        await session.commit()
        print("   ✅ AI卡种已插入")

        # 3) 验证
        result = await session.execute(
            text("SELECT id, name, price, rarity, lucky_base, lucky_range FROM card_types ORDER BY sort_order")
        )
        rows = result.fetchall()
        print(f"\n📋 当前卡种列表 ({len(rows)} 种):")
        for row in rows:
            print(f"   - {row.name} | ¥{row.price:.2f} | 稀有度={row.rarity} | "
                  f"幸运基础={row.lucky_base} | 幸运波动=±{row.lucky_range}")

        print("\n✅ 种子数据初始化完成！")


if __name__ == "__main__":
    asyncio.run(seed())
