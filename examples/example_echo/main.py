# -*- coding: utf-8 -*-
"""
示例插件：回显文本（插件开发入门模板）
复制本目录到 plugins/tools/ 即可被应用自动发现加载。
"""
from sdk.plugin_base import ToolPlugin


class ExampleEchoTool(ToolPlugin):
    """示例插件：把传入的文本原样返回"""

    def get_name(self) -> str:
        return "example_echo"

    def get_version(self) -> str:
        return "1.0.0"

    def get_description(self) -> str:
        return "示例工具：回显文本。参数: text(必填)。用于演示插件开发。"

    def get_parameters_schema(self) -> dict:
        return {
            "type": "object",
            "properties": {
                "text": {"type": "string", "description": "要回显的文本"},
            },
            "required": ["text"],
        }

    def execute(self, page, **kwargs) -> dict:
        text = kwargs.get("text", "")
        return {"success": True, "message": f"收到: {text}", "echo": text}
