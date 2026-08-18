"""
批量采集工具插件 - 由 scrapy（选择器）+ requests（并发抓取）开源组装
- crawl: 抓取多个 URL，提取标题/正文/链接，保存结果
- links: 抓取页面并提取所有链接
- search_links: 从起始页提取链接并批量抓取标题（轻量站内爬取）
"""

import os
import json
import datetime
from concurrent.futures import ThreadPoolExecutor

import requests

from sdk.plugin_base import ToolPlugin

try:
    from loguru import logger
except ImportError:
    import logging

    logging.basicConfig(level=logging.INFO)
    logger = logging.getLogger("agentbrowser")


class CrawlerTool(ToolPlugin):
    """批量采集工具（scrapy 组装）"""

    def __init__(self):
        self.config: dict = {}
        self.save_dir: str = os.path.expanduser("~/AgentBrowserWorkspace/crawls")

    def get_name(self) -> str:
        return "crawler_tool"

    def get_version(self) -> str:
        return "1.0.0"

    def configure(self, config: dict):
        super().configure(config)
        self.save_dir = os.path.expanduser(
            self.config.get("save_dir", "~/AgentBrowserWorkspace/crawls")
        )
        os.makedirs(self.save_dir, exist_ok=True)

    def get_description(self) -> str:
        return f"""
批量采集工具（scrapy + requests 开源组装，结果保存到 {self.save_dir}）
- crawl: 抓取多个 URL（参数: urls 列表, max_len 可选），提取标题/正文并保存 JSON
- links: 提取页面所有链接（参数: url, limit 可选）
- search_links: 从起始页提取链接并批量抓取标题（参数: url, limit 可选）
"""

    def get_parameters_schema(self) -> dict:
        return {
            "type": "object",
            "properties": {
                "action": {
                    "type": "string",
                    "description": "操作: crawl, links, search_links",
                    "enum": ["crawl", "links", "search_links"],
                },
                "urls": {"type": "array", "description": "URL 列表（crawl）"},
                "url": {"type": "string", "description": "起始 URL（links/search_links）"},
                "limit": {"type": "integer", "description": "最大链接数"},
                "max_len": {"type": "integer", "description": "正文最大长度"},
            },
            "required": ["action"],
        }

    # ---------- 抓取 ----------

    @staticmethod
    def _fetch(url: str, timeout: int = 20) -> str:
        resp = requests.get(url, headers={"User-Agent": "AgentBrowser/1.0"}, timeout=timeout)
        resp.raise_for_status()
        return resp.text

    def _parse(self, html: str, url: str, max_len: int) -> dict:
        """用 scrapy Selector 解析页面"""
        from scrapy.selector import Selector

        sel = Selector(text=html)
        title = sel.css("title::text").get("").strip()
        # 正文：优先 article，其次 body 文本
        body_sel = sel.css("article") or sel.css("main") or sel
        text = " ".join(body_sel.css("p::text, h1::text, h2::text, h3::text").getall()).strip()
        links = sel.css("a::attr(href)").getall()
        return {
            "url": url,
            "title": title,
            "text": text[:max_len],
            "links": links[:50],
        }

    def execute(self, page, **kwargs) -> dict:
        action = kwargs.get("action", "")
        max_len = int(kwargs.get("max_len", 3000) or 3000)
        limit = int(kwargs.get("limit", 20) or 20)
        try:
            if action == "crawl":
                urls = kwargs.get("urls") or []
                return self._crawl(urls, max_len)
            elif action == "links":
                url = kwargs.get("url", "")
                if not url:
                    return {"success": False, "error": "缺少 url 参数"}
                html = self._fetch(url)
                from scrapy.selector import Selector

                links = Selector(text=html).css("a::attr(href)").getall()[:limit]
                return {"success": True, "content": links, "count": len(links)}
            elif action == "search_links":
                url = kwargs.get("url", "")
                if not url:
                    return {"success": False, "error": "缺少 url 参数"}
                html = self._fetch(url)
                from scrapy.selector import Selector

                from urllib.parse import urljoin

                links = []
                for href in Selector(text=html).css("a::attr(href)").getall()[:limit]:
                    full = urljoin(url, href)
                    if full.startswith("http"):
                        links.append(full)
                return self._crawl(links, max_len, prefix="search")
            return {"success": False, "error": f"未知操作: {action}"}
        except Exception as e:
            return {"success": False, "error": f"采集失败: {e}"}

    def _crawl(self, urls: list, max_len: int, prefix: str = "crawl") -> dict:
        if not urls:
            return {"success": False, "error": "缺少 urls 参数"}
        results = []
        with ThreadPoolExecutor(max_workers=5) as pool:
            futures = {pool.submit(self._fetch, u): u for u in urls[:30]}
            for fut in futures:
                url = futures[fut]
                try:
                    html = fut.result()
                    results.append(self._parse(html, url, max_len))
                except Exception as e:
                    results.append({"url": url, "error": str(e)[:100]})

        ts = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
        out_path = os.path.join(self.save_dir, f"{prefix}_{ts}.json")
        with open(out_path, "w", encoding="utf-8") as f:
            json.dump(results, f, indent=2, ensure_ascii=False)
        ok_count = sum(1 for r in results if "error" not in r)
        return {
            "success": True,
            "message": f"采集完成: {ok_count}/{len(results)} 成功，结果已保存 -> {out_path}",
            "content": results,
            "path": out_path,
        }

    def on_load(self):
        logger.info("批量采集工具已加载（scrapy + requests 开源组装）")

    def on_unload(self):
        logger.info("批量采集工具已卸载")
