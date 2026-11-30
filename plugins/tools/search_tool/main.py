"""
搜索工具插件 - 网页搜索（百度/必应/谷歌）
"""

import urllib.parse

from sdk.plugin_base import ToolPlugin

try:
    from loguru import logger
except ImportError:
    import logging

    logging.basicConfig(level=logging.INFO)
    logger = logging.getLogger("openofficeagent")

SEARCH_URLS = {
    "baidu": "https://www.baidu.com/s?wd={query}",
    "bing": "https://www.bing.com/search?q={query}",
    "google": "https://www.google.com/search?q={query}",
}


class SearchTool(ToolPlugin):
    """网页搜索工具"""

    def get_name(self) -> str:
        return "search_tool"

    def get_version(self) -> str:
        return "1.0.0"

    def get_description(self) -> str:
        return "网页搜索，参数: query (搜索关键词), engine (baidu/bing/google，默认 baidu)"

    def get_parameters_schema(self) -> dict:
        return {
            "type": "object",
            "properties": {
                "query": {"type": "string", "description": "搜索关键词"},
                "engine": {
                    "type": "string",
                    "description": "搜索引擎: baidu / bing / google",
                    "enum": ["baidu", "bing", "google"],
                },
            },
            "required": ["query"],
        }

    def execute(self, page, **kwargs) -> dict:
        query = kwargs.get("query", "").strip()
        if not query:
            return {"success": False, "error": "缺少 query 参数"}
        engine = kwargs.get("engine", "baidu") or "baidu"
        url_template = SEARCH_URLS.get(engine, SEARCH_URLS["baidu"])
        url = url_template.format(query=urllib.parse.quote(query))
        page.navigate(url)
        return {"success": True, "message": f"已在 {engine} 搜索「{query}」: {url}"}

    def on_load(self):
        logger.info("搜索工具已加载")

    def on_unload(self):
        logger.info("搜索工具已卸载")
