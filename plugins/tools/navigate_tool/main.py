"""
导航工具插件 - 导航到新的 URL
"""

from sdk.plugin_base import ToolPlugin

try:
    from loguru import logger
except ImportError:
    import logging

    logging.basicConfig(level=logging.INFO)
    logger = logging.getLogger("openofficeagent")


class NavigateTool(ToolPlugin):
    """导航工具"""

    def get_name(self) -> str:
        return "navigate_tool"

    def get_version(self) -> str:
        return "1.0.0"

    def get_description(self) -> str:
        return "导航到新的 URL，参数: url (目标网址)"

    def get_parameters_schema(self) -> dict:
        return {
            "type": "object",
            "properties": {
                "url": {"type": "string", "description": "目标 URL，如 https://www.baidu.com"}
            },
            "required": ["url"],
        }

    def execute(self, page, **kwargs) -> dict:
        url = kwargs.get("url", "")
        if not url:
            return {"success": False, "error": "缺少 url 参数"}
        if not url.startswith(("http://", "https://")):
            url = "https://" + url
        page.navigate(url)
        return {"success": True, "message": f"正在导航到: {url}"}

    def on_load(self):
        logger.info("导航工具已加载")

    def on_unload(self):
        logger.info("导航工具已卸载")
