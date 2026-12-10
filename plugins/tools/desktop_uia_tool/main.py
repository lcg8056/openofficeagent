# -*- coding: utf-8 -*-
"""桌面 UIA 控件级薄插件。

只把 core.uia_runtime（经 core.desktop_tool_runtime.dispatch 统一闸门）包装成工具，
不自己开线程、不注册热键、不注册计划任务或服务、不碰微信代理车道。
"""
from __future__ import annotations

from core import desktop_tool_runtime as dtr
from sdk.plugin_base import ToolPlugin

_ACTION_MAP = {
    "inspect_controls": "uia_inspect_controls",
    "snapshot_refs": "uia_snapshot_refs",
    "click_control": "uia_click_control",
    "set_control_text": "uia_set_control_text",
}


class DesktopUiaTool(ToolPlugin):
    def __init__(self):
        self.config: dict = {}

    def get_name(self) -> str:
        return "desktop_uia_tool"

    def get_version(self) -> str:
        return "1.0.0"

    def get_description(self) -> str:
        return (
            "桌面控件级操作（pywinauto/uiautomation 双后端）："
            "inspect_controls 只读列举唯一前台窗口的可见控件；"
            "snapshot_refs 只读生成带 ref 的有界控件快照（标出同名候选，不提供按 ref 动作）；"
            "click_control 按唯一控件名点击；set_control_text 写普通文本。"
            "每次只做一个动作，目标窗口必须已是前台，多候选一律拒绝。"
            "与 desktop_tool 共用 schema 与五闸；微信窗口、密码/验证码/支付/实名文本拒绝。"
        )

    def get_parameters_schema(self) -> dict:
        schema = dtr.SCHEMA
        props = dict(schema.get("properties") or {})
        props["action"] = {
            "type": "string",
            "enum": list(_ACTION_MAP),
            "description": "UIA 子动作；每次只能填一个。",
        }
        return {
            "type": "object",
            "properties": props,
            "required": ["action", "window_title_contains"],
            "additionalProperties": False,
        }

    def execute(self, page, **kwargs) -> dict:
        raw = str(kwargs.get("action") or "")
        action = _ACTION_MAP.get(raw)
        if not action:
            return {"success": False, "error": f"未知 UIA 子动作：{raw or '空'}",
                    "blocked_by": "unknown_action"}
        params = {k: v for k, v in kwargs.items() if k != "action"}
        params["action"] = action
        params.setdefault("backend", self.config.get("backend", "pywinauto"))
        return dtr.dispatch(params, source="plugin")
