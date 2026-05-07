"""AI Chat API — AI对话功能（v0.4）。"""

from __future__ import annotations

import asyncio
import json
import logging
import time
from datetime import datetime, timezone
from uuid import uuid4

import httpx
from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel
from sqlalchemy import select, func as sa_func
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.database import get_db
from app.models.activation import AIActivation
from app.models.reading import LuckyReading

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/ai", tags=["AI Chat"])

# ---------------------------------------------------------------------------
# In-memory streaming session cache (POST + polling approach)
# ---------------------------------------------------------------------------
# Structure: {session_id: {tokens_list, partial_reply, done, full_reply, error, remaining_days, created_at}}
_stream_cache: dict[str, dict] = {}
_STREAM_CACHE_TTL = 300  # 5 minutes


def _cleanup_stream_cache():
    """Remove expired streaming sessions."""
    now = time.time()
    expired = [
        sid for sid, s in _stream_cache.items()
        if now - s.get("created_at", 0) > _STREAM_CACHE_TTL
    ]
    for sid in expired:
        _stream_cache.pop(sid, None)

# ---------------------------------------------------------------------------
# Request / Response models
# ---------------------------------------------------------------------------


class ChatRequest(BaseModel):
    device_uuid: str
    message: str
    history: list[dict] | None = None  # [{"role":"user"/"assistant","content":"..."}]


class ChatResponse(BaseModel):
    reply: str
    remaining_days: float
    usage: dict


class RemainingResponse(BaseModel):
    remaining_days: float
    expires_at: str | None
    is_active: bool


class HistoryRequest(BaseModel):
    device_uuid: str
    limit: int = 50


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


async def _get_active_activation(
    device_uuid: str, db: AsyncSession
) -> AIActivation | None:
    """查找设备最长有效期的激活记录。"""
    now = datetime.now(timezone.utc)
    stmt = (
        select(AIActivation)
        .where(
            AIActivation.device_uuid == device_uuid,
            AIActivation.status == "activated",
            AIActivation.expires_at > now,
        )
        .order_by(AIActivation.expires_at.desc())
        .limit(1)
    )
    result = await db.execute(stmt)
    return result.scalar_one_or_none()


async def _call_deepseek(
    messages: list[dict],
) -> tuple[str, int, int]:
    """调用 DeepSeek API 并返回 (回复文本, prompt_tokens, completion_tokens)。"""
    api_key = settings.DEEPSEEK_API_KEY
    base_url = settings.DEEPSEEK_BASE_URL
    model = settings.DEEPSEEK_MODEL

    async with httpx.AsyncClient(timeout=60) as client:
        resp = await client.post(
            f"{base_url}/chat/completions",
            headers={
                "Authorization": f"Bearer {api_key}",
                "Content-Type": "application/json",
            },
            json={
                "model": model,
                "messages": messages,
                "temperature": 0.8,
                "max_tokens": 2048,
            },
        )
        resp.raise_for_status()
        data = resp.json()
        choice = data["choices"][0]
        reply = choice["message"]["content"].strip()
        usage = data.get("usage", {})
        prompt_tokens = usage.get("prompt_tokens", 0)
        completion_tokens = usage.get("completion_tokens", 0)
        return reply, prompt_tokens, completion_tokens


async def _save_chat_message(
    db: AsyncSession,
    device_uuid: str,
    message: str,
    reply: str,
    prompt_tokens: int,
    completion_tokens: int,
    model_used: str,
) -> None:
    """保存用户消息和AI回复到 lucky_readings 表。"""
    now = datetime.now(timezone.utc)
    # Save user message
    user_record = LuckyReading(
        reading_text=message,
        category="chat",
        ai_model="deepseek",
        model_used=model_used,
        prompt_tokens=0,
        completion_tokens=0,
        device_uuid=device_uuid,
        is_user_message=True,
        created_at=now,
    )
    # Save AI reply
    ai_record = LuckyReading(
        reading_text=reply,
        category="chat",
        ai_model="deepseek",
        model_used=model_used,
        prompt_tokens=prompt_tokens,
        completion_tokens=completion_tokens,
        device_uuid=device_uuid,
        is_user_message=False,
        created_at=now,
    )
    db.add(user_record)
    db.add(ai_record)
    await db.flush()


# ---------------------------------------------------------------------------
# Streaming helpers
# ---------------------------------------------------------------------------


