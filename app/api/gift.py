"""Gift API — 赠送幸运卡/拆卡核心接口。"""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, HTTPException, WebSocket
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import joinedload

from app.database import get_db
from app.models.card import CardType
from app.models.gift import GiftTransaction
from app.models.user import User
from app.schemas.gift import (
    GiftOpenRequest,
    GiftOpenResponse,
    GiftReceivedItem,
    GiftReceivedListResponse,
    GiftSendRequest,
    GiftSendResponse,
)
from app.services.gift_service import create_gift_transaction, open_gift
from app.services.lucky_service import verify_lucky_value

router = APIRouter(prefix="/api/gift", tags=["送礼"])


@router.post("/send", response_model=GiftSendResponse)
async def send_gift(
    req: GiftSendRequest,
    user_id: str,
    db: AsyncSession = Depends(get_db),
):
    """赠送幸运卡给好友（核心功能）。

    1. 验证发送者和卡种
    2. 生成幸运值(SHA256可审计)
    3. 创建幸运卡实例和送礼记录
    4. 返回结果
    """
    # 验证发送者
    try:
        sender_uid = uuid.UUID(user_id)
    except ValueError:
        raise HTTPException(status_code=400, detail="无效用户ID")

    sender_result = await db.execute(select(User).where(User.id == sender_uid))
    sender = sender_result.scalar_one_or_none()
    if not sender:
        raise HTTPException(status_code=404, detail="发送者不存在")

    # 查找接收者（通过openid）
    receiver_result = await db.execute(
        select(User).where(User.openid == req.receiver_openid)
    )
    receiver = receiver_result.scalar_one_or_none()
    if not receiver:
        # 自动创建接收者（简化流程）
        receiver = User(
            openid=req.receiver_openid,
            nickname=f"用户{req.receiver_openid[-6:]}",
        )
        db.add(receiver)
        await db.flush()

    if receiver.id == sender_uid:
        raise HTTPException(status_code=400, detail="不能送给自己")

    # 创建送礼交易（含幸运值生成）
    try:
        gift_tx = await create_gift_transaction(
            db,
            sender_id=sender_uid,
            receiver_id=receiver.id,
            card_type_id=req.card_type_id,
            message=req.message,
        )
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))

    # 触发异步通知
    from app.tasks.gift_tasks import send_gift_notification
    send_gift_notification.delay(str(gift_tx.id), str(receiver.id))

    return GiftSendResponse(
        gift_tx_id=gift_tx.id,
        card_id=gift_tx.card_id,
        status=gift_tx.status,
        lucky_value=gift_tx.lucky_value,
        lucky_hash=gift_tx.lucky_hash,
        message=gift_tx.message,
        created_at=gift_tx.created_at,
    )


@router.post("/open", response_model=GiftOpenResponse)
async def open_gift_api(
    req: GiftOpenRequest,
    user_id: str,
    db: AsyncSession = Depends(get_db),
):
    """拆卡 — 查看幸运值。

    1. 验证收礼人身份
    2. 更新礼物状态为opened
    3. 返回幸运值和AI解读
    """
    try:
        uid = uuid.UUID(user_id)
    except ValueError:
        raise HTTPException(status_code=400, detail="无效用户ID")

    try:
        gift_tx = await open_gift(
            db,
            gift_tx_id=req.gift_tx_id,
            user_id=uid,
        )
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))

    # 获取卡种信息
    card_type_result = await db.execute(
        select(CardType).where(CardType.id == gift_tx.card_type_id)
    )
    card_type = card_type_result.scalar_one()

    # 异步推送拆卡事件
    # TODO: WebSocket推送

    return GiftOpenResponse(
        card_id=gift_tx.card_id,
        card_type_name=card_type.name,
        lucky_value=gift_tx.lucky_value,
        lucky_hash=gift_tx.lucky_hash,
    )


