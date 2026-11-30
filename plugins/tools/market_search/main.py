"""
插件市场检索工具 - 用户大模型快速检索市场并自动装配
==================================================
闭环：
  - Agent 执行任务时若缺工具，可用自然语言语义检索插件市场
  - 优先调市场 /api/search_semantic（服务端向量检索）；不可用时降级关键词搜索
  - 命中后自动安装（PluginManager.install_plugin），新工具立即注册进 Agent
  - 返回插件清单供 Agent 直接调用
"""

import os
import sys
import re
from typing import Dict, List, Optional

BASE_DIR = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(
    os.path.abspath(__file__)))))
if BASE_DIR not in sys.path:
    sys.path.insert(0, BASE_DIR)

from sdk.plugin_base import ToolPlugin  # noqa: E402

try:
    from loguru import logger
except ImportError:
    import logging

    logging.basicConfig(level=logging.INFO)
    logger = logging.getLogger("openofficeagent")

TOOL_ALIAS = "marketsearch"


class MarketSearchTool(ToolPlugin):
    """语义检索插件市场并自动安装"""

    def __init__(self):
        self.config: dict = {}
        self._plugin_manager = None  # 由 main.py 注入
        self.market_url = "http://127.0.0.1:8765"

    def get_name(self) -> str:
        return "market_search"

    def get_version(self) -> str:
        return "1.0.0"

    def get_description(self) -> str:
        return """
插件市场检索工具：用自然语言描述想做的事，从插件市场找到最合适的插件并自动安装。
- 参数: query(必需, 需求描述，如"把网页转成PDF"或"定时抓取数据"), auto_install(bool, 命中后自动安装),
        limit(int, 返回数量上限)。
- 适合场景：任务需要的能力当前工具没有、用户说"有没有 xx 插件"、想扩展 Agent 能力时。
- 安装成功后新工具会立即注册，可直接在后续步骤中调用。
"""

    def get_parameters_schema(self) -> dict:
        return {
            "type": "object",
            "properties": {
                "query": {"type": "string", "description": "自然语言需求描述（必填）"},
                "auto_install": {"type": "boolean", "description": "命中后自动安装（默认 true）"},
                "limit": {"type": "integer", "description": "返回数量上限（默认 5）"},
            },
            "required": ["query"],
        }

    # ---------- 检索 ----------

    def _search(self, query: str, limit: int, include_local: bool = True) -> List[Dict]:
        """优先语义检索，降级关键词搜索；市场未命中且 include_local 时回退本地已装插件"""
        import requests

        base = self.market_url.rstrip("/")
        items = []
        # 1) 语义检索端点
        try:
            resp = requests.get(f"{base}/api/search_semantic",
                                params={"q": query, "limit": limit}, timeout=10)
            if resp.status_code == 200:
                items = resp.json().get("items", [])
        except Exception as e:
            logger.debug(f"语义检索不可用，降级关键词: {e}")
        # 2) 关键词搜索（语义未命中时）
        if not items:
            try:
                resp = requests.get(f"{base}/api/search",
                                    params={"q": query, "per_page": limit}, timeout=10)
                if resp.status_code == 200:
                    items = resp.json().get("items", [])
            except Exception as e:
                logger.warning(f"市场搜索失败: {e}")
        # 3) 市场未命中：可选回退本地已安装插件（含用户自己刚生成的插件）
        if not items and include_local:
            items = self._search_local(query, limit)
        return items

    def _search_local(self, query: str, limit: int) -> List[Dict]:
        """在本地已加载插件中模糊检索（自己生成的插件立即可被找到）"""
        try:
            from difflib import SequenceMatcher

            pm = self._plugin_manager
            if pm is None:
                from core.plugin_manager import PluginManager

                pm = PluginManager(
                    plugins_dir=os.path.join(BASE_DIR, "plugins"),
                    config_dir=os.path.join(BASE_DIR, "config"),
                    market_url=self.market_url,
                )
                self._plugin_manager = pm
            ql = query.lower()
            # 中文 2-gram + 英文词 token 化
            def grams(s):
                s = s.lower()
                cjk = re.findall(r"[\u4e00-\u9fff]", s)
                words = set(re.findall(r"[a-z0-9]{2,}", s))
                bigrams = {cjk[i] + cjk[i + 1] for i in range(len(cjk) - 1)}
                return bigrams | words

            qg = grams(ql)
            scored = []
            for plug in pm.get_all_plugins():  # list[dict]
                name = plug.get("name", "")
                text = " ".join([name, plug.get("description", "")]).lower()
                if not text:
                    continue
                tg = grams(text)
                overlap = len(qg & tg)
                sim = SequenceMatcher(None, ql, text).ratio()
                score = overlap * 2.0 + sim * 0.5
                if score > 0.5:
                    scored.append((score, {
                        "id": name, "name": name, "version": plug.get("version", "1.0.0"),
                        "type": plug.get("type", "tool"),
                        "description": plug.get("description", ""),
                        "downloads": 0, "rating": 0, "installed": True,
                    }))
            scored.sort(key=lambda x: x[0], reverse=True)
            return [c for _s, c in scored[:limit]]
        except Exception as e:
            logger.debug(f"本地检索失败: {e}")
            return []

    def _install(self, plugin_id: str) -> bool:
        """自动安装插件（本地已存在则跳过下载）"""
        if self._plugin_manager is None:
            from core.plugin_manager import PluginManager

            self._plugin_manager = PluginManager(
                plugins_dir=os.path.join(BASE_DIR, "plugins"),
                config_dir=os.path.join(BASE_DIR, "config"),
                market_url=self.market_url,
            )
        # 本地已加载（含用户刚生成/已安装的）→ 直接可用
        if self._plugin_manager.get_plugin(plugin_id) is not None:
            return True
        try:
            return self._plugin_manager.install_plugin(plugin_id)
        except Exception as e:
            logger.warning(f"安装插件 {plugin_id} 失败: {e}")
            return False

    # ---------- 主执行 ----------

    def execute(self, page, **kwargs) -> dict:
        query = (kwargs.get("query") or "").strip()
        if not query:
            return {"success": False, "error": "缺少 query 参数（请描述要找的插件能力）"}
        auto_install = kwargs.get("auto_install", True)
        limit = max(1, min(int(kwargs.get("limit", 5) or 5), 20))
        include_local = bool(kwargs.get("include_local", True))

        try:
            items = self._search(query, limit, include_local=include_local)
            if not items:
                return {"success": True,
                        "message": f"插件市场未找到匹配「{query}」的插件",
                        "found": 0, "items": []}

            installed = []
            if auto_install:
                for item in items:
                    pid = item.get("id") or item.get("name")
                    if pid and self._install(pid):
                        installed.append(pid)

            result_items = [
                {
                    "id": i.get("id") or i.get("name"),
                    "name": i.get("name"),
                    "version": i.get("version"),
                    "type": i.get("type"),
                    "description": i.get("description", ""),
                    "downloads": i.get("downloads", 0),
                    "rating": i.get("rating", 0),
                    "installed": (i.get("id") or i.get("name")) in installed,
                }
                for i in items
            ]
            return {
                "success": True,
                "message": f"找到 {len(result_items)} 个匹配插件，已自动安装 {len(installed)} 个"
                           if installed else f"找到 {len(result_items)} 个匹配插件",
                "found": len(result_items),
                "items": result_items,
                "installed": installed,
            }
        except Exception as e:
            logger.exception("市场检索失败")
            return {"success": False, "error": f"市场检索失败: {str(e)[:200]}"}

    def on_load(self):
        logger.info("市场检索工具已加载（Agent 可自动检索并装配插件）")
