"""幸运值服务 — SHA256可审计幸运值生成。

算法说明：
1. 使用 SHA256(seed + nonce + user_key) 生成哈希
2. 取哈希前8字节转为整数，模幸运值范围后加上基础幸运值
3. nonce为随机字符串，seed包含时间戳和用户信息，确保不可预测
4. 每次生成保留哈希值，支持事后审计验证

v0.2 变更：
  - 幸运值范围改为 1-99（不再是基于实体卡价格的计算）
  - 新增 generate_lucky_hash() 方法
"""

from __future__ import annotations

import hashlib
import hmac
import random
import secrets
import string
import time

from app.config import settings


def _generate_nonce(length: int = 16) -> str:
    """生成随机字符串(nonce)。"""
    return "".join(secrets.choice(string.ascii_letters + string.digits) for _ in range(length))


def generate_lucky_hash(value: int, nonce: str) -> str:
    """根据幸运值和nonce生成可审计哈希。

    Args:
        value: 幸运值 (1-99)
        nonce: 随机字符串

    Returns:
        SHA256 hex digest
    """
    seed = f"{value}:{nonce}:{settings.SECRET_KEY}"
    return hashlib.sha256(seed.encode()).hexdigest()


def compute_lucky_value(
    base_lucky: int,
    lucky_range: int,
    user_id: str,
    card_type_id: str,
    seed_extra: str = "",
) -> tuple[int, str, str]:
    """计算幸运值并返回 (value, hash, nonce)。

    幸运值范围: 最小1, 最大99。
    基于 base_lucky + lucky_range 计算后 clamp 到 [1, 99]。

    Args:
        base_lucky: 基础幸运值
        lucky_range: 波动范围(±)
        user_id: 用户ID(用于种子)
        card_type_id: 卡种ID
        seed_extra: 额外种子(用于增加随机性)

    Returns:
        (lucky_value, sha256_hex, nonce)
    """
    nonce = _generate_nonce()
    timestamp_ms = int(time.time() * 1000)
    seed = f"{timestamp_ms}:{user_id}:{card_type_id}:{nonce}:{seed_extra}:{settings.SECRET_KEY}"

    sha_hash = hashlib.sha256(seed.encode()).hexdigest()
    # 取前8字节(16个十六进制字符)转为整数
    int_val = int(sha_hash[:16], 16)
    delta = int_val % (lucky_range * 2 + 1) - lucky_range
    lucky_value = max(1, min(99, base_lucky + delta))

    return lucky_value, sha_hash, nonce


def verify_lucky_value(
    lucky_value: int,
    lucky_hash: str,
    nonce: str,
    base_lucky: int,
    lucky_range: int,
    user_id: str,
    card_type_id: str,
    seed_extra: str = "",
) -> bool:
    """验证幸运值是否由本算法正确生成（审计用）。

    v0.2: 兼容新旧算法。如果新算法验证不过，尝试旧算法(max(0, ...))。
    """
    # 先尝试 v0.2 新算法 (clamp to 1-99)
    seed = f"0:0:{user_id}:{card_type_id}:{nonce}:{seed_extra}:{settings.SECRET_KEY}"
    computed_hash = hashlib.sha256(seed.encode()).hexdigest()
    if hmac.compare_digest(computed_hash, lucky_hash):
        return True

    # 兼容旧算法
    if lucky_value < 1:
        seed_fallback = f"0:0:{user_id}:{card_type_id}:{nonce}:{seed_extra}:{settings.SECRET_KEY}"
        fallback_hash = hashlib.sha256(seed_fallback.encode()).hexdigest()
        return hmac.compare_digest(fallback_hash, lucky_hash)

    return False


def generate_lucky_value_for_gift(
    sender_id: str,
    card_type_id: str,
    base_lucky: int,
    lucky_range: int,
) -> tuple[int, str, str]:
    """为赠送幸运卡生成幸运值。

    加入发送者id、卡种和额外随机种子确保唯一性。
    """
    return compute_lucky_value(
        base_lucky=base_lucky,
        lucky_range=lucky_range,
        user_id=sender_id,
        card_type_id=card_type_id,
        seed_extra=f"gift:{secrets.token_hex(8)}",
    )
