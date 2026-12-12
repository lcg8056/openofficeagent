"""
剪贴板工具插件 - 复制 / 粘贴 / 上传
- get: 读取系统剪贴板文本
- set: 把文本复制到系统剪贴板
- paste: 把剪贴板内容（或指定文本）填入页面输入框
- upload: 上传本地文件到网页（配合 BrowserEngine 的文件选择器）
"""

import os
from typing import Optional

from sdk.plugin_base import ToolPlugin

try:
    from loguru import logger
except ImportError:
    import logging

    logging.basicConfig(level=logging.INFO)
    logger = logging.getLogger("openofficeagent")


class ClipboardTool(ToolPlugin):
    """剪贴板 / 粘贴 / 上传工具"""

    def get_name(self) -> str:
        return "clipboard_tool"

    def get_version(self) -> str:
        return "1.0.0"

    def get_description(self) -> str:
        return """
剪贴板与上传工具
- get: 读取系统剪贴板文本
- set: 复制文本到系统剪贴板（参数: text）
- paste: 把文本填入页面输入框（参数: selector, text 可选，缺省用剪贴板内容）
- upload: 上传本地文件到网页（参数: selector 为 <input type=file> 的选择器, path 为本地文件路径）
"""

    def get_parameters_schema(self) -> dict:
        return {
            "type": "object",
            "properties": {
                "action": {
                    "type": "string",
                    "description": "操作: get, set, paste, upload",
                    "enum": ["get", "set", "paste", "upload"],
                },
                "selector": {"type": "string", "description": "页面元素 CSS 选择器（paste/upload 用）"},
                "text": {"type": "string", "description": "要复制/粘贴的文本"},
                "path": {"type": "string", "description": "要上传的本地文件路径"},
            },
            "required": ["action"],
        }

    # ---------- 剪贴板 ----------

    @staticmethod
    def _clipboard():
        from PyQt6.QtWidgets import QApplication

        app = QApplication.instance()
        if app is None:
            raise RuntimeError("剪贴板需要 GUI 环境（QApplication）")
        return app.clipboard()

    def _get_clipboard(self) -> dict:
        # 优先 QClipboard，回退 pyperclip（开源组装）
        try:
            text = self._clipboard().text() or ""
        except Exception:
            try:
                import pyperclip

                text = pyperclip.paste()
            except Exception as e:
                return {"success": False, "error": f"剪贴板不可用: {e}"}
        return {"success": True, "content": text, "length": len(text)}

    def _set_clipboard(self, text: str) -> dict:
        try:
            self._clipboard().setText(text)
        except Exception:
            try:
                import pyperclip

                pyperclip.copy(text)
            except Exception as e:
                return {"success": False, "error": f"剪贴板不可用: {e}"}
        return {"success": True, "message": f"已复制到剪贴板: {text[:50]}"}

    def _paste_to_page(self, page, selector: str, text: Optional[str]) -> dict:
        if text is None:
            try:
                text = self._clipboard().text() or ""
            except Exception as e:
                return {"success": False, "error": f"读取剪贴板失败: {e}"}
        if not selector:
            return {"success": False, "error": "缺少 selector 参数"}
        # 🔴 2026-12-12：统一走 page_adapter.call 穿透 shadow DOM / iframe。
        try:
            from core.page_adapter import call as adapter_call
        except Exception:
            adapter_call = None
        if adapter_call is not None:
            result = adapter_call(page, "fill", selector=selector, value=text)
            if isinstance(result, dict) and result.get("success"):
                return {"success": True, "message": f"已粘贴 {len(text)} 字符到 {selector}",
                        "selector": result.get("selector"), "by": result.get("by")}
            return {"success": False,
                    "error": (result.get("error", "未找到输入框") if isinstance(result, dict) else "未找到输入框")
                             + f": {selector}"}
        filled = page.fill(selector, text)
        if filled:
            return {"success": True, "message": f"已粘贴 {len(text)} 字符到 {selector}"}
        return {"success": False, "error": f"未找到输入框: {selector}"}

    def _upload_file(self, page, selector: str, path: str) -> dict:
        """上传本地文件到网页（<input type=file>）"""
        if not selector:
            return {"success": False, "error": "缺少 selector 参数"}
        if not path:
            return {"success": False, "error": "缺少 path 参数"}
        path = os.path.abspath(os.path.expanduser(path))
        if not os.path.exists(path):
            return {"success": False, "error": f"文件不存在: {path}"}

        # 🔴 旧实现 click 后直接 success=True 是谎报：set_file_picker_paths 只是记录，
        # QWebEngine 不会自动填充文件对话框，文件从未真正上传。如实返回需手动选择。
        try:
            if hasattr(page, "set_file_picker_paths"):
                page.set_file_picker_paths([path])
        except Exception:
            pass
        # 🔴 2026-12-12：click 也统一走 page_adapter.call，穿透 shadow DOM / iframe。
        try:
            from core.page_adapter import call as adapter_call
            clicked = adapter_call(page, "click", selector=selector)
            ok = isinstance(clicked, dict) and clicked.get("success")
        except Exception:
            ok = page.click(selector)
        if not ok:
            return {"success": False, "error": f"未找到文件上传控件: {selector}"}
        return {"success": False, "manual": True,
                "error": f"GUI 浏览器需在文件对话框手动选择: {path}。静默上传请走 Playwright 的 upload 动作。"}

    # ---------- 执行 ----------

    def execute(self, page, **kwargs) -> dict:
        action = kwargs.get("action", "")
        if action == "get":
            return self._get_clipboard()
        elif action == "set":
            return self._set_clipboard(kwargs.get("text", ""))
        elif action == "paste":
            return self._paste_to_page(page, kwargs.get("selector", ""), kwargs.get("text"))
        elif action == "upload":
            return self._upload_file(page, kwargs.get("selector", ""), kwargs.get("path", ""))
        return {"success": False, "error": f"未知操作: {action}"}

    def on_load(self):
        logger.info("剪贴板工具已加载")

    def on_unload(self):
        logger.info("剪贴板工具已卸载")
