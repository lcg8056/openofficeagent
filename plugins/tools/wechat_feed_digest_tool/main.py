# -*- coding: utf-8 -*-
"""微信动态整理汇总 Agent 工具插件（WECHAT-FEED-DIGEST-TOOL-1211 / 2026-12-11）。

把 `core.wechat_feed_digest` 只读内核暴露成 Agent 可通过 dispatch_qt 调用的
`wechat_feed_digest` action：

- `get_description()` 进 system prompt（Agent 知道"能整理朋友圈/公众号消息"以及如何调）；
- `execute()` 走 dispatch_qt 的 `tools[action].execute()` 分支（Agent 能真正执行）。

这补齐用户最初的核心诉求——"提高智办 Agent 微信代理帮用户整理朋友圈和公众号
消息汇总汇报的能力"的**接线环节**：内核此前已完成（66/0），但没有 Agent 调用入口，
属于"懂但用不上"。本插件是零侵入接线，不碰被并线锁占用的能力表/prompt/agent_runtime。

🔴 红线（不可放宽）
------------------
- **只读**：只整理宿主注入的当前可见条目；不读微信数据库、不联网、不落盘、不调 LLM。
- **条目宿主注入**： Agent/LLM 不得自行编造"看到的朋友圈/公众号内容"；无条目 fail-closed。
- **租户 fail-closed**：tenant 走 account_tenant_or_empty，未登录拒绝；跨账号条目内核自过滤。
- **候选汇报**：产出恒标注"候选/未核实/禁当事实发布转发"，需关注项只提示、不触发任何动作。
- **不改闸门**：本插件只读，无 confirm/资金/发布动作，不触碰写类确认链。

状态：插件接线半通——插件本身可被插件管理器自动发现、description 进 prompt、
execute 可被 dispatch 调用；但"微信当前可见条目"的真实注入（宿主读屏/可见窗口适配）
与能力表登记仍待 owner 合并与真机目视，不宣称 Done。
"""
from __future__ import annotations

from sdk.plugin_base import ToolPlugin

VERSION = "1.1.0"
ACTION = "wechat_feed_digest"

# execute 支持的 op
OP_DIGEST = "digest"
OP_DESCRIBE = "describe"
OP_COLLECT = "collect"  # 从宿主注入的只读快照采集当前可见动态（接 core.wechat_feed_collector）


