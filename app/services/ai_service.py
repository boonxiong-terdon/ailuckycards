"""
AI Service — 运势生成 + 祝福语生成。

实际使用 DeepSeek API，无 API key 时使用预设模板降级。

v0.2: 从 mock 数据迁移为真实 DeepSeek API 集成。
"""

from __future__ import annotations

import json
import random

from app.config import settings

# ---------------------------------------------------------------------------
# Preset fortune templates (fallback when DeepSeek is unavailable)
# ---------------------------------------------------------------------------

FORTUNES = [
    {
        "poem": "云开见月明，风起正扬帆",
        "reading": "近来运势渐入佳境，之前的付出即将看到回报。保持耐心，机会就在转角处。",
        "score": 85,
        "interpretation": "你已默默耕耘了很久，现在是收获的季节。无论是事业还是人际关系，都将迎来新的转机。继续保持你一贯的沉稳与努力，幸运之门即将为你敞开。",
    },
    {
        "poem": "海阔凭鱼跃，天高任鸟飞",
        "reading": "你的才华正在被更多人看到，大胆展示自己吧。本月适合拓展人脉和开启新项目。",
        "score": 92,
        "interpretation": "能量充沛，正是大展拳脚的好时机。你所积累的经验和资源将在这段时间发挥最大效用。不要畏惧挑战，因为你的能力远超自己的预期。",
    },
    {
        "poem": "春种一粒粟，秋收万颗子",
        "reading": "好事多磨，今日的耐心会换来明日的硕果。继续保持节奏，不要被短期波动影响。",
        "score": 72,
        "interpretation": "有时候最艰难的路恰恰是最正确的路。你此刻的坚持正在为未来的突破积蓄力量。适当放慢脚步，反而能看清更远的方向。",
    },
    {
        "poem": "山重水复疑无路，柳暗花明又一村",
        "reading": "看似陷入困境，实则转机已至。换个角度思考，惊喜就在下一个路口。",
        "score": 65,
        "interpretation": "当所有路都看似不通时，往往意味着新路即将出现。不要被眼前的迷雾困扰，保持开放的心态，机会将在你最不经意的时候敲响门扉。",
    },
    {
        "poem": "心有灵犀一点通，身无彩凤双飞翼",
        "reading": "情感运势走高，适合表达心意。单身者有望遇到灵魂契合之人，有伴者关系更亲密。",
        "score": 88,
        "interpretation": "人与人的缘分有时就在一念之间。你的真诚与细腻正在被身边的人感知。若是心中有话，不妨大胆说出来，因为对方可能也在等待你的回应。",
    },
    {
        "poem": "宝剑锋从磨砺出，梅花香自苦寒来",
        "reading": "近期的努力正在酝酿质的飞跃。保持专注，成功就在不远处。",
        "score": 78,
        "interpretation": "所有的磨砺都是为了更好的绽放。你所经历的一切困难都在塑造更强大的自己。不要轻视每一个小小的进步，它们终将汇聚成巨大的成就。",
    },
    {
        "poem": "长风破浪会有时，直挂云帆济沧海",
        "reading": "大展宏图之时已近。事业运势强劲，适合做重要决策或开启新项目。",
        "score": 95,
        "interpretation": "你正站在一个重要的节点上。过去的所有准备都将在这段时间得到验证。勇敢迈出那一步，世界会为你的魄力让路。",
    },
    {
        "poem": "静水流深，闻喧享静",
        "reading": "本周宜静不宜动，适合沉淀和复盘。减少不必要的社交，给自己留一些独处的时间。",
        "score": 55,
        "interpretation": "有时候不做什么比做什么更重要。这段时间更适合向内探索而非向外扩张。读一本好书，或只是安静地坐着，灵感会在宁静中自然涌现。",
    },
    {
        "poem": "众里寻他千百度，蓦然回首",
        "reading": "你一直在寻找的答案，其实就在身边。不要向外求索太远，回归本心。",
        "score": 80,
        "interpretation": "我们常常把注意力放在远方，而忽略了触手可及的珍贵。你所寻求的答案、资源或帮助，可能一直都在你身边，只是你未曾留意。慢下来，看看周围。",
    },
    {
        "poem": "天生我材必有用，千金散尽还复来",
        "reading": "财运亨通，付出终有回报。但记得节制，积谷防饥才是长久之道。",
        "score": 82,
        "interpretation": "你的才华本身就是最大的财富。近期的财务运势看涨，但真正的富足在于懂得管理。收获的同时别忘了未雨绸缪，让好运持续更久。",
    },
]

BLESSING_TEMPLATES = [
    "送你一张{sender}精心准备的{card_name}，愿你每天都充满惊喜与好运！🌟",
    "这是{sender}为你送上的{card_name}，愿幸运与快乐永远伴随你左右！✨",
    "{sender}惦记着你，特意准备了这张{card_name}，愿你的世界充满温暖与美好！💫",
    "一份来自{sender}的心意：{card_name}，愿你笑口常开，好运自来！🎉",
    "{sender}说你是最重要的人，所以送你这张{card_name}，愿你的每一天都闪闪发光！⭐",
    "铛铛铛！{sender}送来的{card_name}已到站，请查收这份专属好运！🎁",
    "猜猜谁在想你？{sender}带着{card_name}来啦，愿幸运与你同在！🍀",
    "嘘——{sender}偷偷给你准备了{card_name}，不要声张，悄悄收下这份好运吧！🤫",
    "注意查收！{sender}的{card_name}正在派送中，预计送达时间：马上！🚀",
    "不是吧不是吧，还有人没收过{sender}送的{card_name}？今天你就是那个幸运儿！🎯",
]

