"""
读取工具插件 - 读取当前页面内容（Agent 观察能力的补充）
"""

from sdk.plugin_base import ToolPlugin

try:
    from loguru import logger
except ImportError:
    import logging

    logging.basicConfig(level=logging.INFO)
    logger = logging.getLogger("openofficeagent")


class ReadTool(ToolPlugin):
    """页面读取工具"""

    def get_name(self) -> str:
        return "read_tool"

    def get_version(self) -> str:
        return "1.0.0"

    def get_description(self) -> str:
        return """
读取工具 - 读取当前页面内容
- get_text: 获取页面文本内容（参数: max_len 可选，默认 3000）
- get_elements: 获取可交互元素列表（按钮/输入框/链接）
- get_html: 获取页面 HTML
- get_snapshot: 获取完整页面快照（标题/URL/文本/元素）
- get_title: 获取页面标题
- get_url: 获取当前 URL
"""

    def get_parameters_schema(self) -> dict:
        return {
            "type": "object",
            "properties": {
                "action": {
                    "type": "string",
                    "description": "操作: get_text, get_elements, get_html, get_snapshot, get_title, get_url",
                    "enum": ["get_text", "get_elements", "get_html", "get_snapshot", "get_title", "get_url"],
                },
                "max_len": {"type": "integer", "description": "文本最大长度（get_text）"},
            },
            "required": ["action"],
        }

    def execute(self, page, **kwargs) -> dict:
        action = kwargs.get("action", "")
        try:
            if action == "get_text":
                max_len = int(kwargs.get("max_len", 3000))
                return {"success": True, "content": page.get_page_text(max_len)}
            elif action == "get_elements":
                return {"success": True, "content": page.get_interactive_elements()}
            elif action == "get_html":
                html = page.execute_js("document.documentElement.outerHTML") or ""
                return {"success": True, "content": html[:50000], "length": len(html)}
            elif action == "get_snapshot":
                return {"success": True, "content": page.get_dom_snapshot()}
            elif action == "get_title":
                return {"success": True, "content": page.get_page_title()}
            elif action == "get_url":
                return {"success": True, "content": page.get_current_url()}
            return {"success": False, "error": f"未知操作: {action}"}
        except Exception as e:
            return {"success": False, "error": str(e)}

    def on_load(self):
        logger.info("读取工具已加载")

    def on_unload(self):
        logger.info("读取工具已卸载")