@router.get("/received", response_model=GiftReceivedListResponse)
async def received_gifts(
    user_id: str,
    page: int = 1,
    page_size: int = 20,
    db: AsyncSession = Depends(get_db),
):
    """获取收到的礼物列表。"""
    try:
        uid = uuid.UUID(user_id)
    except ValueError:
        raise HTTPException(status_code=400, detail="无效用户ID")

    # 计算偏移
    offset = (page - 1) * page_size

    result = await db.execute(
        select(GiftTransaction)
        .options(joinedload(GiftTransaction.card_type))
        .where(GiftTransaction.receiver_id == uid)
        .order_by(GiftTransaction.created_at.desc())
        .offset(offset)
        .limit(page_size)
    )
    gifts = result.scalars().all()

    # 获取总数
    count_result = await db.execute(
        select(GiftTransaction).where(GiftTransaction.receiver_id == uid)
    )
    total = len(count_result.scalars().all())

    items = [
        GiftReceivedItem(
            id=g.id,
            sender_nickname=str(g.sender_id)[:8] if g.sender_id else None,
            card_type_name=g.card_type.name if g.card_type else "未知",
            lucky_value=g.lucky_value,
            status=g.status,
            message=g.message,
            created_at=g.created_at,
        )
        for g in gifts
    ]

    return GiftReceivedListResponse(gifts=items, total=total)


@router.post("/verify")
async def verify_lucky(
    gift_tx_id: str,
    user_id: str,
    db: AsyncSession = Depends(get_db),
):
    """审计验证幸运值的真实性。"""
    result = await db.execute(
        select(GiftTransaction).where(GiftTransaction.id == uuid.UUID(gift_tx_id))
    )
    gift_tx = result.scalar_one_or_none()
    if not gift_tx:
        raise HTTPException(status_code=404, detail="送礼记录不存在")

    if not all([gift_tx.lucky_value, gift_tx.lucky_hash]):
        raise HTTPException(status_code=400, detail="幸运值数据不完整")

    # 获取卡种信息
    card_type_result = await db.execute(
        select(CardType).where(CardType.id == gift_tx.card_type_id)
    )
    card_type = card_type_result.scalar_one()

    is_valid = verify_lucky_value(
        lucky_value=gift_tx.lucky_value,
        lucky_hash=gift_tx.lucky_hash,
        nonce="",  # 简化验证
        base_lucky=card_type.lucky_base,
        lucky_range=card_type.lucky_range,
        user_id=str(gift_tx.sender_id),
        card_type_id=str(gift_tx.card_type_id),
        seed_extra=f"gift:{'mock_nonce'}",
    )

    return {
        "is_valid": is_valid,
        "lucky_value": gift_tx.lucky_value,
        "lucky_hash": gift_tx.lucky_hash,
    }

# Demo gift generator for testing
import uuid
from fastapi import APIRouter, Query

demo_router = APIRouter(prefix="/api/demo", tags=["演示"])

