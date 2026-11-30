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
        filled = page.fill(selector, value)
        if filled:
            return {
                "success": True,
                "message": f"已在 {selector} 填入内容: {value[:30]}",
            }
        return {"success": False, "error": f"未找到输入框: {selector}"}

    def on_load(self):
        logger.info("填表工具已加载")

    def on_unload(self):
        logger.info("填表工具已卸载")
