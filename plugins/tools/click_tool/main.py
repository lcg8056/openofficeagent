"""
点击工具插件 - 点击页面上的某个元素
"""

from sdk.plugin_base import ToolPlugin

try:
    from loguru import logger
except ImportError:
    import logging

    logging.basicConfig(level=logging.INFO)
    logger = logging.getLogger("openofficeagent")


class ClickTool(ToolPlugin):
    """点击工具"""

    def get_name(self) -> str:
        return "click_tool"

    def get_version(self) -> str:
        return "1.0.0"

    def get_description(self) -> str:
        return "点击页面上的某个元素，参数: selector (CSS 选择器)"

    def get_parameters_schema(self) -> dict:
        return {
            "type": "object",
            "properties": {
                "selector": {
                    "type": "string",
                    "description": "要点击元素的 CSS 选择器，如 #login-btn 或 .submit",
                }
            },
            "required": ["selector"],
        }

    def execute(self, page, **kwargs) -> dict:
        selector = kwargs.get("selector", "")
        if not selector:
            return {"success": False, "error": "缺少 selector 参数"}
        clicked = page.click(selector)
        if clicked:
            return {"success": True, "message": f"已点击元素: {selector}"}
        return {"success": False, "error": f"未找到元素: {selector}"}

    def on_load(self):
        logger.info("点击工具已加载")

    def on_unload(self):
        logger.info("点击工具已卸载")
