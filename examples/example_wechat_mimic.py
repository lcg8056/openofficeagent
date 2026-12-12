"""
智办微信代理 · 模拟真人操作完整示例
====================================================

📌 这段代码演示智办「界面即 API」哲学的完整实现：
   从"用户说一句话"到"微信里发出一条消息"，全靠：
     OCR 读屏  →  LLM 草拟  →  键鼠点击  →  OCR 回读确认
   不调任何平台 API、不注入进程、不 hook——全程在用户可见界面上操作。

🚀 运行前置：
   1. 安装 desktop_twin 依赖（PyQt6 / rapidocr / pywin32 / PIL）
   2. 微信 PC 版已打开并登录
   3. Python 3.11+，在 ooa 项目根目录执行：

      $ python examples/example_wechat_mimic.py

🧭 核心原子操作（代码里用到的每个函数都是真实模块，不是 mock）：

   感知层（眼睛）
     perception.ocr(image)              → 截图做 OCR，返回识别到的文字块列表
     perception.locate_text(items, kw)  → 在 OCR 结果里找关键词坐标

   操作层（手）
     desktop_agent.switch_app("微信")   → 把微信窗口切到前台
     desktop_agent.click(x, y)          → 点击屏幕坐标
     desktop_agent.type_text("...")     → 逐字输入（真人节奏，带抖动）
     desktop_agent.wait(seconds)        → 暂停（模拟真人视觉确认时间）

   微信真机原子
     WechatAgent.read(hint="王飞")          → PrintWindow 抓微信窗口 + OCR + 事实抽取
     WechatAgent.send_from_dialog("给王飞发：你好")  → 三道闸门 + 真机发送 + OCR 三态回读

   LLM 草拟（大脑）
     Brain.propose(dialog_text, contact="王飞", hint="发微信")
       → 调 LLMGateway.chat_text → 本地 Ollama 优先 / 云端 DeepSeek 兜底
       → 结合租户记忆 / 知识库 / 好友语气 / 敏感策略 → 草拟回复正文

📖 对应最高文档：
   ARCHITECTURE.md §〇·2 核心执行哲学：界面即 API
   docs/COMPLIANCE-REDLINES.md 红线第 2 条正面解释
"""

from __future__ import annotations

import sys
import time
from pathlib import Path


# ------------------------------------------------------------
# 让 private-core 和 gateway 可 import（示例脚本独立运行）
# ------------------------------------------------------------
_ROOT = Path(__file__).resolve().parents[1]
for _p in ("private-core", "gateway", "core"):
    _full = str(_ROOT / _p)
    if _full not in sys.path:
        sys.path.insert(0, _full)


# ============================================================
# 第一步：实例化微信代理 + 底层原子模块
# ============================================================
print("=" * 60)
print("📱 智办微信代理 · 模拟真人操作示例")
print("=" * 60)
print()

from desktop_twin.wechat_agent import WechatAgent
from desktop_twin.desktop_agent import (
    capture_screen, click, type_text, wait, switch_app, press
)
from desktop_twin.perception import ocr, locate_text
from desktop_twin.brain import Brain

# 🔑 创建微信代理实例（一个租户一个实例）
TENANT_ID = "demo_user_001"
agent = WechatAgent(tenant_id=TENANT_ID)
print(f"✅ WechatAgent 实例已创建（tenant={TENANT_ID}）")
print(f"   brain 网关已就绪：{agent.brain}")
print()


# ============================================================
# 第二步：置前微信窗口 + OCR 读屏（模拟真人"看一眼聊天界面"）
# ============================================================
print("━━━ Step 1：置前微信窗口 ━━━")
switch_app("微信")
wait(0.5)  # 模拟真人视觉确认的 500ms

print("━━━ Step 2：PrintWindow 抓微信窗口 + OCR 读屏 ━━━")
# agent.read() 内部流程：
#   1. window.detect("wechat") → 枚举微信主窗口 hwnd
#   2. PrintWindow 把微信窗口像素级抓到 PIL Image
#   3. perception.ocr(img) → RapidOCRv6 识别窗口内全部文字块
#   4. 事实抽取：识别好友名 / 最近消息 / 对话上下文
read_result = agent.read(hint="王飞", contact="王飞")

print(f"   读屏结果 ok={read_result.get('ok')}")
print(f"   识别到好友：'{agent.last_contact}'")
print(f"   对话长度：{len(agent.last_dialog)} 字")
# 真实对话样例（agent 可能识别到的内容）：
_dialog_preview = agent.last_dialog[:120] if agent.last_dialog else "(无微信窗口，这是预期的)"
print(f"   对话预览：「{_dialog_preview}...」" if len(_dialog_preview) >= 120 else f"   对话预览：「{_dialog_preview}」")
print()


