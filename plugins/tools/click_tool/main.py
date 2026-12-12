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
        # 🔴 2026-12-12：原实现 page.click(selector) 直接调 document.querySelector，
        # 穿透不了抖音等站点的 shadow DOM。统一走 page_adapter.call，支持
        # shadow DOM + 同源 iframe + text/label 语义定位。
        try:
            from core.page_adapter import call as adapter_call
        except Exception:
            adapter_call = None
        if adapter_call is not None:
            result = adapter_call(page, "click", selector=selector)
            if isinstance(result, dict) and result.get("success"):
                return {"success": True, "message": f"已点击元素: {selector}",
                        "selector": result.get("selector"), "by": result.get("by")}
            return {"success": False,
                    "error": (result.get("error", "未找到元素") if isinstance(result, dict) else "未找到元素")
                             + f": {selector}"}
        # 兜底：旧版 page.click 只对简单 DOM 页面有效
        clicked = page.click(selector)
        if clicked:
            return {"success": True, "message": f"已点击元素(legacy): {selector}"}
        return {"success": False, "error": f"未找到元素: {selector}"}

    def on_load(self):
        logger.info("点击工具已加载")

    def on_unload(self):
        logger.info("点击工具已卸载")
