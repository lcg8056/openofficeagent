"""
二维码工具插件 - 由 qrcode / pyzbar 开源库组装
- generate: 生成二维码（参数: text 内容, filename 可选）
- decode: 识别图片中的二维码（参数: path 图片路径）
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


class QrcodeTool(ToolPlugin):
    """二维码工具（qrcode + pyzbar 组装）"""

    def __init__(self):
        self.config: dict = {}
        self.save_dir: str = os.path.expanduser("~/AgentBrowserWorkspace/qrcodes")

    def get_name(self) -> str:
        return "qrcode_tool"

    def get_version(self) -> str:
        return "1.0.0"

    def configure(self, config: dict):
        super().configure(config)
        self.save_dir = os.path.expanduser(
            self.config.get("save_dir", "~/AgentBrowserWorkspace/qrcodes")
        )
        os.makedirs(self.save_dir, exist_ok=True)

    def get_description(self) -> str:
        return f"""
二维码工具（qrcode + pyzbar 开源组装，保存目录: {self.save_dir}）
- generate: 生成二维码（参数: text, filename 可选）
- decode: 识别图片中的二维码（参数: path）
"""

    def get_parameters_schema(self) -> dict:
        return {
            "type": "object",
            "properties": {
                "action": {
                    "type": "string",
                    "description": "操作: generate, decode",
                    "enum": ["generate", "decode"],
                },
                "text": {"type": "string", "description": "二维码内容（generate）"},
                "path": {"type": "string", "description": "图片路径（decode）"},
                "filename": {"type": "string", "description": "输出文件名（可选）"},
            },
            "required": ["action"],
        }

    def execute(self, page, **kwargs) -> dict:
        action = kwargs.get("action", "")
        try:
            if action == "generate":
                return self._generate(kwargs.get("text", ""), kwargs.get("filename", ""))
            elif action == "decode":
                return self._decode(kwargs.get("path", ""))
            return {"success": False, "error": f"未知操作: {action}"}
        except Exception as e:
            return {"success": False, "error": f"二维码操作失败: {e}"}

    def _generate(self, text: str, filename: str) -> dict:
        import qrcode

        if not text:
            return {"success": False, "error": "缺少 text 参数"}
        if not filename:
            filename = f"qrcode_{datetime.datetime.now():%Y%m%d_%H%M%S}.png"
        path = filename if os.path.isabs(filename) else os.path.join(self.save_dir, filename)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        img = qrcode.make(text)
        img.save(path)
        return {"success": True, "message": f"二维码已生成 -> {path}", "path": path}

    def _decode(self, path: str) -> dict:
        from PIL import Image
        from pyzbar.pyzbar import decode

        if not os.path.exists(path):
            return {"success": False, "error": f"图片不存在: {path}"}
        results = decode(Image.open(path))
        if not results:
            return {"success": False, "error": "未识别到二维码"}
        return {
            "success": True,
            "content": [r.data.decode("utf-8", errors="replace") for r in results],
        }

    def on_load(self):
        logger.info("二维码工具已加载（qrcode + pyzbar 开源组装）")

    def on_unload(self):
        logger.info("二维码工具已卸载")
