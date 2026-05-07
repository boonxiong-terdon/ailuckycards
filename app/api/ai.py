"""AI API — 运势解读 + 祝福语生成。"""

from __future__ import annotations

import httpx
from fastapi import APIRouter, Query

from app.services.ai_service import generate_reading, generate_blessing

router = APIRouter(prefix="/api/ai", tags=["AI"])


@router.get("/reading")
async def get_reading(
    card_type: str = Query("AI尝鲜卡", description="卡种名称"),
):
    """生成运势签文 — 拆卡时调用。"""
    result = await generate_reading(card_type)
    return {"status": "ok", "data": result}


@router.get("/blessing")
async def get_blessing(
    sender: str = Query("朋友", description="送礼人"),
    card_name: str = Query("AI体验卡", description="卡种名称"),
):
    """生成祝福语 — 送礼时调用。"""
    text = await generate_blessing(sender, card_name)
    return {"status": "ok", "blessing": text}

@router.post("/blessing/generate")
async def generate_blessing(data: dict):
    """AI 生成祝福语。"""
    receiver = data.get("receiver", "朋友")
    sender = data.get("sender", "AI智享家")
    card_type = data.get("card_type", "AI体验卡")
    
    prompt = f"请为{receiver}写一段简短温馨的祝福语，送给朋友一张{card_type}作为礼物，落款为{sender}。30-50字左右，语气亲切自然，不要用标点符号刻意修饰。"
    
    from app.config import settings
    payload = {
        "model": settings.DEEPSEEK_MODEL,
        "messages": [{"role": "user", "content": prompt}],
        "temperature": 0.8,
        "max_tokens": 150
    }
    
    try:
        async with httpx.AsyncClient(timeout=15) as client:
            r = await client.post(
                f"{settings.DEEPSEEK_BASE_URL}/chat/completions",
                json=payload,
                headers={"Authorization": f"Bearer {settings.DEEPSEEK_API_KEY}"}
            )
        if r.status_code == 200:
            reply = r.json()["choices"][0]["message"]["content"].strip()
        else:
            reply = f"愿{receiver}天天开心，生活充满惊喜！——{sender}"
    except Exception as e:
        
        reply = f"给{receiver}送上最真挚的祝福，愿你每一天都充满阳光与欢笑！——{sender}"
    
    return {"blessing": reply}