class WechatFeedDigestTool(ToolPlugin):
    """Agent 可调的微信朋友圈/公众号动态整理汇总工具（只读候选汇报）。"""

    def __init__(self):
        self.config: dict = {}

    def get_name(self) -> str:
        return ACTION

    def get_version(self) -> str:
        return VERSION

    def configure(self, config: dict):
        super().configure(config)
        self.config = dict(config or {})

    def get_description(self) -> str:
        return """微信动态整理汇总工具（把当前可见的朋友圈/公众号消息整理成汇报，只读、不发布）
- {"action":"wechat_feed_digest","params":{"op":"digest","items":[{"source":"朋友圈","author":"某人","text":"内容"}]}}
  items 由宿主从微信当前可见窗口注入；你不自行编造看到的动态。无条目会拒绝并说明。
- {"action":"wechat_feed_digest","params":{"op":"digest"}} 整理宿主已注入的可见条目
- {"action":"wechat_feed_digest","params":{"op":"collect","snapshot":{只读快照},"surface_map":{"moments":["朋友圈"],"official_account":["公众号"]}}}
  从宿主注入的桌面只读快照采集当前可见动态并汇总；snapshot 必须由宿主提供（你自己不截图、不 OCR）。
- {"action":"wechat_feed_digest","params":{"op":"describe"}} 查看能力边界
- 输出是候选摘要，未核实，禁止当成事实发布或转发；"需你关注"仅作提示，不执行任何动作。
- 只读：不读微信数据库、不联网、不发消息、不发朋友圈、不点赞、不群控。
"""

    def get_parameters_schema(self) -> dict:
        return {
            "type": "object",
            "properties": {
                "op": {"type": "string", "enum": [OP_DIGEST, OP_DESCRIBE, OP_COLLECT],
                       "description": "digest=整理汇总；collect=从宿主只读快照采集可见动态；describe=查看边界"},
                "items": {"type": "array",
                          "description": "digest 用：宿主注入的当前可见动态条目（source/author/text/at/tenant_id）"},
                "snapshot": {"type": "object",
                             "description": "collect 用：宿主注入的桌面只读快照（build_snapshot 产出），你不自行截图"},
                "surface_map": {"type": "object",
                                "description": "collect 用：宿主标注哪个窗口是朋友圈/公众号，如 {moments:[朋友圈],official_account:[公众号]}"},
                "tenant": {"type": "string", "description": "租户（通常宿主自动补，勿手填）"},
            },
            "required": [],
        }

    def _tenant(self, params: dict) -> str:
        explicit = str(params.get("tenant") or params.get("tenant_id") or "")
        try:
            from core.data_source import account_tenant_or_empty
            return str(account_tenant_or_empty(explicit) or "")
        except Exception:
            return ""

    def execute(self, page, **kwargs) -> dict:
        params = kwargs if isinstance(kwargs, dict) else {}
        op = str(params.get("op") or OP_DIGEST).strip()
        try:
            from core import wechat_feed_digest as wfd
        except Exception as exc:
            return {"success": False, "error": f"微信汇总内核不可用：{exc}"}

        if op == OP_DESCRIBE:
            desc = wfd.describe()
            desc["plugin"] = {"name": self.get_name(), "version": self.get_version(),
                              "ops": [OP_DIGEST, OP_DESCRIBE, OP_COLLECT]}
            try:
                from core import wechat_feed_collector as wfc
                desc["collector"] = wfc.describe()
            except Exception:
                desc["collector"] = {"available": False}
            return {"success": True, "content": desc}
        if op not in (OP_DIGEST, OP_COLLECT):
            return {"success": False, "error": f"未知 op：{op}"}

        # 租户 fail-closed（未登录拒绝，不臆造租户）
        tenant = self._tenant(params)
        if not tenant:
            return {"success": False, "error": "未登录：微信动态整理拒绝（fail-closed）"}

        # collect：从宿主注入的只读快照采集当前可见动态。
        # 🔴 插件自己绝不截图/OCR——快照必须由宿主注入（对象或宿主显式提供的 provider 回调）。
        if op == OP_COLLECT:
            try:
                from core import wechat_feed_collector as wfc
            except Exception as exc:
                return {"success": False, "error": f"采集桥不可用：{exc}"}
            snapshot = params.get("snapshot")
            if snapshot is None:
                snapshot = self.config.get("snapshot")
            surface_map = params.get("surface_map")
            if surface_map is None:
                surface_map = self.config.get("surface_map")
            # 宿主显式注入的只读快照读取回调（如 desktop_tool_runtime.build_snapshot 包装）；
            # 未注入则绝不自行调用抓屏真源。
            provider = params.get("snapshot_provider") or self.config.get("snapshot_provider")
            if snapshot is None and callable(provider):
                try:
                    snapshot = provider()
                except Exception as exc:
                    return {"success": False,
                            "error": f"宿主快照读取失败：{type(exc).__name__}: {str(exc)[:120]}"}
            if snapshot is None:
                return {"success": False,
                        "error": "缺宿主注入的只读快照：collect 不自行截图/OCR，"
                                 "请宿主提供 snapshot 或显式注入 snapshot_provider"}
            out = wfc.collect(snapshot, tenant_id=tenant, surface_map=surface_map)
            if not out.get("ok"):
                return {"success": False, "error": str(out.get("reason") or "采集失败"),
                        "needs_human": bool(out.get("needs_human"))}
            return {
                "success": True, "content": out.get("report", ""),
                "report": out.get("report", ""), "digest": out.get("digest", {}),
                "source": out.get("source", ""), "window": out.get("window", ""),
                "lines_collected": int(out.get("lines_collected") or 0),
                "candidate_only": True, "needs_human": bool(out.get("needs_human")),
                "message": "从只读快照采集的候选摘要，未核实，禁当事实发布/转发",
            }

        # digest：条目只从宿主注入的参数/配置取；Agent 不得自行编造可见动态。
        items = params.get("items")
        if items is None:
            items = self.config.get("items")
        if not isinstance(items, list) or not items:
            return {"success": False,
                    "error": "无可见动态条目：微信动态只整理宿主从当前可见窗口注入的内容，"
                             "未注入或为空时拒绝（不读数据库、不编造）"}

        digest = wfd.summarize_feed(items, tenant_id=tenant)
        if not digest.get("ok"):
            return {"success": False,
                    "error": str(digest.get("reason") or "汇总失败"),
                    "needs_human": bool(digest.get("needs_human"))}

        report = wfd.render_report(digest)
        return {
            "success": True,
            "content": report,
            "report": report,
            "digest": digest,
            "candidate_only": True,
            "needs_human": bool(digest.get("needs_human")),
            "message": "候选摘要，未核实，禁当事实发布/转发",
        }

    def on_load(self):
        pass

    def on_unload(self):
        pass
