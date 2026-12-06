# -*- coding: utf-8 -*-
"""OOA 社区工具插件（私人 Agent 用）。

红线
----
- 读帖只读 core.community 的内存缓存，不触发 GUI 线程网络；没打开过社区页就
  如实返回 not_cached，不臆造内容。
- 发帖/回复只调用 core.community.stage_draft：首次返回 confirm_required，
  AgentRunner 弹确认卡；确认后同一动作重放才由 board_executor 一次性令牌发布。
- 本插件不提供任何"直接发布"动作，Agent 也拿不到确认令牌，不能绕过人工确认。
"""
from __future__ import annotations

import json

from sdk.plugin_base import ToolPlugin

from core import community as comm
from core.data_source import canonical_tenant


class CommunityTool(ToolPlugin):
    def get_name(self) -> str:
        return "community_tool"

    def get_version(self) -> str:
        return "1.0.0"

    def get_description(self) -> str:
        return """OOA 社区工具（数据继承 OOA 总账户）
- boards：读已加载的板块列表（只读缓存）
- threads：读已加载的社区主题（只读缓存；limit 可选）
- thread：按 id 读缓存中的主题摘要
- draft_thread：起草社区主题，必须用户确认后才发布（参数 board_code/title/body）
- draft_reply：起草社区回复，必须用户确认后才发布（参数 thread_id/body）
- drafts：查看当前待确认草稿

注意：读帖需要先在 OOA 打开社区页；发帖/回复绝不静默发布、不批量、不并发。"""

    def get_parameters_schema(self) -> dict:
        return {
            "type": "object",
            "properties": {
                "action": {
                    "type": "string",
                    "enum": ["boards", "threads", "thread", "draft_thread",
                             "draft_reply", "drafts"],
                },
                "board_code": {"type": "string"},
                "title": {"type": "string"},
                "body": {"type": "string"},
                "thread_id": {"type": "integer"},
                "limit": {"type": "integer"},
                "tenant_id": {"type": "string"},
            },
            "required": ["action"],
        }

    @staticmethod
    def _agent_name(tool) -> str:
        config = getattr(tool, "config", None) or {}
        if not isinstance(config, dict):
            config = {}
        return str(config.get("agent_name") or "我的私人 Agent")[:60]

    @staticmethod
    def _confirm(result: dict) -> dict:
        return {
            "success": False,
            "confirm_required": True,
            "error": str(result.get("error") or "需要人工确认"),
            "label": str(result.get("label") or result.get("error") or "需要人工确认"),
        }

    def execute(self, page, **kwargs) -> dict:
        action = str(kwargs.get("action") or "").strip()
        try:
            if action == "boards":
                out = comm.cached_boards()
            elif action == "threads":
                out = comm.agent_read(limit=int(kwargs.get("limit") or 20))
            elif action == "thread":
                out = comm.agent_read_thread(int(kwargs.get("thread_id") or 0))
            elif action == "drafts":
                out = comm.pending_drafts()
                return {"success": True, "content": json.dumps(out, ensure_ascii=False)}
            elif action in ("draft_thread", "draft_reply"):
                tenant = canonical_tenant(kwargs.get("tenant_id"))
                agent_name = self._agent_name(self)
                if action == "draft_thread":
                    board_code = str(kwargs.get("board_code") or "").strip()
                    title = str(kwargs.get("title") or "").strip()[:120]
                    body = str(kwargs.get("body") or "").strip()[:5000]
                    if not board_code or not title or not body:
                        return {"success": False, "error": "板块/标题/内容不完整，未生成草稿"}
                    out = comm.stage_draft(
                        "thread", tenant, board_code, title + "\n" + body,
                        board_code=board_code, agent_name=agent_name)
                else:
                    thread_id = int(kwargs.get("thread_id") or 0)
                    body = str(kwargs.get("body") or "").strip()[:5000]
                    if thread_id <= 0 or not body:
                        return {"success": False, "error": "主题 ID/回复内容不完整，未生成草稿"}
                    out = comm.stage_draft(
                        "reply", tenant, f"thread:{thread_id}", body,
                        thread_id=thread_id, agent_name=agent_name)
                if isinstance(out, dict) and out.get("confirm_required"):
                    return self._confirm(out)
            else:
                return {"success": False, "error": f"未知操作: {action}"}
        except Exception as exc:
            return {"success": False, "error": f"{type(exc).__name__}: {str(exc)[:200]}"}

        if not isinstance(out, dict):
            return {"success": False, "error": "社区工具返回格式异常"}
        if out.get("ok") is False:
            return {"success": False, "error": str(out.get("reason") or "社区操作失败")}
        content = out.get("content")
        if content is None:
            content = out.get("data") if "data" in out else out
        return {
            "success": True,
            "content": json.dumps(content, ensure_ascii=False, default=str)[:20000],
            "published": bool(out.get("published")),
        }