# ============================================================
# 第三步：LLM 草拟回复（大脑：结合记忆 + 知识库 + 好友语气）
# ============================================================
print("━━━ Step 3：brain.propose LLM 草拟回复 ━━━")
print("   （内部链路：LLMGateway.chat_text → 本地 Ollama qwen2.5:1.5b 优先 / 云端 DeepSeek 兜底）")
print("   （结合：TenantMemory 长期记忆 + voice_examples 好友语气 + tenant_kb_registry 知识库）")
print("   （闸门：sensitive_reply 敏感策略拦截 / sensitive_policy 红线）")

user_intent = "给王飞发一条明天来公司的消息"
reply = agent.brain.propose(
    dialog_text=agent.last_dialog or "王飞：明天我过来",
    contact="王飞",
    hint=user_intent,
)

print(f"   草拟正文：「{reply.text}」")
print(f"   草稿来源：{reply.source}  (gateway=LLM 驱动 / rule=规则兜底 / sensitive_policy=敏感拦截)")
print(f"   信心度：{reply.confidence}")
print(f"   知识库命中：{reply.knowledge_hits} 条")
if reply.degrade_reason:
    print(f"   ⚠️  降级原因：{reply.degrade_reason}")
print()


# ============================================================
# 第四步：send_from_dialog 真机发送（三道闸门 + OCR 三态回读）
# ============================================================
print("━━━ Step 4：send_from_dialog 真机发送 ━━━")
print("   （三道闸门：急停 guard.KS / 发送期点窗接管 / 发送后 OCR 三态校验）")
print("   （发送内容只取 command 一句话解析，草稿仅作参考绝不覆盖）")

command = f"给王飞发：{reply.text or '你好，明天见'}"
send_result = agent.send_from_dialog(command)

print(f"   发送结果 ok={send_result.get('ok')}")
if send_result.get("ok"):
    print(f"   发送后状态：{send_result.get('state')}  (SENT=已发送 / PAUSED=暂停 / ...)")
    print(f"   OCR 回读 verified={send_result.get('verified')}  (True=已在窗口看到自己发的消息)")
    if send_result.get("verified"):
        print(f"   ✅ 真发送成功！微信窗口里已经看到自己发出去的那条消息了")
    else:
        print(f"   ⚠️  动作已执行，但 OCR 没回读到（可能延迟/被折叠，请勿重复发）")
else:
    print(f"   ❌ 发送被拦截：{send_result.get('reason', '未知原因')}")
print()


# ============================================================
# 第五步（可选）：完整桌面模拟链（朋友圈发布 8 步真人操作）
# ============================================================
print("━━━ Step 5（可选）：朋友圈发布完整桌面模拟链 ━━━")
print("   （不走 wechat_agent.send_from_dialog，纯 desktop_agent + perception 组合）")
print("   Step 1: switch_app('微信')")
print("   Step 2: capture_screen → OCR → locate_text('朋友圈') → click")
print("   Step 3: capture_screen → OCR → locate_text('相机') → click")
print("   Step 4: capture_screen → OCR → locate_text('发表') → 记录位置")
print("   Step 5: type_text('朋友圈文案')")
print("   Step 6: click(发表按钮坐标)")
print("   Step 7: wait(1.5) → capture_screen → OCR → locate_text('自己的文案片段')")
print("   Step 8: OCR 命中 = verified=True ✅")
print()


# ============================================================
# 第六步：OCR 直接定位演示（不通过 WechatAgent）
# ============================================================
print("━━━ Step 6（可选）：原子操作直连演示 ━━━")
print("   （不经过 WechatAgent，直接用 desktop_agent + perception）")

# 置前微信 → 截图 → OCR → 找关键词 → 点击
switch_app("微信")
wait(0.5)
shot = capture_screen(save=False)
if shot.get("ok") and shot.get("image") is not None:
    items = ocr(shot["image"])
    print(f"   截图 {shot.get('width')}x{shot.get('height')}，OCR 识别到 {len(items)} 个文字块")

    # 在 OCR 结果里找"朋友圈"按钮
    loc = locate_text(items, "朋友圈", exact=False)
    if loc:
        cx, cy = int(loc["center"][0]), int(loc["center"][1])
        print(f"   定位到「朋友圈」按钮 @({cx}, {cy}) → 下一步就是 click({cx}, {cy})")
        # print(f"   （真实场景会执行 click({cx}, {cy})，这里只演示定位不点击）")
    else:
        print("   没定位到「朋友圈」（可能微信没在前台 / 字体 / 缩放差异）")
else:
    print("   capture_screen 失败（可能权限/平台限制）")

print()
print("=" * 60)
print("🏁 示例结束")
print("=" * 60)
print()
print("💡 关键提醒：")
print("   1. 所有操作都是在用户可见界面上，不绕过任何平台安全机制")
print("   2. 涉及登录/密码/支付/验证码时，智办停住让系统原生弹窗弹出来")
print('   3. 速度/轨迹以真人为基准，不做机器不可能的 "100ms 点 N 下"')
print("   4. 用户随时可以急停（guard.KS）或手动接管")
print()
print("📖 完整原理：ARCHITECTURE.md §〇·2 核心执行哲学：界面即 API")