# ---------------------------------------------------------------------------
# Fortune categories
# ---------------------------------------------------------------------------

CATEGORIES = ["fortune", "love", "career", "wealth"]


def _get_preset_reading(card_type: str) -> dict:
    """从预设模板中随机选取一条运势签文。"""
    fortune = random.choice(FORTUNES)
    category = random.choice(CATEGORIES)
    # 对幸运分做小幅随机扰动，让每次看起来不同
    score = max(1, min(99, fortune["score"] + random.randint(-5, 5)))
    return {
        "reading_text": fortune["reading"],
        "lucky_score": score,
        "poem": fortune["poem"],
        "interpretation": fortune["interpretation"],
        "category": category,
        "ai_model": "preset",
    }


async def generate_reading(card_type: str) -> dict:
    """生成运势签文。

    返回 dict，结构与 LuckyReading 模型字段对应：
        reading_text, lucky_score, poem, interpretation, category, ai_model

    Args:
        card_type: 卡种名称（如 "OpenClaw 3天尝鲜卡"），用于定制上下文

    Returns:
        运势签文 dict
    """
    # 检查是否有 DeepSeek API key
    api_key = getattr(settings, "DEEPSEEK_API_KEY", None) or ""
    if api_key and api_key not in ("", "mock-ai-key"):
        try:
            return await _call_deepseek_reading(card_type, api_key)
        except Exception:
            # API 失败，降级到 preset
            pass

    return _get_preset_reading(card_type)


async def _call_deepseek_reading(card_type: str, api_key: str) -> dict:
    """调用 DeepSeek API 生成运势签文。"""
    prompt = f"""
你是一个AI运势占卜大师。请为一张名为「{card_type}」的幸运体验卡生成运势签文。

要求：
1. 签诗：四句古诗风格的签诗（每句7言，共28字），不要引用已有古诗，自己创作
2. 幸运分：1-99之间的整数
3. 白话解读：2-3句话，说人话，有温情
4. 运势正文：一句话总结，朗朗上口

请以JSON格式返回：
{{
    "poem": "四句签诗",
    "reading": "运势总结（一句话）",
    "score": 整数,
    "interpretation": "白话解读（2-3句）"
}}
"""
    import httpx
    async with httpx.AsyncClient(timeout=30) as client:
        resp = await client.post(
            "https://api.deepseek.com/v1/chat/completions",
            headers={
                "Authorization": f"Bearer {api_key}",
                "Content-Type": "application/json",
            },
            json={
                "model": "deepseek-chat",
                "messages": [{"role": "user", "content": prompt}],
                "temperature": 0.9,
                "max_tokens": 1024,
            },
        )
        resp.raise_for_status()
        data = resp.json()
        content = data["choices"][0]["message"]["content"]
        # Extract JSON from response (handle markdown code blocks)
        content = content.strip()
        if content.startswith("```"):
            content = content.split("\n", 1)[1].rsplit("```", 1)[0].strip()
        result = json.loads(content)

    category = random.choice(CATEGORIES)
    score = max(1, min(99, result.get("score", 50)))
    return {
        "reading_text": result.get("reading", ""),
        "lucky_score": score,
        "poem": result.get("poem", ""),
        "interpretation": result.get("interpretation", ""),
        "category": category,
        "ai_model": "deepseek",
    }


async def generate_blessing(sender: str, card_name: str) -> str:
    """生成祝福语。

    如果有 DeepSeek API key，调用 AI 生成个性化祝福语；
    否则从预设模板中选取。

    Args:
        sender: 发送者名称
        card_name: 卡片名称（如 "OpenClaw 3天尝鲜卡"）

    Returns:
        祝福语文本
    """
    api_key = getattr(settings, "DEEPSEEK_API_KEY", None) or ""
    if api_key and api_key not in ("", "mock-ai-key"):
        try:
            return await _call_deepseek_blessing(sender, card_name, api_key)
        except Exception:
            pass

    template = random.choice(BLESSING_TEMPLATES)
    return template.format(sender=sender, card_name=card_name)


async def _call_deepseek_blessing(sender: str, card_name: str, api_key: str) -> str:
    """调用 DeepSeek API 生成祝福语。"""
    prompt = f"""
你是一个温暖有趣的AI助手。请为「{sender}」写给朋友的「{card_name}」写一句祝福语。

要求：
- 一句话，15-30个字
- 温暖、有趣、不油腻
- 不要使用"愿""祝""希望"等传统祝福开头
- 风格轻松自然，像朋友之间的对话
"""
    import httpx
    async with httpx.AsyncClient(timeout=30) as client:
        resp = await client.post(
            "https://api.deepseek.com/v1/chat/completions",
            headers={
                "Authorization": f"Bearer {api_key}",
                "Content-Type": "application/json",
            },
            json={
                "model": "deepseek-chat",
                "messages": [{"role": "user", "content": prompt}],
                "temperature": 0.8,
                "max_tokens": 256,
            },
        )
        resp.raise_for_status()
        data = resp.json()
        return data["choices"][0]["message"]["content"].strip()
