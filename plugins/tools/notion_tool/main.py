"""
Notion 集成工具插件 - 由 notion-client 开源库组装
- query: 查询数据库（参数: database_id, filter 可选）
- create_page: 创建页面/数据库条目（参数: database_id, title, properties 可选 dict）
- create_note: 在页面追加内容块（参数: page_id, content）
- search: 搜索 Notion（参数: query）
场景："把这份报告发到我的 Notion 数据库"

使用：在 Notion 集成中创建 Internal Integration 获取 token，配置到插件 token 字段。
"""

import json
import os

from sdk.plugin_base import ToolPlugin

try:
    from loguru import logger
except ImportError:
    import logging

    logging.basicConfig(level=logging.INFO)
    logger = logging.getLogger("openofficeagent")


class NotionTool(ToolPlugin):
    """Notion 读写工具（notion-client 组装）"""

    def __init__(self):
        self.config: dict = {}
        self.token: str = ""

    def get_name(self) -> str:
        return "notion_tool"

    def get_version(self) -> str:
        return "1.0.0"

    def configure(self, config: dict):
        super().configure(config)
        self.token = self.config.get("token", "") or os.environ.get("NOTION_TOKEN", "")

    def get_description(self) -> str:
        return """
Notion 读写（notion-client 开源组装）
- query: 查询数据库（参数: database_id, filter 可选）
- create_page: 创建数据库条目（参数: database_id, title, properties 可选）
- create_note: 在页面追加内容（参数: page_id, content）
- search: 搜索（参数: query）
"""

    def get_parameters_schema(self) -> dict:
        return {
            "type": "object",
            "properties": {
                "action": {
                    "type": "string",
                    "description": "操作: query, create_page, create_note, search",
                    "enum": ["query", "create_page", "create_note", "search"],
                },
                "database_id": {"type": "string", "description": "Notion 数据库 ID"},
                "page_id": {"type": "string", "description": "Notion 页面 ID"},
                "title": {"type": "string", "description": "标题（create_page）"},
                "properties": {"type": "object", "description": "其他属性（create_page）"},
                "content": {"type": "string", "description": "内容文本（create_note）"},
                "query": {"type": "string", "description": "搜索关键词"},
                "filter": {"type": "object", "description": "查询过滤器"},
            },
            "required": ["action"],
        }

    def _client(self):
        from notion_client import Client

        if not self.token:
            raise RuntimeError("未配置 Notion token，请在插件配置中设置 token 或环境变量 NOTION_TOKEN")
        return Client(auth=self.token)

    def execute(self, page, **kwargs) -> dict:
        action = kwargs.get("action", "")
        try:
            client = self._client()
            if action == "query":
                database_id = kwargs.get("database_id", "")
                if not database_id:
                    return {"success": False, "error": "缺少 database_id 参数"}
                result = client.databases.query(
                    database_id=database_id,
                    **({"filter": kwargs.get("filter")} if kwargs.get("filter") else {}),
                )
                results = []
                for r in result.get("results", []):
                    title_props = [v for v in r.get("properties", {}).values() if v.get("type") == "title"]
                    title = "".join(t.get("plain_text", "") for t in (title_props[0].get("title", []) if title_props else []))
                    results.append({"id": r.get("id", ""), "title": title})
                return {"success": True, "content": results, "count": len(results)}
            if action == "create_page":
                database_id = kwargs.get("database_id", "")
                title = kwargs.get("title", "")
                if not database_id or not title:
                    return {"success": False, "error": "缺少 database_id/title 参数"}
                properties = {"Name": {"title": [{"text": {"content": title}}]}}
                for k, v in (kwargs.get("properties") or {}).items():
                    properties[k] = {"rich_text": [{"text": {"content": str(v)}}]}
                created = client.pages.create(parent={"database_id": database_id}, properties=properties)
                return {"success": True, "message": f"已在 Notion 创建条目: {title}", "id": created.get("id", "")}
            if action == "create_note":
                page_id = kwargs.get("page_id", "")
                content = kwargs.get("content", "")
                if not page_id or not content:
                    return {"success": False, "error": "缺少 page_id/content 参数"}
                client.blocks.children.append(
                    block_id=page_id,
                    children=[{"object": "block", "type": "paragraph",
                               "paragraph": {"rich_text": [{"type": "text", "text": {"content": content}}]}}],
                )
                return {"success": True, "message": "内容已追加到 Notion 页面"}
            if action == "search":
                query = kwargs.get("query", "")
                result = client.search(query=query)
                items = [{"id": r.get("id", ""), "title": (r.get("title") or [{}])[0].get("plain_text", "") if r.get("title") else r.get("object", "")} for r in result.get("results", [])]
                return {"success": True, "content": items, "count": len(items)}
            return {"success": False, "error": f"未知操作: {action}"}
        except Exception as e:
            msg = str(e)
            if "token" in msg.lower() or "Notion" in msg or "配置" in msg:
                return {"success": False, "error": msg}
            return {"success": False, "error": f"Notion 操作失败: {msg[:200]}"}

    def on_load(self):
        logger.info("Notion 工具已加载（notion-client 开源组装）")

    def on_unload(self):
        logger.info("Notion 工具已卸载")
