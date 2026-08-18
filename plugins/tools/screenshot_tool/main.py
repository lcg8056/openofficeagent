"""
截图工具插件 - 截取当前页面并保存
"""

import os
import datetime

from sdk.plugin_base import ToolPlugin

try:
    from loguru import logger
except ImportError:
    import logging

    logging.basicConfig(level=logging.INFO)
    logger = logging.getLogger("agentbrowser")


class ScreenshotTool(ToolPlugin):
    """截图工具"""

    def __init__(self):
        self.config: dict = {}
        self.save_dir: str = os.path.expanduser("~/AgentBrowserWorkspace/screenshots")

    def get_name(self) -> str:
        return "screenshot_tool"

    def get_version(self) -> str:
        return "1.0.0"

    def configure(self, config: dict):
        super().configure(config)
        self.save_dir = os.path.expanduser(
            self.config.get("save_dir", "~/AgentBrowserWorkspace/screenshots")
        )
        os.makedirs(self.save_dir, exist_ok=True)

    def get_description(self) -> str:
        return f"截取当前页面截图保存到本地（参数: filename 可选，默认保存到 {self.save_dir}）"

    def get_parameters_schema(self) -> dict:
        return {
            "type": "object",
            "properties": {
                "filename": {"type": "string", "description": "保存的文件名（可选）"}
            },
            "required": [],
        }

    def execute(self, page, **kwargs) -> dict:
        filename = kwargs.get("filename", "")
        if not filename:
            filename = f"screenshot_{datetime.datetime.now():%Y%m%d_%H%M%S}.png"
        if not os.path.isabs(filename):
            filename = os.path.join(self.save_dir, filename)
        os.makedirs(os.path.dirname(filename), exist_ok=True)
        data = page.screenshot(filename)
        return {
            "success": True,
            "message": f"截图已保存 -> {filename}",
            "path": filename,
            "bytes": len(data),
        }

    def on_load(self):
        logger.info(f"截图工具已加载，保存目录: {self.save_dir}")

    def on_unload(self):
        logger.info("截图工具已卸载")
