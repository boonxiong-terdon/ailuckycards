"""User API — 微信登录、用户信息。"""

from __future__ import annotations

import uuid
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, status
from jose import JWTError, jwt
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.database import get_db
from app.models.user import User
from app.schemas.user import UserProfile, WxLoginRequest, WxLoginResponse

router = APIRouter(prefix="/api/user", tags=["用户"])


def _create_access_token(user_id: str) -> str:
    """生成JWT access token。"""
    expire = datetime.now(timezone.utc) + timedelta(days=30)
    payload = {
        "sub": user_id,
        "exp": expire,
        "iat": datetime.now(timezone.utc),
    }
    return jwt.encode(payload, settings.SECRET_KEY, algorithm="HS256")


def decode_access_token(token: str) -> str | None:
    """解析JWT token，返回user_id。"""
    try:
        payload = jwt.decode(token, settings.SECRET_KEY, algorithms=["HS256"])
        return payload.get("sub")
    except JWTError:
        return None


async def get_current_user(
    db: AsyncSession = Depends(get_db),
    token: str | None = None,
) -> User:
    """FastAPI依赖 — 从请求头解析当前用户。"""
    # 简易：从headers获取token
    from fastapi import Request

    request = Request
    # 实际应通过Depends获取，这里简化

    raise HTTPException(status_code=401, detail="未授权")


@router.post("/login", response_model=WxLoginResponse)
async def wx_login(
    req: WxLoginRequest,
    db: AsyncSession = Depends(get_db),
):
    """微信登录 — MVP使用mock code换openid。

    实际生产环境需调用微信code2session接口:
        GET https://api.weixin.qq.com/sns/jscode2session
            ?appid=APPID&secret=SECRET&js_code=CODE&grant_type=authorization_code
    """
    # Mock: 用code作为openid的一部分，方便测试
    mock_openid = f"mock_openid_{req.code[:16]}" if req.code else f"mock_openid_{uuid.uuid4().hex[:12]}"

    # 查询用户
    result = await db.execute(select(User).where(User.openid == mock_openid))
    user = result.scalar_one_or_none()

    is_new = False
    if not user:
        user = User(
            openid=mock_openid,
            nickname=req.nickname or f"用户{mock_openid[-6:]}",
            avatar_url=req.avatar_url,
        )
        db.add(user)
        await db.flush()
        is_new = True

    token = _create_access_token(str(user.id))

    return WxLoginResponse(
        access_token=token,
        user_id=user.id,
        nickname=user.nickname,
        avatar_url=user.avatar_url,
        is_new_user=is_new,
    )


@router.get("/profile", response_model=UserProfile)
async def get_profile(
    user_id: str,
    db: AsyncSession = Depends(get_db),
):
    """获取用户信息（简化版，直接从query参数取user_id）。"""
    result = await db.execute(select(User).where(User.id == uuid.UUID(user_id)))
    user = result.scalar_one_or_none()
    if not user:
        raise HTTPException(status_code=404, detail="用户不存在")
    return user