async def _call_deepseek_stream(messages: list[dict]):
    """
    Stream DeepSeek API response token by token.

    Yields:
        str: Each token of the response.
    """
    api_key = settings.DEEPSEEK_API_KEY
    base_url = settings.DEEPSEEK_BASE_URL
    model = settings.DEEPSEEK_MODEL

    async with httpx.AsyncClient(timeout=120) as client:
        async with client.stream(
            "POST",
            f"{base_url}/chat/completions",
            headers={
                "Authorization": f"Bearer {api_key}",
                "Content-Type": "application/json",
            },
            json={
                "model": model,
                "messages": messages,
                "temperature": 0.8,
                "max_tokens": 2048,
                "stream": True,
            },
        ) as resp:
            resp.raise_for_status()
            async for line in resp.aiter_lines():
                if line.startswith("data: "):
                    data_str = line[6:].strip()
                    if data_str == "[DONE]":
                        break
                    try:
                        data = json.loads(data_str)
                        choices = data.get("choices", [{}])
                        if choices:
                            delta = choices[0].get("delta", {})
                            content = delta.get("content", "")
                            if content:
                                yield content
                    except json.JSONDecodeError:
                        continue


async def _run_stream_background(
    session_id: str,
    messages: list[dict],
    activation: AIActivation,
    device_uuid: str,
    user_message: str,
):
    """
    Background task: stream tokens into cache, save to DB on completion.

    Runs in a new database session since the caller's session
    will be closed by FastAPI dependency lifecycle.
    """
    from app.database import async_session_factory

    try:
        full_reply = ""
        async for token in _call_deepseek_stream(messages):
            full_reply += token
            session_data = _stream_cache.get(session_id)
            if session_data:
                session_data["tokens_list"].append(token)
                session_data["partial_reply"] = full_reply

        # Stream finished successfully
        now = datetime.now(timezone.utc)
        expires = activation.expires_at
        if expires.tzinfo is None:
            expires = expires.replace(tzinfo=timezone.utc)
        remaining = max(0.0, (expires - now).total_seconds() / 86400.0)

        session_data = _stream_cache.get(session_id)
        if session_data:
            session_data["done"] = True
            session_data["full_reply"] = full_reply
            session_data["remaining_days"] = round(remaining, 1)

        # Save to DB in a new session
        prompt_tokens = sum(len(m.get("content", "")) // 2 for m in messages)
        completion_tokens = len(full_reply) // 2
        model_used = settings.DEEPSEEK_MODEL

        async with async_session_factory() as db:
            try:
                await _save_chat_message(
                    db=db,
                    device_uuid=device_uuid,
                    message=user_message,
                    reply=full_reply,
                    prompt_tokens=prompt_tokens,
                    completion_tokens=completion_tokens,
                    model_used=model_used,
                )
                await db.commit()
            except Exception as save_err:
                logger.warning(f"Failed to save streaming chat to DB: {save_err}")
                await db.rollback()

    except httpx.HTTPStatusError as e:
        logger.error(f"DeepSeek streaming API error: {e.response.status_code} {e.response.text}")
        session_data = _stream_cache.get(session_id)
        if session_data:
            session_data["done"] = True
            session_data["error"] = "AI服务暂时不可用，请稍后再试"
    except Exception as e:
        logger.error(f"Stream background task {session_id} failed: {e}")
        session_data = _stream_cache.get(session_id)
        if session_data:
            session_data["done"] = True
            session_data["error"] = str(e)

    # Cleanup stale sessions periodically
    _cleanup_stream_cache()


# ---------------------------------------------------------------------------
# Endpoints
# ---------------------------------------------------------------------------


@router.post("/chat", response_model=ChatResponse)
async def chat(request: ChatRequest, db: AsyncSession = Depends(get_db)):
    """AI对话 — 核心接口。"""
    activation = await _get_active_activation(request.device_uuid, db)
    if not activation:
        raise HTTPException(status_code=403, detail="体验已到期，请购买体验卡")

    # Calculate remaining days
    now = datetime.now(timezone.utc)
    expires = activation.expires_at
    if expires.tzinfo is None:
        expires = expires.replace(tzinfo=timezone.utc)
    remaining = max(0.0, (expires - now).total_seconds() / 86400.0)

    # Build message list for DeepSeek
    messages = [
        {
            "role": "system",
            "content": "你是「AI小智」，AI智享家的智能助手。回复简洁直接，每次最多3-4句，不啰嗦、不自我介绍。"
            "请用中文回答，语气亲切自然，像朋友一样聊天。回答简洁明了，不要过于啰嗦。",
        }
    ]

    # Add history if provided
    if request.history:
        for h in request.history[-10:]:  # max 10 history turns
            role = h.get("role", "user")
            content = h.get("content", "")
            if role in ("user", "assistant"):
                messages.append({"role": role, "content": content})

    # Add current message
    messages.append({"role": "user", "content": request.message})

    # Call DeepSeek
    try:
        reply, prompt_tokens, completion_tokens = await _call_deepseek(messages)
    except httpx.HTTPStatusError as e:
        logger.error(f"DeepSeek API error: {e.response.status_code} {e.response.text}")
        raise HTTPException(status_code=502, detail="AI服务暂时不可用，请稍后再试")
    except Exception as e:
        logger.error(f"DeepSeek API call failed: {e}")
        raise HTTPException(status_code=502, detail="AI服务暂时不可用，请稍后再试")

    # Save to database
    model_used = settings.DEEPSEEK_MODEL
    await _save_chat_message(
        db=db,
        device_uuid=request.device_uuid,
        message=request.message,
        reply=reply,
        prompt_tokens=prompt_tokens,
        completion_tokens=completion_tokens,
        model_used=model_used,
    )

    return ChatResponse(
        reply=reply,
        remaining_days=round(remaining, 1),
        usage={"prompt_tokens": prompt_tokens, "completion_tokens": completion_tokens},
    )


@router.get("/remaining", response_model=RemainingResponse)
async def remaining(
    device_uuid: str = Query(..., description="设备标识"),
    db: AsyncSession = Depends(get_db),
):
    """查询剩余 AI 体验时长。"""
    activation = await _get_active_activation(device_uuid, db)
    if not activation:
        return RemainingResponse(
            remaining_days=0.0, expires_at=None, is_active=False
        )

    now = datetime.now(timezone.utc)
    expires = activation.expires_at
    if expires.tzinfo is None:
        expires = expires.replace(tzinfo=timezone.utc)
    remaining_days = max(0.0, (expires - now).total_seconds() / 86400.0)

    return RemainingResponse(
        remaining_days=round(remaining_days, 1),
        expires_at=expires.isoformat(),
        is_active=remaining_days > 0,
    )


@router.post("/chat/history")
async def chat_history(
    request: HistoryRequest,
    db: AsyncSession = Depends(get_db),
):
    """查询最近的 AI 对话记录。"""
    stmt = (
        select(LuckyReading)
        .where(
            LuckyReading.device_uuid == request.device_uuid,
            LuckyReading.category == "chat",
            LuckyReading.is_user_message.isnot(None),
        )
        .order_by(LuckyReading.created_at.desc())
        .limit(request.limit)
    )
    result = await db.execute(stmt)
    records = result.scalars().all()

    history = []
    for r in reversed(records):  # oldest first
        history.append(
            {
                "role": "user" if r.is_user_message else "assistant",
                "content": r.reading_text or "",
                "created_at": r.created_at.isoformat() if r.created_at else None,
            }
        )

    return {"status": "ok", "data": history, "total": len(history)}


@router.post("/chat/stream")
async def chat_stream(request: ChatRequest, db: AsyncSession = Depends(get_db)):
    """
    Start streaming chat (POST + polling approach).

    1. Client POSTs message, gets back session_id
    2. Client polls GET /api/ai/chat/poll/{session_id} for tokens

    Compatible with WeChat X5 kernel (no ReadableStream needed).
    """
    activation = await _get_active_activation(request.device_uuid, db)
    if not activation:
        raise HTTPException(status_code=403, detail="体验已到期，请购买体验卡")

    # Calculate remaining days (for quick feedback)
    now = datetime.now(timezone.utc)
    expires = activation.expires_at
    if expires.tzinfo is None:
        expires = expires.replace(tzinfo=timezone.utc)
    remaining = max(0.0, (expires - now).total_seconds() / 86400.0)

    # Build message list for DeepSeek
    messages = [
        {
            "role": "system",
            "content": "你是「AI小智」，AI智享家的智能助手。回复简洁直接，每次最多3-4句，不啰嗦、不自我介绍。"
            "请用中文回答，语气亲切自然，像朋友一样聊天。回答简洁明了，不要过于啰嗦。",
        }
    ]

    # Add history if provided
    if request.history:
        for h in request.history[-10:]:  # max 10 history turns
            role = h.get("role", "user")
            content = h.get("content", "")
            if role in ("user", "assistant"):
                messages.append({"role": role, "content": content})

    # Add current message
    messages.append({"role": "user", "content": request.message})

    # Create streaming session
    session_id = str(uuid4())
    _stream_cache[session_id] = {
        "tokens_list": [],
        "partial_reply": "",
        "done": False,
        "full_reply": "",
        "error": None,
        "remaining_days": None,
        "created_at": time.time(),
    }

    # Start background streaming task
    asyncio.create_task(
        _run_stream_background(
            session_id=session_id,
            messages=messages,
            activation=activation,
            device_uuid=request.device_uuid,
            user_message=request.message,
        )
    )

    return {
        "session_id": session_id,
        "remaining_days": round(remaining, 1),
    }


@router.get("/chat/poll/{session_id}")
async def chat_poll(session_id: str):
    """
    Poll streaming result by session_id.

    Returns:
        done: bool — whether streaming is complete
        partial_reply: str — reply content so far
        full_reply: str — set only when done
        remaining_days: float — set only when done
        error: str — set if an error occurred
    """
    session = _stream_cache.get(session_id)
    if not session:
        raise HTTPException(status_code=404, detail="Session not found or expired")

    result: dict[str, object] = {
        "done": session["done"],
        "partial_reply": session.get("partial_reply", ""),
    }
    if session["done"]:
        result["full_reply"] = session.get("full_reply", "")
        result["remaining_days"] = session.get("remaining_days")
        if session.get("error"):
            result["error"] = session["error"]

    return result
