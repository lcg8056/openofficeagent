# -*- coding: utf-8 -*-
"""桌面代理工具插件：把 core.desktop_tool_runtime 的 schema 暴露给 LLM。

只暴露低/中风险 UI 动作；文件、应用启动、微信发送、确认令牌都不在 schema 里。
每次 tool call 都转交唯一分发入口，闸门由 desktop_agent 统一执行。
"""
from __future__ import annotations

from core.desktop_tool_runtime import (
    SCHEMA, TOOL_NAME, dispatch, format_schema_for_prompt,
)
from sdk.plugin_base import ToolPlugin


class DesktopTool(ToolPlugin):
    def __init__(self):
        self.config: dict = {}

    def get_name(self) -> str:
        return TOOL_NAME

    def get_version(self) -> str:
        return "1.0.0"

    def get_type(self) -> str:
        return "tool"

    def configure(self, config: dict):
        super().configure(config or {})
        self.config = dict(config or {})

    def get_description(self) -> str:
        return (
            "本机桌面代理：按屏幕坐标单步操作键鼠/窗口/截图；"
            "每次 tool call 只做一个动作，必须先由用户在桌面工作台授权。"
            "文件读写、启动应用、微信发送、确认令牌不在本工具内。"
            "参数 schema：" + format_schema_for_prompt()
        )

    def get_parameters_schema(self) -> dict:
        return SCHEMA

    def execute(self, page, **kwargs) -> dict:
        return dispatch(kwargs, source="plugin")
