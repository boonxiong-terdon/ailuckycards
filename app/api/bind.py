"""
import re
绑卡 API — 商家为客户生成绑卡二维码，记录开卡信息。"""

from __future__ import annotations

import uuid
import random
import hashlib
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Query, HTTPException
from fastapi.responses import Response, HTMLResponse
from sqlalchemy import select

from app.database import async_session_factory
from app.models.card import CardType, LuckyCard
from app.models.gift import GiftTransaction

router = APIRouter(prefix="/api/bind", tags=["绑卡"])


@router.get("/new")
async def bind_new_card(
    card_type_name: str = Query("OpenClaw 3天尝鲜卡", description="卡种"),
    customer: str = Query(..., min_length=1, max_length=20, description="客户名称"),
    phone: str = Query("", max_length=20, description="客户手机号(选填)"),
    sender: str = Query("AI智享家", description="发卡商家"),
    message: str = Query("送你一张AI体验卡，开启智能之旅！🤖", description="祝福语"),
    base_url: str = Query("https://ai.pangoozn.com", description="外网基础URL"),
):
    """商家为客户创建一张绑卡记录，返回唯一拆卡链接。"""
    try:
        async with async_session_factory() as session:
            # 查找卡种
            result = await session.execute(
                select(CardType).where(CardType.name == card_type_name)
            )
            ct = result.scalar_one_or_none()
            if not ct:
                raise HTTPException(status_code=404, detail=f"卡种 '{card_type_name}' 不存在")

            # 生成幸运值（SHA256可审计）
            raw_val = ct.lucky_base + random.randint(-ct.lucky_range // 2, ct.lucky_range // 2)
            raw_val = max(1, min(999, raw_val))
            nonce = uuid.uuid4().hex[:8]
            lucky_hash = hashlib.sha256(f"{raw_val}:{nonce}".encode()).hexdigest()[:16]

            # 创建 LuckyCard 实例
            card_id = uuid.uuid4()
            card = LuckyCard(
                id=card_id,
                card_type_id=ct.id,
                status="pending",
                lucky_value=raw_val,
                lucky_hash=lucky_hash,
                nonce=nonce,
                expired_at=datetime.now(timezone.utc) + timedelta(days=30),
            )
            session.add(card)
            await session.flush()

            # 创建 GiftTransaction 记录
            MERCHANT_ID = uuid.UUID("00000000-0000-0000-0000-000000000002")
            SYSTEM_ID = uuid.UUID("00000000-0000-0000-0000-000000000001")
            gift_id = uuid.uuid4()
            # message字段存储客户信息: 客户名|手机号|发卡商家|祝福语|卡种名
            structured_msg = f"{customer}|{phone}|{sender}|{message}|{card_type_name}"
            gift = GiftTransaction(
                id=gift_id,
                sender_id=MERCHANT_ID,
                receiver_id=SYSTEM_ID,
                card_id=card_id,
                card_type_id=ct.id,
                status="pending",
                message=structured_msg,
                expired_at=datetime.now(timezone.utc) + timedelta(days=30),
            )
            session.add(gift)
            await session.commit()

            # 客户标识
            customer_id = hashlib.md5(f"{customer}:{phone}:{uuid.uuid4()}".encode()).hexdigest()[:12]

            # 生成唯一拆卡URL
            card_url = f"{base_url.rstrip('/')}/?open={gift_id}"

            # 生成二维码海报（含品牌名+祝福语）— 重新设计科技感/社交感风格
            import qrcode
            from io import BytesIO
            from PIL import Image, ImageDraw, ImageFont
            import textwrap
            import math

            qr = qrcode.QRCode(version=2, error_correction=qrcode.constants.ERROR_CORRECT_H, box_size=12, border=2)
            qr.add_data(card_url)
            qr.make(fit=True)
            qr_img = qr.make_image(fill_color="#1a1a4e", back_color="white").convert("RGBA")

            # 海报尺寸 800×1180 (竖版礼品卡)
            poster_w, poster_h = 800, 1180
            poster = Image.new("RGBA", (poster_w, poster_h), (0, 0, 0, 0))
            draw = ImageDraw.Draw(poster)

            # 渐变背景：深蓝→紫 #0f0c29 → #302b63
            for y in range(poster_h):
                ratio = y / poster_h
                r = int(15 + ratio * 33)   # 0x0f=15 → 0x30=48
                g = int(12 + ratio * 38)   # 0x0c=12 → 0x2b=43
                b = int(41 + ratio * 58)   # 0x29=41 → 0x63=99
                draw.line([(0, y), (poster_w, y)], fill=(r, g, b))

            # 加载字体
            font_paths = [
                "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc",
                "/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc",
                "/usr/share/fonts/truetype/droid/DroidSansFallbackFull.ttf",
                "/usr/share/fonts/truetype/wqy/wqy-zenhei.ttc",
                "/usr/share/fonts/truetype/noto/NotoSansCJK-Regular.ttc",
                "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
                "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf",
            ]
            font_brand = None
            font_subtitle = None
            font_blessing = None
            font_small = None
            FONT_PATH = None
            for fp in font_paths:
                try:
                    font_brand = ImageFont.truetype(fp, 56)
                    font_subtitle = ImageFont.truetype(fp, 24)
                    font_blessing = ImageFont.truetype(fp, 30)
                    font_small = ImageFont.truetype(fp, 20)
                    FONT_PATH = fp
                    break
                except (IOError, OSError):
                    continue
            if font_brand is None:
                font_brand = ImageFont.load_default()
                font_subtitle = ImageFont.load_default()
                font_blessing = ImageFont.load_default()
                font_small = ImageFont.load_default()

            # =====================================================
            # 简约礼品卡新设计：深蓝底 + 金/白字，留白充足
            # =====================================================

            # ==== 顶部品牌标：左上角小字 ====
            brand_text = "⚡ AI智享家"
            draw.text((30, 30), brand_text, fill=(255, 215, 0, 200), font=font_subtitle)

            # ==== 中部：二维码 280px，居中加细白框 ====
            qr_size = 280
            qr_resized = qr_img.resize((qr_size, qr_size), Image.LANCZOS)
            qr_x = (poster_w - qr_size) // 2
            qr_y = 190

            # 细白圆角框
            border_pad = 8
            draw.rounded_rectangle(
                [qr_x - border_pad, qr_y - border_pad,
                 qr_x + qr_size + border_pad, qr_y + qr_size + border_pad],
                radius=18, outline=(255, 255, 255, 80), width=2
            )
            poster.paste(qr_resized, (qr_x, qr_y), qr_resized)

            # ==== 标题：送你一张AI体验卡（金色大字）====
            title_text = "送你一张AI体验卡"
            bbox = draw.textbbox((0, 0), title_text, font=font_brand)
            tw = bbox[2] - bbox[0]
            draw.text(((poster_w - tw) // 2, qr_y + qr_size + 65),
                      title_text, fill=(255, 215, 0, 235), font=font_brand)

            # ==== 祝福语（引用样式：白色+引号）====
            quote_y = qr_y + qr_size + 140
            line_max_chars = 15
            wrapped_msg = textwrap.fill(message, width=line_max_chars)
            msg_lines = wrapped_msg.split("\n")
            blessing_lh = 36
            total_msg_h = len(msg_lines) * blessing_lh

            for i, line in enumerate(msg_lines):
                bbox = draw.textbbox((0, 0), line, font=font_blessing)
                tw = bbox[2] - bbox[0]
                draw.text(((poster_w - tw) // 2, quote_y + i * blessing_lh),
                          line, fill=(255, 255, 255, 200), font=font_blessing)

            # 署名行
            from_y = quote_y + total_msg_h + 14
            from_text = f"—— from {sender}"
            bbox = draw.textbbox((0, 0), from_text, font=font_small)
            tw = bbox[2] - bbox[0]
            draw.text(((poster_w - tw) // 2, from_y), from_text,
                      fill=(180, 180, 190, 120), font=font_small)

            # ==== 分隔线 + 小点装饰 ====
            sep_y = from_y + 48
            sep_text = "─────── · ───────"
            bbox = draw.textbbox((0, 0), sep_text, font=font_small)
            tw = bbox[2] - bbox[0]
            draw.text(((poster_w - tw) // 2, sep_y), sep_text,
                      fill=(74, 158, 255, 90), font=font_small)

            # ==== 底部信息：卡种名标签 + 有效期 ====
            tag_y = sep_y + 52
            # 卡种名小标签（带圆角背景）
            # 用更小的字体避免长名字被截断
            tag_font = ImageFont.truetype(FONT_PATH, 16) if FONT_PATH else font_small
            bbox = draw.textbbox((0, 0), card_type_name, font=tag_font)
            tw = bbox[2] - bbox[0]
            tag_bg_w = tw + 24
            tag_bg_x = (poster_w - tag_bg_w) // 2
            draw.rounded_rectangle(
                [tag_bg_x, tag_y - 4, tag_bg_x + tag_bg_w, tag_y + 20],
                radius=14, fill=(74, 158, 255, 25), outline=(74, 158, 255, 50), width=1
            )
            draw.text(((poster_w - tw) // 2, tag_y), card_type_name,
                      fill=(74, 158, 255, 200), font=tag_font)

            # 价格（大字醒目）
            if ct and ct.price:
                price_y = tag_y + 42
                price_text = "¥" + str(ct.price)
                bbox = draw.textbbox((0, 0), price_text, font=font_brand)
                tw = bbox[2] - bbox[0]
                draw.text(((poster_w - tw) // 2, price_y), price_text,
                          fill=(255, 215, 0, 220), font=font_brand)
                # 价格下方空一行
                tag_y = price_y + 20  # 给价格下面留更多空隙
            
            # 有效期
            expire_y = tag_y + 48
            expire_text = f"有效期至: {(datetime.now(timezone.utc) + timedelta(days=30)).strftime('%Y-%m-%d')}"
            bbox = draw.textbbox((0, 0), expire_text, font=font_small)
            tw = bbox[2] - bbox[0]
            draw.text(((poster_w - tw) // 2, expire_y), expire_text,
                      fill=(180, 180, 190, 90), font=font_small)

            buf = BytesIO()
            poster.save(buf, format="PNG", optimize=True)
            buf.seek(0)

            return Response(
                content=buf.getvalue(),
                media_type="image/png",
                headers={
                    "X-Customer": customer.encode("utf-8").decode("latin-1", errors="replace"),
                    "X-Card-Type": card_type_name.encode("utf-8").decode("latin-1", errors="replace"),
                    "X-Gift-ID": str(gift_id),
                    "X-Lucky-Value": str(raw_val),
                    "X-Card-URL": card_url,
                    "X-Open-URL": f"{base_url.rstrip('/')}/api/bind/status?gift_id={gift_id}",
                }
            )
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/status")
async def bind_status(
    gift_id: str = Query(..., description="送礼记录ID"),
):
    """查询绑卡状态 — 返回谁绑定了、是否已开卡。"""
    try:
        # Validate UUID format
        import uuid as uuid_check
        uuid_check.UUID(gift_id)
        
        async with async_session_factory() as session:
            # 查询 gift transaction
            result = await session.execute(
                select(GiftTransaction).where(GiftTransaction.id == gift_id)
            )
            gift = result.scalar_one_or_none()
            if not gift:
                raise HTTPException(status_code=404, detail="记录不存在")

            # 查询关联的 lucky card
            card = None
            if gift.card_id:
                result = await session.execute(
                    select(LuckyCard).where(LuckyCard.id == gift.card_id)
                )
                card = result.scalar_one_or_none()

            # 查询卡种
            from app.models.card import CardType
            result = await session.execute(
                select(CardType).where(CardType.id == gift.card_type_id)
            )
            ct = result.scalar_one_or_none()

            # Fallback: parse card_type_name from message field if card_types join fails
            card_type_name = "未知"
            if ct and ct.name:
                card_type_name = ct.name
            elif gift.message and '|' in gift.message:
                parts = gift.message.split('|')
                if len(parts) >= 5:
                    card_type_name = parts[4]

            return {
                "gift_id": str(gift.id),
                "status": gift.status,
                "card_type": card_type_name,
                "lucky_value": card.lucky_value if card else None,
                "opened_at": card.opened_at.isoformat() if card and card.opened_at else None,
                "created_at": gift.created_at.isoformat(),
                "gift_message": gift.message,
                "card_id": str(gift.card_id) if gift.card_id else None,
            }
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/list")
async def bind_list():
    """商家查看所有绑卡记录。"""
    try:
        async with async_session_factory() as session:
            from app.models.gift import GiftTransaction
            result = await session.execute(
                select(GiftTransaction).order_by(GiftTransaction.created_at.desc()).limit(50)
            )
            gifts = result.scalars().all()
            def parse_customer(msg):
                result = {"name": msg or "未知", "phone": "", "card_type_name": None}
                if msg and '|' in msg:
                    parts = msg.split('|')
                    result["name"] = parts[0]
                    if len(parts) > 1:
                        result["phone"] = parts[1]
                    # card_type_name 在第5段 (customer|phone|sender|message|card_type_name)
                    if len(parts) >= 5:
                        result["card_type_name"] = parts[4]
                    elif len(parts) >= 4:
                        result["card_type_name"] = None  # old format, no card_type_name
                return result
            
            return {
                "total": len(gifts),
                "gifts": [
                    {
                        "gift_id": str(g.id),
                        "status": g.status,
                        "customer": parse_customer(g.message),
                        "card_type": g.card_type.name if g.card_type and g.card_type.name else (parse_customer(g.message).get("card_type_name") or "(查卡种)"),
                        "created_at": g.created_at.isoformat(),
                        "opened_at": g.opened_at.isoformat() if g.opened_at else None,
                    }
                    for g in gifts
                ]
            }
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/open")
async def bind_open_card(
    gift_id: str = Query(..., description="送礼记录ID"),
    device_uuid: str = Query("", max_length=64, description="设备标识"),
):
    """扫码开卡 — 客户扫描二维码后，点击拆卡时调用。
    同时记录设备标识，用于用户卡包查询。"""
    try:
        import uuid as uuid_check
        uuid_check.UUID(gift_id)
        async with async_session_factory() as session:
            result = await session.execute(
                select(GiftTransaction).where(GiftTransaction.id == gift_id)
            )
            gift = result.scalar_one_or_none()
            if not gift:
                raise HTTPException(status_code=404, detail="记录不存在")

            if gift.status == "pending":
                gift.status = "opened"
                gift.opened_at = datetime.now(timezone.utc)
                if device_uuid:
                    gift.device_uuid = device_uuid

                if gift.card_id:
                    card_result = await session.execute(
                        select(LuckyCard).where(LuckyCard.id == gift.card_id)
                    )
                    card = card_result.scalar_one_or_none()
                    if card and card.status == "pending":
                        card.status = "opened"
                        card.opened_at = datetime.now(timezone.utc)

                await session.commit()
                return {"status": "ok", "action": "opened", "gift_id": gift_id}
            else:
                if device_uuid and not gift.device_uuid:
                    gift.device_uuid = device_uuid
                    await session.commit()
                return {"status": "ok", "action": "already_opened", "gift_id": gift_id}
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/merchant-page")
async def merchant_bind_page():
    """商家绑卡页面 v3 — 输入客户名 → 生成唯一绑卡二维码。"""
    html = r'''<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0, maximum-scale=1.0, user-scalable=no">
<title>🤖 绑卡管理 · AI智享家</title>
<style>
*{margin:0;padding:0;box-sizing:border-box;-webkit-tap-highlight-color:transparent}
body{
  font-family:-apple-system,BlinkMacSystemFont,'PingFang SC',sans-serif;
  background:linear-gradient(135deg,#0f0c29,#302b63,#24243e);
  min-height:100vh;color:#fff;padding:16px;
  display:flex;flex-direction:column;align-items:center
}
h1{font-size:20px;margin:14px 0 4px}
.sub{color:rgba(255,255,255,0.5);font-size:13px;margin-bottom:16px}
.box{background:rgba(255,255,255,0.08);border-radius:16px;padding:20px;width:100%;max-width:380px}
.box label{display:block;font-size:13px;color:rgba(255,255,255,0.6);margin-bottom:5px}
.box select,.box input{
  width:100%;padding:12px;border-radius:10px;border:1px solid rgba(255,255,255,0.15);
  background:rgba(255,255,255,0.06);color:#fff;font-size:15px;margin-bottom:12px;outline:none
}
.box select option{background:#1a1a4e;color:#fff}
.btn{
  width:100%;padding:14px;border:none;border-radius:12px;font-size:16px;font-weight:600;
  cursor:pointer;background:linear-gradient(135deg,#ffd700,#ff6b35);color:#1a1a4e;transition:0.3s
}
.btn:active{opacity:0.8;transform:scale(0.98)}
.btn:disabled{opacity:0.4}
.qr-area{display:flex;flex-direction:column;align-items:center;margin-top:16px;min-height:240px;justify-content:center}
.qr-area img{width:200px;height:200px;border-radius:12px;background:#fff;padding:10px;box-shadow:0 8px 32px rgba(0,0,0,0.4)}
.qr-area .cinfo{text-align:center;margin-top:8px}
.qr-area .cinfo .cn{font-size:15px;color:#ffd700}
.qr-area .cinfo .cs{font-size:11px;color:rgba(255,255,255,0.4);margin-top:4px}
.hide{display:none!important}
.record{width:100%;max-width:380px;margin-top:20px}
.record h3{font-size:15px;margin-bottom:10px;color:rgba(255,255,255,0.6)}
.record .item{
  background:rgba(255,255,255,0.05);
  border-radius:10px;padding:12px;margin-bottom:8px;
  display:flex;justify-content:space-between;align-items:center
}
.record .item .left{flex:1}
.record .item .name{font-size:14px}
.record .item .time{font-size:11px;color:rgba(255,255,255,0.3);margin-top:2px}
.record .item .badge{font-size:11px;padding:3px 8px;border-radius:6px}
.record .item .badge.ok{background:rgba(46,213,115,0.2);color:#2ed573}
.record .item .badge.pending{background:rgba(255,215,0,0.2);color:#ffd700}
.footer{margin-top:20px;font-size:11px;color:rgba(255,255,255,0.15)}
</style>
</head>
<body>

<h1>🤖 AI智享家 · 绑卡管理</h1>
<p class="sub">输入好友信息 → 生成 AI 体验卡</p>

<div class="box">
  <label>选择卡种</label>
  <select id="cardType">
    <option value="OpenClaw 3天尝鲜卡" selected>🤖 3天尝鲜卡 (¥0.01 · 3天AI体验)</option>
    <option value="OpenClaw 15天标准卡">🤖 15天标准卡 (¥9.9 · 15天完整体验)</option>
  </select>
  <label>好友名称</label>
  <input type="text" id="customerName" placeholder="必填 · 例：张先生" maxlength="20">
  <label>手机号（选填）</label>
  <input type="tel" id="customerPhone" placeholder="方便后续联系" maxlength="11">
  <button class="btn" id="bindBtn" onclick="bindCard()">🤖 生成 AI 体验卡</button>
</div>

<div id="qrArea" class="qr-area hide">
  <img id="qrImg" src="" alt="二维码">
  <div class="cinfo">
    <div class="cn" id="customerInfo"></div>
    <div class="cs">📱 客户微信扫码即可开卡</div>
    <div class="cs" id="bindTime" style="margin-top:3px"></div>
  </div>
</div>

<div class="record" id="recordArea">
  <h3>📋 最近绑卡记录</h3>
  <div id="recordList"><div style="font-size:12px;color:rgba(255,255,255,0.2);text-align:center;padding:12px">暂无记录</div></div>
</div>

<div class="footer">AI智享家 · AI体验卡绑卡系统</div>

<script>
var BASE = window.location.origin;

function bindCard(){
  var btn = document.getElementById('bindBtn');
  btn.disabled = true;
  btn.textContent = '⏳ 生成中...';

  var ct = encodeURIComponent(document.getElementById('cardType').value);
  var cn = encodeURIComponent(document.getElementById('customerName').value.trim());
  if(!cn){
    alert('请填写好友名称');
    btn.disabled = false;
    btn.textContent = '🤖 生成 AI 体验卡';
    return;
  }

  var img = document.getElementById('qrImg');
  var url = BASE + '/api/bind/new?card_type_name=' + ct +
    '&customer=' + cn +
    '&phone=' + encodeURIComponent(document.getElementById('customerPhone').value.trim()) +
    '&base_url=' + encodeURIComponent(BASE) +
    '&t=' + Date.now();

  img.onload = function(){
    btn.disabled = false;
    btn.textContent = '🤖 生成 AI 体验卡';
    document.getElementById('qrArea').classList.remove('hide');
    document.getElementById('customerInfo').textContent = '👤 ' + decodeURIComponent(cn) + ' · ' + document.getElementById('cardType').value;
    document.getElementById('bindTime').textContent = new Date().toLocaleString();
    loadRecords();
  };
  img.onerror = function(){
    alert('生成失败，请重试');
    btn.disabled = false;
    btn.textContent = '🤖 生成 AI 体验卡';
  };
  img.src = url;
}

function loadRecords(){
  fetch(BASE + '/api/bind/list?t=' + Date.now())
    .then(function(r){return r.json()})
    .then(function(d){
      var html = '';
      if(d.gifts && d.gifts.length > 0){
        d.gifts.forEach(function(g){
          var status = g.status === 'opened' ? '<span class="badge ok">✅ 已开卡</span>' : '<span class="badge pending">⏳ 未开</span>';
          var time = g.created_at ? new Date(g.created_at).toLocaleString() : '';
          html += '<div class="item"><div class="left"><div class="name">🎫 ' + (g.message || '') + '</div><div class="time">' + time + '</div></div>' + status + '</div>';
        });
      } else {
        html = '<div style="font-size:12px;color:rgba(255,255,255,0.2);text-align:center;padding:12px">暂无记录</div>';
      }
      document.getElementById('recordList').innerHTML = html;
    })
    .catch(function(){});
}

window.addEventListener('DOMContentLoaded', loadRecords);
</script>
</body>
</html>'''
    return HTMLResponse(content=html)
