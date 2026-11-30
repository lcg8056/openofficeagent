"""
RSS 订阅工具插件 - 由 feedparser 开源库组装
- read: 读取 RSS 源最新条目（参数: url 订阅地址, limit 可选）
- search: 在多个订阅中搜索关键字（参数: urls 列表, keyword）
"""

from sdk.plugin_base import ToolPlugin

try:
    from loguru import logger
except ImportError:
    import logging

    logging.basicConfig(level=logging.INFO)
    logger = logging.getLogger("openofficeagent")


class RssTool(ToolPlugin):
    """RSS 阅读工具（feedparser 组装）"""

    def get_name(self) -> str:
        return "rss_tool"

    def get_version(self) -> str:
        return "1.0.0"

    def get_description(self) -> str:
        return """
RSS 订阅工具（feedparser 开源库组装）
- read: 读取订阅源最新条目（参数: url, limit 可选，默认 10）
- search: 搜索关键字（参数: urls 列表, keyword, limit 可选）
"""

    def get_parameters_schema(self) -> dict:
        return {
            "type": "object",
            "properties": {
                "action": {
                    "type": "string",
                    "description": "操作: read, search",
                    "enum": ["read", "search"],
                },
                "url": {"type": "string", "description": "RSS 订阅地址"},
                "urls": {"type": "array", "description": "RSS 订阅地址列表（search）"},
                "keyword": {"type": "string", "description": "搜索关键字（search）"},
                "limit": {"type": "integer", "description": "最多返回条目数"},
            },
            "required": ["action"],
        }

    def execute(self, page, **kwargs) -> dict:
        action = kwargs.get("action", "")
        limit = int(kwargs.get("limit", 10) or 10)
        try:
            if action == "read":
                url = kwargs.get("url", "")
                if not url:
                    return {"success": False, "error": "缺少 url 参数"}
                return self._read(url, limit)
            elif action == "search":
                urls = kwargs.get("urls") or []
                keyword = kwargs.get("keyword", "")
                if not urls or not keyword:
                    return {"success": False, "error": "缺少 urls 或 keyword 参数"}
                return self._search(urls, keyword, limit)
            return {"success": False, "error": f"未知操作: {action}"}
        except Exception as e:
            return {"success": False, "error": f"RSS 读取失败: {e}"}

    def _read(self, url: str, limit: int) -> dict:
        import feedparser

        feed = feedparser.parse(url)
        entries = []
        for e in feed.entries[:limit]:
            entries.append({
                "title": e.get("title", ""),
                "link": e.get("link", ""),
                "published": e.get("published", ""),
                "summary": (e.get("summary", "") or "")[:300],
            })
        return {
            "success": True,
            "content": entries,
            "count": len(entries),
            "feed_title": feed.feed.get("title", ""),
        }

    def _search(self, urls: list, keyword: str, limit: int) -> dict:
        import feedparser

        results = []
        for url in urls[:10]:
            feed = feedparser.parse(url)
            for e in feed.entries[:50]:
                haystack = f"{e.get('title', '')} {e.get('summary', '')}".lower()
                if keyword.lower() in haystack:
                    results.append({
                        "title": e.get("title", ""),
                        "link": e.get("link", ""),
                        "published": e.get("published", ""),
                    })
        return {"success": True, "content": results[:limit], "count": len(results[:limit])}

    def on_load(self):
        logger.info("RSS 工具已加载（feedparser 开源组装）")

    def on_unload(self):
        logger.info("RSS 工具已卸载")
