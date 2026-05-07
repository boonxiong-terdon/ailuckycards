"""FastAPI 主入口 — 智享家AILuckyCards。"""

from __future__ import annotations

import logging
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse

from app.api import ai, ai_chat, admin, bind, cards, gift, orders, rank, redeem, users, ws, user_cards
from app.config import settings

logging.basicConfig(
    level=logging.INFO if settings.DEBUG else logging.WARNING,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    """应用生命周期管理。"""
    logger.info(f"🚀 {settings.APP_NAME} 启动中...")
    yield
    logger.info(f"👋 {settings.APP_NAME} 已关闭。")


app = FastAPI(
    title=settings.APP_NAME,
    description="基于幸运卡的社交礼物平台 — 赠人幸运，手留余香",
    version="0.1.0",
    lifespan=lifespan,
)

# CORS
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# 注册路由
app.include_router(users.router)
app.include_router(cards.router)
app.include_router(orders.router)
app.include_router(gift.router)
app.include_router(redeem.router)
app.include_router(bind.router)
app.include_router(ai.router)
app.include_router(ai_chat.router)
app.include_router(rank.router)
app.include_router(ws.router)
app.include_router(gift.demo_router)
app.include_router(user_cards.router)
app.include_router(admin.router)

# 静态文件 — 拆卡页面
static_dir = Path(__file__).parent / "static"
static_dir.mkdir(exist_ok=True)
app.mount("/static", StaticFiles(directory=str(static_dir)), name="static")


@app.get("/")
async def root_page():
    """前端小程序页面。"""
    from fastapi.responses import FileResponse
    miniapp = static_dir / "miniapp.html"
    if miniapp.exists():
        headers = {"Cache-Control": "no-cache, no-store, must-revalidate"}
        return FileResponse(str(miniapp), headers=headers)
    index_html = static_dir / "redeem.html"
    if index_html.exists():
        return FileResponse(str(index_html))
    return {"service": settings.APP_NAME, "version": "0.1.0", "status": "ok"}


@app.get("/ai/chat")
async def ai_chat_page():
    """独立AI聊天页面。"""
    from fastapi.responses import FileResponse
    path = static_dir / "ai-chat.html"
    headers = {"Cache-Control": "no-cache, no-store, must-revalidate"}
    if path.exists():
        return FileResponse(str(path), headers=headers)
    return {"error": "file not found"}


@app.get("/api")

async def root():
    """健康检查。"""
    return {"service": settings.APP_NAME, "version": "0.1.0", "status": "ok"}


@app.get("/health")
async def health():
    """健康检查端点。"""
    return {"status": "healthy", "database": "check_pending"}
