# -*- coding: utf-8 -*-
"""成果交付工作区插件：Agent 调用入口（2026-12-08）。

真源是 `core/deliverable_workspace`；本文件只做参数整理与账号闸门，不复制任何
文件写入 / 核验逻辑，也不提供网络、发送、覆盖能力。
"""
from __future__ import annotations

import os
import sys
from typing import Any

BASE_DIR = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(
    os.path.abspath(__file__)))))
if BASE_DIR not in sys.path:
    sys.path.insert(0, BASE_DIR)

from sdk.plugin_base import ToolPlugin  # noqa: E402


class DeliverableTool(ToolPlugin):
    """把任务成果落成可核验文件；不联网、不发送、不覆盖。"""

    def get_name(self) -> str:
        return "deliverable_tool"

    def get_version(self) -> str:
        return "1.0.0"

    def get_description(self) -> str:
        return (
            "成果交付工作区：save 保存成果文件并生成清单；verify 回读核验；"
            "receipt 生成给用户看的脱敏回执；list 列出最近成果。"
            "按当前登录账号隔离，不联网、不发送消息、不覆盖已交付成果。"
        )

    def get_parameters_schema(self) -> dict:
        return {
            "type": "object",
            "properties": {
                "action": {"type": "string",
                           "enum": ["save", "verify", "receipt", "list"]},
                "task_id": {"type": "string", "description": "6-64 位任务号"},
                "items": {"type": "array", "description": "成果列表：[{name,kind,content}]"},
                "name": {"type": "string", "description": "单件成果文件名"},
                "kind": {"type": "string", "description": "txt/md/json/csv/html/docx/xlsx/pdf"},
                "content": {"type": "string", "description": "单件成果内容"},
                "goal": {"type": "string", "description": "任务目标摘要，写入清单"},
                "limit": {"type": "integer", "description": "list 返回条数"},
            },
            "required": ["action", "task_id"],
        }

    @staticmethod
    def _tenant(kwargs: dict) -> str:
        from core.data_source import require_user_tenant
        return require_user_tenant(kwargs.get("tenant_id"))

    def execute(self, page, **kwargs) -> dict[str, Any]:
        action = str(kwargs.get("action") or "").strip().lower()
        task_id = str(kwargs.get("task_id") or "").strip()
        try:
            from core import deliverable_workspace as ws
            tenant = self._tenant(kwargs)
        except Exception as exc:
            return {"success": False, "error": f"账号闸门未通过：{type(exc).__name__}"}

        if action == "save":
            items = kwargs.get("items")
            if items is None and kwargs.get("name"):
                items = [{"name": kwargs.get("name"), "kind": kwargs.get("kind"),
                          "content": kwargs.get("content")}]
            out = ws.save(tenant, task_id, items, goal=str(kwargs.get("goal") or ""))
            return {"success": bool(out.get("ok")), **out}

        if action == "verify":
            out = ws.verify(tenant, task_id)
            return {"success": bool(out.get("ok")), **out}

        if action == "receipt":
            text = ws.receipt(tenant, task_id)
            return {"success": not text.startswith("成果未验收"), "answer": text}

        if action == "list":
            out = ws.list_recent(tenant, limit=int(kwargs.get("limit") or 5))
            return {"success": bool(out.get("ok")), **out}

        return {"success": False, "error": f"未知操作：{action[:40]}"}
