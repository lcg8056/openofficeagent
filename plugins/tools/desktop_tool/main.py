# -*- coding: utf-8 -*-
"""桌面代理工具插件：把 core.desktop_tool_runtime 的 schema 暴露给 LLM。

桌面 U/I 动作与敏感文件/应用动作都在 schema 内；微信发送、验证码/支付、
确认令牌仍不在 schema 里。敏感动作每次都要真人批准并由宿主内部签发一次性令牌，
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
            "本机桌面代理：按屏幕坐标单步操作键鼠/窗口/截图，也可在授权目录内"
            "单步读写文件或启动 .exe；每次 tool call 只做一个动作。"
            "文件读写/启动应用属于敏感动作，必须由用户在对话框逐次批准后再执行；"
            "微信发送、验证码/支付、确认令牌不在本工具内。"
            "参数 schema：" + format_schema_for_prompt()
        )

    def get_parameters_schema(self) -> dict:
        return SCHEMA

    def execute(self, page, **kwargs) -> dict:
        return dispatch(kwargs, source="plugin")
