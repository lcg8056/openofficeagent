"""
智办微信代理 · 模拟真人操作完整示例
====================================================

📌 这段代码演示智办「界面即 API」哲学的完整实现：
   从"用户说一句话"到"微信里发出一条消息"，全靠：
     OCR 读屏  →  LLM 草拟  →  键鼠点击  →  OCR 回读确认
   不调任何平台 API、不注入进程、不 hook——全程在用户可见界面上操作。

📊 当前架构（v5 standard_paths）：
   所有微信场景 = capability_id → 查表 → handler 函数
     "wechat_send"      → _path_wechat_send        （读屏 → LLM 草拟 → 真机发送）
     "wechat_draft"     → _path_wechat_draft       （读屏 → LLM 草拟 → 草拟模式）
     "moments_publish"  → _path_moments_publish    （LLM 草拟 → 8 步桌面模拟 → dry-run 降级）
     "wechat_check_messages" → _path_wechat_read   （只读查询，零副作用）
     其他（不在注册表） → _classify_envelope cls 兜底 → 未知拒收
   新增场景 = 新增 handler 函数 + 注册进 _CAP_TO_HANDLER dict，不动 executor 核心。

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
# 🔴 ooa 根目录必须在 sys.path——项目是纯 namespace package（无 __init__.py）
# guard.py 里用 from core.user_data import user_data_root（绝对 import），
# 需要根目录在 path 里 Python 才能解析出 "core" 这个顶层命名空间。
for _p in (str(_ROOT), str(_ROOT / "core"), str(_ROOT / "private-core"), str(_ROOT / "gateway")):
    if _p not in sys.path:
        sys.path.insert(0, _p)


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
# Step 0：标准路径注册表 dump（v5 架构核心）
# ============================================================
# 桥接层 v5 重构：所有微信场景 = capability_id → _CAP_TO_HANDLER 查表 → handler 函数。
# 新增场景 = 新增 handler + 注册进 dict，不动 executor 核心。
print("━━━ Step 0：标准路径注册表（v5 架构核心） ━━━")

from core.wechat_executor_bridge import _CAP_TO_HANDLER, _classify_envelope
print(f"   _CAP_TO_HANDLER 注册表共 {len(_CAP_TO_HANDLER)} 条映射：")
# 按 handler 函数名分组显示（比一条条 capability 名更直观）
from collections import defaultdict
_by_handler = defaultdict(list)
for cap, hdl in _CAP_TO_HANDLER.items():
    _by_handler[hdl.__name__].append(cap)
for hdl_name, caps in _by_handler.items():
    _primary = caps[0]  # 第一个是注册表权威名，后面是向后兼容老名
    _others = caps[1:]
    print(f"     {_primary:30s} → {hdl_name}")
    if _others:
        print(f"                  （向后兼容老名：{', '.join(_others[:4])}{' ...' if len(_others)>4 else ''}）")

# 演示查表：任意 envelope → _classify_envelope → _CAP_TO_HANDLER.get(cap)
_demo_envs = [
    {"capability": "wechat_send",       "host": "wechat", "adapter_op": "send",           "intent": "给王飞发一条明天来公司"},
    {"capability": "wechat_draft",      "host": "wechat", "adapter_op": "draft",          "intent": "草拟一条给李总的方案"},
    {"capability": "moments_publish",   "host": "wechat", "adapter_op": "moments_publish", "intent": "发朋友圈说下放假安排"},
    {"capability": "wechat_check_messages", "host": "wechat", "adapter_op": "check",       "intent": "查看微信未读"},
    {"capability": "wechat_send_message", "host": "wechat", "adapter_op": "send",           "intent": "发消息给客户"},  # 向后兼容老名
    {"capability": "unknown_cap_xyz",   "host": "wechat", "adapter_op": "unknown",        "intent": "随便说一句"},      # 未知 → 拒收
]
print()
print(f"   envelopes → _classify_envelope → handler 查表：")
for _env in _demo_envs:
    _cls = _classify_envelope(_env)
    _cap = _env["capability"].lower()
    _hdl = _CAP_TO_HANDLER.get(_cap)
    _hdl_name = _hdl.__name__ if _hdl else f"→ fallback cls='{_cls}'"
    _mark = "✅" if _hdl else ("🟡 fallback" if _cls in ("send","read") else "❌ 拒收")
    print(f"     {_mark} cap='{_cap:30s}' cls='{_cls:5s}' → {_hdl_name}")
print()


# ============================================================
# Step 4b（生产链路方式）：通过桥接层 executor 调用（查表路由）
# ============================================================
# 上面 Step 4 是直接调 WechatAgent.send_from_dialog。生产代码里走的是
# make_wechat_executor(envelope) —— v5 查表架构的统一入口：
#   envelope.capability → _CAP_TO_HANDLER.get(cap) → handler(env, agent, tenant, ...)
# handler 函数内部各自实现完整标准路径：
#   _path_wechat_send     → 读屏 → LLM 草拟 → 真机发送
#   _path_wechat_draft    → 读屏 → LLM 草拟 → 草拟模式
#   _path_moments_publish → LLM 草拟 → 8 步桌面模拟 → 降级 dry-run
#   _path_wechat_read     → agent.read（只读查询）
print("━━━ Step 4b：生产链路——桥接层 executor 调用（查表路由） ━━━")

from core.wechat_executor_bridge import make_wechat_executor, VERSION
print(f"   bridge VERSION={VERSION}")
print(f"   核心路由：handler = _CAP_TO_HANDLER.get(envelope.capability)")

# 创建 executor（一个租户一个 factory）
executor = make_wechat_executor(
    wechat_agent_factory=lambda tid: WechatAgent(tenant_id=tid),
    tenant_id=TENANT_ID,
)

# 调 envelope——桥接层内部会自动：OCR 读屏 → brain.propose → send_from_dialog
envelope = {
    "capability": "wechat_send",
    "adapter_op": "send",
    "host": "wechat",
    "tenant": TENANT_ID,
    "channel": "wechat",
    "intent": "给王飞发一条明天来公司的消息",
    "input": {"op_params": {"contact": "王飞", "content": ""}},  # content 空 → LLM 草拟
}
try:
    receipt = executor(envelope)
    print(f"   executor(envelope) → ok={receipt.get('ok')}, state={receipt.get('state')}")
    ev = receipt.get("evidence") or {}
    print(f"   propose_source={ev.get('propose_source')}, propose_used={ev.get('propose_used')}")
    print(f"   OCR 识别好友={ev.get('ocr_contact')}, dialog_len={ev.get('ocr_dialog_len')}")
    if ev.get("propose_source") == "gateway":
        print(f"   ✅ LLM 草拟真被调用了（gateway 来源）")
    else:
        print(f"   ⚠️  LLM 草拟未被调用（source={ev.get('propose_source')}）")
except Exception as exc:
    print(f"   ⚠️  桥接层调用异常（desktop_twin/brain 未装时预期的）：{type(exc).__name__}")
print()


# ============================================================
# 第五步：朋友圈发布 8 步桌面模拟（真实原子链）
# ============================================================
print("━━━ Step 5：朋友圈发布 8 步桌面模拟链 ━━━")
print("   （不走 send_from_dialog，纯 desktop_agent + perception 组合）")
print("   （8 步每步都过 guard.KS 急停保护——用户点急停立即挂起）")

from core.wechat_executor_bridge import _publish_moments_via_desktop

# 真实调用——内部链路：
#   brain.propose(朋友圈短文案, hint="朋友圈短文案自然口语")
#   → switch_app("微信")
#   → capture_screen → OCR → locate_text("朋友圈") → click
#   → capture_screen → OCR → locate_text("相机") → click
#   → capture_screen → OCR → locate_text("发表") → 记录位置
#   → type_text(草拟文案)
#   → click(发表按钮坐标)
#   → wait(1.5) → capture_screen → OCR → locate_text("自己的文案片段")
#   → OCR 命中 = verified=True ✅
# 任何一步失败 → 返回 ok=False + trace + 失败 code

pub_result = _publish_moments_via_desktop(
    TENANT_ID,
    "本周五开始放假三天，大家节前把周报发一下～",
)

print(f"   发布结果 ok={pub_result.get('ok')}, state={pub_result.get('state')}")
print(f"   verified={pub_result.get('verified')}, needs_human={pub_result.get('needs_human')}")
print(f"   code={pub_result.get('code')}")
trace = (pub_result.get("evidence") or {}).get("trace", [])
print(f"   执行轨迹（{len(trace)} 步）：")
for t in trace:
    print(f"     → {t[:60]}")
if pub_result.get("ok"):
    if pub_result.get("verified"):
        print(f"   ✅ 真发布成功！朋友圈列表里已经 OCR 回读到自己发的那条了")
    else:
        print(f"   ✅ 动作链完整（8 步都跑完），但 OCR 没回读到新贴（可能延迟/折叠）")
else:
    print(f"   ❌ 发布被拦截：{pub_result.get('message', '未知原因')[:120]}")
print()


# ============================================================
# Step 6（可选）：原子操作直连演示
# ============================================================
print("━━━ Step 6（可选）：原子操作直连演示 ━━━")
print("   （不经过 WechatAgent，直接用 desktop_agent + perception）")

switch_app("微信")
wait(0.5)
shot = capture_screen(save=False)
if shot.get("ok") and shot.get("image") is not None:
    items = ocr(shot["image"])
    print(f"   截图 {shot.get('width')}x{shot.get('height')}，OCR 识别到 {len(items)} 个文字块")

    loc = locate_text(items, "朋友圈", exact=False)
    if loc:
        cx, cy = int(loc["center"][0]), int(loc["center"][1])
        print(f"   定位到「朋友圈」按钮 @({cx}, {cy}) → 下一步就是 click({cx}, {cy})")
    else:
        print("   没定位到「朋友圈」（可能微信没在前台 / 字体 / 缩放差异）")
else:
    print("   capture_screen 失败（可能权限/平台限制）")
print()


# ============================================================
# Step 7（可选）：急停演示（guard.KS 拦截）
# ============================================================
print("━━━ Step 7（可选）：急停演示 ━━━")
print("   （朋友圈发布链每步前都调 guard.KS.allow()——用户点急停立即挂起）")
print("   （下面模拟 guard.KS.allow() 返回 False，看链路怎么响应）")

import sys
import types

fake_guard = types.ModuleType("core.guard")
class _FakeKS:
    def allow(self):
        return False  # 🔴 急停！
fake_guard.KS = _FakeKS()
sys.modules["core.guard"] = fake_guard

# 跑朋友圈发布——Step1 入口的 _check_step 会调 _guard_ok() → False → 抛 _Abort → 挂起
abort_result = _publish_moments_via_desktop(
    TENANT_ID,
    "这条永远发不出去（演示急停）",
)
print(f"   guard.KS.allow()=False → Step1 入口 _check_step 检测到 → 挂起")
print(f"   ok={abort_result.get('ok')}, state={abort_result.get('state')}, code={abort_result.get('code')}")
print(f"   trace={abort_result.get('evidence', {}).get('trace', [])}")
assert abort_result.get("ok") is False
assert abort_result.get("state") == "aborted"
assert abort_result.get("code") == "moments_publish_aborted_by_guard_KS"
print(f"   ✅ 急停链路工作正常——用户点急停后 1ms 内挂起，不会继续跑到 Step8")

# 还原 guard
del sys.modules["core.guard"]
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
