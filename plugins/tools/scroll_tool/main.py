"""
滚动工具插件 - 滚动页面
"""

import json

from sdk.plugin_base import ToolPlugin

try:
    from loguru import logger
except ImportError:
    import logging

    logging.basicConfig(level=logging.INFO)
    logger = logging.getLogger("openofficeagent")


class ScrollTool(ToolPlugin):
    """滚动工具"""

    def get_name(self) -> str:
        return "scroll_tool"

    def get_version(self) -> str:
        return "1.0.0"

    def get_description(self) -> str:
        return """
滚动工具
- up: 向上滚动（参数: amount 像素，默认 500）
- down: 向下滚动（参数: amount 像素，默认 500）
- top: 回到页面顶部
- bottom: 滚到页面底部
- to: 滚动到指定元素（参数: selector）
"""

    def get_parameters_schema(self) -> dict:
        return {
            "type": "object",
            "properties": {
                "action": {
                    "type": "string",
                    "description": "操作: up, down, top, bottom, to",
                    "enum": ["up", "down", "top", "bottom", "to"],
                },
                "amount": {"type": "integer", "description": "滚动像素数（up/down）"},
                "selector": {"type": "string", "description": "元素选择器（to）"},
            },
            "required": ["action"],
        }

    def execute(self, page, **kwargs) -> dict:
        action = kwargs.get("action", "")
        amount = int(kwargs.get("amount", 500) or 500)
        try:
            if action == "up":
                page.execute_js(f"window.scrollBy(0, -{amount}); true")
                return {"success": True, "message": f"向上滚动 {amount}px"}
            elif action == "down":
                page.execute_js(f"window.scrollBy(0, {amount}); true")
                return {"success": True, "message": f"向下滚动 {amount}px"}
            elif action == "top":
                page.execute_js("window.scrollTo(0, 0); true")
                return {"success": True, "message": "已回到页面顶部"}
            elif action == "bottom":
                page.execute_js("window.scrollTo(0, document.body.scrollHeight); true")
                return {"success": True, "message": "已滚到页面底部"}
            elif action == "to":
                selector = kwargs.get("selector", "")
                if not selector:
                    return {"success": False, "error": "缺少 selector 参数"}
                ok = page.scroll_to(selector)
                return (
                    {"success": True, "message": f"已滚动到元素 {selector}"}
                    if ok
                    else {"success": False, "error": f"未找到元素 {selector}"}
                )
            return {"success": False, "error": f"未知操作: {action}"}
        except Exception as e:
            return {"success": False, "error": str(e)}

    def on_load(self):
        logger.info("滚动工具已加载")

    def on_unload(self):
        logger.info("滚动工具已卸载")
