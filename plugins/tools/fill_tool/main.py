"""
填表工具插件 - 在输入框中填入内容
"""

from sdk.plugin_base import ToolPlugin

try:
    from loguru import logger
except ImportError:
    import logging

    logging.basicConfig(level=logging.INFO)
    logger = logging.getLogger("openofficeagent")


class FillTool(ToolPlugin):
    """填表工具"""

    def get_name(self) -> str:
        return "fill_tool"

    def get_version(self) -> str:
        return "1.0.0"

    def get_description(self) -> str:
        return "在输入框中填入内容，参数: selector (CSS 选择器), value (要填入的内容)"

    def get_parameters_schema(self) -> dict:
        return {
            "type": "object",
            "properties": {
                "selector": {
                    "type": "string",
                    "description": "输入框的 CSS 选择器，如 #username",
                },
                "value": {
                    "type": "string",
                    "description": "要填入的内容",
                },
            },
            "required": ["selector", "value"],
        }

    def execute(self, page, **kwargs) -> dict:
        selector = kwargs.get("selector", "")
        value = kwargs.get("value", "")
        if not selector:
            return {"success": False, "error": "缺少 selector 参数"}
        # 🔴 2026-12-12：原实现 page.fill(selector, value) 直接调 document.querySelector，
        # 穿透不了抖音等站点的 shadow DOM。统一走 page_adapter.call。
        try:
            from core.page_adapter import call as adapter_call
        except Exception:
            adapter_call = None
        if adapter_call is not None:
            result = adapter_call(page, "fill", selector=selector, value=value)
            if isinstance(result, dict) and result.get("success"):
                return {"success": True,
                        "message": f"已在 {selector} 填入内容: {str(value)[:30]}",
                        "selector": result.get("selector"), "by": result.get("by")}
            return {"success": False,
                    "error": (result.get("error", "未找到输入框") if isinstance(result, dict) else "未找到输入框")
                             + f": {selector}"}
        filled = page.fill(selector, value)
        if filled:
            return {
                "success": True,
                "message": f"已在 {selector} 填入内容: {str(value)[:30]}",
            }
        return {"success": False, "error": f"未找到输入框: {selector}"}

    def on_load(self):
        logger.info("填表工具已加载")

    def on_unload(self):
        logger.info("填表工具已卸载")