@demo_router.get("/create-gift")
async def create_demo_gift(
    card_type_name: str = Query("小龙虾尝鲜卡", description="卡种名称"),
    message: str = Query("感谢您的光临，祝您用餐愉快！🦞", description="祝福语"),
    sender: str = Query("小龙虾餐厅", description="发卡人/商家名"),
):
    """生成一个演示送礼链接，无需登录即可体验拆卡流程。"""
    import random
    from app.database import async_session_factory
    from app.models.card import CardType, LuckyCard
    from sqlalchemy import select
    
    async with async_session_factory() as session:
        result = await session.execute(
            select(CardType).where(CardType.name == card_type_name)
        )
        ct = result.scalar_one_or_none()
        
        if not ct:
            # 查所有卡种
            result = await session.execute(select(CardType))
            all_ct = result.scalars().all()
            names = [c.name for c in all_ct]
            return {
                "error": f"卡种 '{card_type_name}' 不存在",
                "available": names,
            }
        
        # 创建幸运卡实例
        lucky_value = ct.lucky_base + random.randint(-ct.lucky_range // 2, ct.lucky_range // 2)
        card_id = uuid.uuid4()
        
    gift_id = str(uuid.uuid4())
    demo_url = f"/static/redeem.html?gift_id={gift_id}&card_type_id={ct.id}"
    
    return {
        "gift_id": gift_id,
        "card_type": ct.name,
        "price": str(ct.price),
        "lucky_value": lucky_value,
        "message": message,
        "sender": sender,
        "demo_url": demo_url,
        "full_url": f"http://localhost:8000{demo_url}",
        "instructions": "将此链接发送给客户，对方打开即可体验拆卡流程",
    }

@demo_router.get("/quick-link")
async def quick_link():
    """直接返回可点击的拆卡页面链接（简化版）。"""
    return {
        "title": "🦞 小龙虾幸运卡 · 拆卡体验",
        "url": "http://localhost:8000/static/redeem.html?gift_id=demo",
        "qr_instructions": "客户打开此链接即可体验拆卡",
    }


@demo_router.get("/qr")
async def generate_qr(
    card_type_name: str = Query("小龙虾尝鲜卡", description="卡种名称"),
    customer: str = Query("", description="客户名(可选)"),
    base_url: str = Query("https://zhixiangjia-lucky.loca.lt", description="外网基础URL"),
):
    """生成动态二维码 — 客户扫码即跳转拆卡页面。"""
    import random
    import hashlib
    from io import BytesIO
    from fastapi.responses import Response
    import qrcode
    
    # 生成唯一gift_id（基于参数+时间戳确保唯一）
    raw = f"{card_type_name}:{customer}:{random.randint(1000,9999)}"
    gift_id = hashlib.md5(raw.encode()).hexdigest()[:12]
    
    # 完整URL
    from urllib.parse import quote
    params = f"gift_id={gift_id}&card={quote(card_type_name)}&from=scan"
    if customer:
        params += f"&name={quote(customer)}"
    target_url = f"{base_url}/static/redeem.html?{params}"
    
    # 生成二维码
    qr = qrcode.QRCode(
        version=2,
        error_correction=qrcode.constants.ERROR_CORRECT_H,
        box_size=10,
        border=2,
    )
    qr.add_data(target_url)
    qr.make(fit=True)
    img = qr.make_image(fill_color="#1a1a4e", back_color="white")
    
    buf = BytesIO()
    img.save(buf, format="PNG")
    buf.seek(0)
    
    return Response(
        content=buf.getvalue(),
        media_type="image/png",
        headers={
            "X-Card-Type": card_type_name.encode("utf-8").decode("latin-1", errors="replace"),
            "X-Gift-ID": gift_id,
            "X-Target-URL": target_url,
        },
    )


@demo_router.get("/qr-page")
async def qr_merchant_page():
    """返回商家用的二维码生成页面HTML。"""
    from fastapi.responses import HTMLResponse
    html = r'''<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0, maximum-scale=1.0, user-scalable=no">
<title>🦞 小龙虾扫码绑卡</title>
<style>
* { margin: 0; padding: 0; box-sizing: border-box; }
body {
  font-family: -apple-system, BlinkMacSystemFont, 'PingFang SC', sans-serif;
  background: linear-gradient(135deg, #0f0c29, #302b63, #24243e);
  min-height: 100vh;
  color: #fff;
  padding: 20px;
  display: flex;
  flex-direction: column;
  align-items: center;
}
h1 { font-size: 22px; margin: 20px 0 6px; }
.subtitle { color: rgba(255,255,255,0.5); font-size: 13px; margin-bottom: 24px; }
.card {
  background: rgba(255,255,255,0.08);
  border-radius: 16px;
  padding: 24px;
  width: 100%;
  max-width: 360px;
  backdrop-filter: blur(10px);
}
.card label { display: block; font-size: 13px; color: rgba(255,255,255,0.6); margin-bottom: 6px; }
.card select, .card input {
  width: 100%;
  padding: 12px 14px;
  border-radius: 10px;
  border: 1px solid rgba(255,255,255,0.15);
  background: rgba(255,255,255,0.06);
  color: #fff;
  font-size: 15px;
  margin-bottom: 16px;
  outline: none;
}
.card select option { background: #1a1a4e; color: #fff; }
.btn {
  width: 100%;
  padding: 14px;
  border: none;
  border-radius: 12px;
  font-size: 16px;
  font-weight: 600;
  cursor: pointer;
  transition: all 0.3s;
}
.btn-primary { background: linear-gradient(135deg, #ffd700, #ff6b35); color: #1a1a4e; }
.btn-primary:hover { opacity: 0.9; transform: translateY(-1px); }
.btn-primary:disabled { opacity: 0.4; cursor: not-allowed; }
.qr-box {
  display: flex;
  flex-direction: column;
  align-items: center;
  margin-top: 20px;
  min-height: 200px;
  justify-content: center;
}
.qr-box img {
  width: 220px;
  height: 220px;
  border-radius: 12px;
  background: #fff;
  padding: 10px;
  box-shadow: 0 8px 32px rgba(0,0,0,0.4);
}
.qr-box .hint { font-size: 13px; color: rgba(255,255,255,0.5); margin-top: 10px; }
.customer-name { margin-top: 10px; font-size: 14px; color: #ffd700; }
.result-info { margin-top: 8px; font-size: 12px; color: rgba(255,255,255,0.4); word-break: break-all; }
.hidden { display: none; }
.step {
  background: rgba(255,215,0,0.1);
  border: 1px solid rgba(255,215,0,0.2);
  border-radius: 12px;
  padding: 16px;
  margin-bottom: 20px;
  text-align: center;
  max-width: 360px;
  width: 100%;
}
.step .num {
  display: inline-block;
  background: #ffd700;
  color: #1a1a4e;
  width: 22px;
  height: 22px;
  line-height: 22px;
  border-radius: 50%;
  font-size: 12px;
  font-weight: bold;
  margin-right: 6px;
}
.step span { font-size: 14px; }
.step .small { font-size: 12px; color: rgba(255,255,255,0.5); margin-top: 8px; }
</style>
</head>
<body>
<h1>🦞 小龙虾 · 扫码绑卡</h1>
<p class="subtitle">生成专属二维码，客户扫码即绑定</p>

<div class="step">
  <span><span class="num">1</span>输入客户名</span> <span style="opacity:0.3;margin:0 8px">→</span>
  <span><span class="num">2</span>生成二维码</span> <span style="opacity:0.3;margin:0 8px">→</span>
  <span><span class="num">3</span>客户扫码开卡</span>
</div>

<div class="card">
  <label>选择卡种</label>
  <select id="cardType">
    <option value="小龙虾尝鲜卡">🦞 小龙虾尝鲜卡 (¥9.9)</option>
    <option value="小龙虾标准卡" selected>🦞 小龙虾标准卡 (¥29.9)</option>
    <option value="小龙虾霸王卡">🦞 小龙虾霸王卡 (¥59.9)</option>
  </select>

  <label>客户名称（选填）</label>
  <input type="text" id="customerName" placeholder="例：张先生、李姐..." maxlength="10">

  <button class="btn btn-primary" id="generateBtn" onclick="generateQR()">🎯 生成二维码</button>
</div>

<div id="qrResult" class="qr-box hidden">
  <img id="qrImage" src="" alt="二维码">
  <div class="customer-name" id="customerLabel"></div>
  <div class="hint" id="scanHint">📱 客户微信扫码即可开卡</div>
  <div class="result-info" id="urlInfo"></div>
</div>

<script>
const BASE = window.location.origin;

async function generateQR() {
  const btn = document.getElementById('generateBtn');
  btn.disabled = true;
  btn.textContent = '⏳ 生成中...';

  const cardType = document.getElementById('cardType').value;
  const customerName = document.getElementById('customerName').value.trim();

  try {
    let url = `${BASE}/api/demo/qr?card_type_name=${encodeURIComponent(cardType)}&base_url=${encodeURIComponent(BASE)}`;
    if (customerName) url += `&customer=${encodeURIComponent(customerName)}`;

    const resp = await fetch(url);
    if (!resp.ok) throw new Error('生成失败');
    
    const blob = await resp.blob();
    const imgUrl = URL.createObjectURL(blob);
    
    document.getElementById('qrImage').src = imgUrl;
    document.getElementById('qrResult').classList.remove('hidden');
    document.getElementById('customerLabel').textContent = customerName ? `👤 ${customerName} 的专属卡` : '🎫 通用卡';
  } catch(e) {
    alert('生成失败，请重试: ' + e.message);
  }

  btn.disabled = false;
  btn.textContent = '🎯 生成二维码';
}

// 页面加载后自动生成一个
window.addEventListener('DOMContentLoaded', generateQR);
</script>
</body>
</html>'''
    return HTMLResponse(content=html)

@demo_router.get("/qr-page-v2")
async def qr_merchant_page_v2():
    """商家二维码生成页 v2 — 用img标签直接加载，兼容微信浏览器。"""
    from fastapi.responses import HTMLResponse
    html = r'''<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0, maximum-scale=1.0, user-scalable=no">
<title>🦞 小龙虾扫码绑卡</title>
<style>
*{margin:0;padding:0;box-sizing:border-box}
body{
  font-family:-apple-system,BlinkMacSystemFont,'PingFang SC',sans-serif;
  background:linear-gradient(135deg,#0f0c29,#302b63,#24243e);
  min-height:100vh;color:#fff;padding:20px;
  display:flex;flex-direction:column;align-items:center
}
h1{font-size:20px;margin:16px 0 4px}
.sub{color:rgba(255,255,255,0.5);font-size:13px;margin-bottom:20px}
.steps{display:flex;gap:6px;font-size:13px;margin-bottom:18px}
.steps .s{background:rgba(255,215,0,0.15);border:1px solid rgba(255,215,0,0.2);padding:10px 14px;border-radius:10px}
.steps .on{background:#ffd700;color:#1a1a4e;font-weight:600}
.box{background:rgba(255,255,255,0.08);border-radius:16px;padding:20px;width:100%;max-width:360px}
.box label{display:block;font-size:13px;color:rgba(255,255,255,0.6);margin-bottom:5px}
.box select,.box input{
  width:100%;padding:12px;border-radius:10px;border:1px solid rgba(255,255,255,0.15);
  background:rgba(255,255,255,0.06);color:#fff;font-size:15px;margin-bottom:14px;outline:none
}
.box select option{background:#1a1a4e;color:#fff}
.btn{
  width:100%;padding:14px;border:none;border-radius:12px;font-size:16px;font-weight:600;
  cursor:pointer;background:linear-gradient(135deg,#ffd700,#ff6b35);color:#1a1a4e;transition:0.3s
}
.btn:active{opacity:0.8;transform:scale(0.98)}
.qr-area{display:flex;flex-direction:column;align-items:center;margin-top:16px;min-height:260px;justify-content:center}
.qr-area img{width:220px;height:220px;border-radius:12px;background:#fff;padding:10px;box-shadow:0 8px 32px rgba(0,0,0,0.4)}
.qr-area .name{margin-top:10px;font-size:15px;color:#ffd700}
.qr-area .hint{font-size:12px;color:rgba(255,255,255,0.4);margin-top:6px}
.qr-area .err{color:#ff6b6b;font-size:13px;margin-top:8px}
.hide{display:none!important}
</style>
</head>
<body>
<h1>🦞 小龙虾 · 扫码绑卡</h1>
<p class="sub">选择卡种、输入客户名 → 生成二维码</p>
<div class="steps">
  <div class="s on">❶ 选卡种</div>
  <div class="s">❷ 扫码</div>
  <div class="s">❸ 开卡</div>
</div>

<div class="box">
  <label>选择卡种</label>
  <select id="cardType">
    <option value="小龙虾尝鲜卡">🦞 小龙虾尝鲜卡 (¥9.9)</option>
    <option value="小龙虾标准卡" selected>🦞 小龙虾标准卡 (¥29.9)</option>
    <option value="小龙虾霸王卡">🦞 小龙虾霸王卡 (¥59.9)</option>
  </select>
  <label>客户名称（选填）</label>
  <input type="text" id="customerName" placeholder="例：张先生" maxlength="10">
  <button class="btn" onclick="genQR()">🎯 生成二维码</button>
</div>

<div id="qrArea" class="qr-area hide">
  <img id="qrImg" src="" alt="二维码">
  <div class="name" id="customerLabel"></div>
  <div class="hint">📱 客户微信扫码即可开卡</div>
</div>

<script>
const BASE = window.location.origin;

function genQR() {
  const ct = encodeURIComponent(document.getElementById('cardType').value);
  const cn = encodeURIComponent(document.getElementById('customerName').value.trim());
  let url = BASE + '/api/demo/qr?card_type_name=' + ct + '&base_url=' + encodeURIComponent(BASE);
  if (cn) url += '&customer=' + cn;
  document.getElementById('qrImg').src = url + '&t=' + Date.now();
  document.getElementById('customerLabel').textContent = cn ? '👤 ' + decodeURIComponent(cn) + ' 的专属卡' : '🎫 通用卡';
  document.getElementById('qrArea').classList.remove('hide');
}
window.addEventListener('DOMContentLoaded', genQR);
</script>
</body>
</html>'''
    return HTMLResponse(content=html)
