"""
截图工具插件 - 截取当前页面并保存
"""

import os
import datetime
from pathlib import Path

from sdk.plugin_base import ToolPlugin

try:
    from loguru import logger
except ImportError:
    import logging

    logging.basicConfig(level=logging.INFO)
    logger = logging.getLogger("openofficeagent")


class ScreenshotTool(ToolPlugin):
    """截图工具"""

    def __init__(self):
        self.config: dict = {}
        self.save_dir: str = os.path.expanduser("~/OOAWorkspace/screenshots")

    def get_name(self) -> str:
        return "screenshot_tool"

    def get_version(self) -> str:
        return "1.0.0"

    def configure(self, config: dict):
        super().configure(config)
        self.save_dir = os.path.expanduser(
            self.config.get("save_dir", "~/OOAWorkspace/screenshots")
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
        # 🔴 绝对路径不再直通：必须落在宿主配置的 save_dir 内。
        target = Path(str(filename)).expanduser()
        if not target.is_absolute():
            target = Path(self.save_dir) / target
        base = Path(self.save_dir).resolve()
        try:
            resolved = target.resolve()
            if os.path.commonpath([str(base), str(resolved)]) != str(base):
                raise ValueError("路径超出截图保存目录")
        except Exception as exc:
            return {"success": False, "error": f"截图路径不被允许：{str(exc)[:120]}"}
        os.makedirs(resolved.parent, exist_ok=True)
        try:
            data = page.screenshot(str(resolved))
        except Exception as exc:
            return {"success": False, "error": f"截图失败：{type(exc).__name__}: {str(exc)[:120]}"}
        if not data or not resolved.exists() or resolved.stat().st_size == 0:
            return {"success": False, "error": "截图未落盘（空文件或引擎返回空）"}
        return {
            "success": True,
            "message": f"截图已保存 -> {resolved}",
            "path": str(resolved),
            "bytes": len(data),
        }

    def on_load(self):
        logger.info(f"截图工具已加载，保存目录: {self.save_dir}")

    def on_unload(self):
        logger.info("截图工具已卸载")
