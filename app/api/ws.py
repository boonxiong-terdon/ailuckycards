"""WebSocket — 实时推送（拆卡通知、送礼通知等）。"""

from __future__ import annotations

import json
import logging
import uuid
from typing import Any

from fastapi import APIRouter, WebSocket, WebSocketDisconnect

logger = logging.getLogger(__name__)

router = APIRouter()

# 在线用户连接池: {user_id: WebSocket}
active_connections: dict[str, WebSocket] = {}


async def push_to_user(user_id: str, event: str, data: dict[str, Any]) -> bool:
    """向指定用户推送消息。

    Args:
        user_id: 目标用户ID
        event: 事件类型 (如 gift_received, card_opened)
        data: 消息数据

    Returns:
        是否推送成功
    """
    ws = active_connections.get(user_id)
    if ws is None:
        logger.info(f"用户 {user_id} 不在线，跳过推送")
        return False

    try:
        payload = json.dumps({"event": event, "data": data}, default=str)
        await ws.send_text(payload)
        logger.info(f"推送成功: user={user_id} event={event}")
        return True
    except Exception as e:
        logger.error(f"推送失败: user={user_id} event={event} error={e}")
        active_connections.pop(user_id, None)
        return False


@router.websocket("/ws/{user_id}")
async def websocket_endpoint(websocket: WebSocket, user_id: str):
    """WebSocket连接端点。

    客户端连接: ws://host:port/ws/{user_id}
    认证后建立长连接，接收实时推送。
    """
    # 验证user_id
    try:
        uuid.UUID(user_id)
    except ValueError:
        await websocket.close(code=4000, reason="无效用户ID")
        return

    await websocket.accept()
    active_connections[user_id] = websocket
    logger.info(f"WebSocket连接: user={user_id}")

    try:
        # 发送连接确认
        await websocket.send_json({
            "event": "connected",
            "data": {"user_id": user_id, "message": "连接成功"},
        })

        # 保持连接，接收客户端消息
        while True:
            data = await websocket.receive_text()
            # MVP阶段只保持心跳
            try:
                msg = json.loads(data)
                if msg.get("type") == "ping":
                    await websocket.send_json({"event": "pong"})
            except json.JSONDecodeError:
                pass

    except WebSocketDisconnect:
        logger.info(f"WebSocket断开: user={user_id}")
    except Exception as e:
        logger.error(f"WebSocket异常: user={user_id} error={e}")
    finally:
        active_connections.pop(user_id, None)
        logger.info(f"WebSocket清理: user={user_id}")
