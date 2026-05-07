"""Gift-related Celery tasks (e.g. expiry checks, notification push)."""

from __future__ import annotations

from app.tasks.celery_app import celery_app


@celery_app.task
def check_expired_gifts():
    """检查并标记过期礼物（定期任务）。"""
    # TODO: 查询过期gift_transactions，更新状态为expired
    pass


@celery_app.task
def send_gift_notification(gift_tx_id: str, receiver_id: str):
    """异步发送送礼通知。

    Args:
        gift_tx_id: 送礼记录ID
        receiver_id: 收礼人ID
    """
    # TODO: 通过WebSocket推送通知
    pass
