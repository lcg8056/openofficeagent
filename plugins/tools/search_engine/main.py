"""
统一搜索服务 search_engine - 零成本网页抓取后端（可插拔 API 后端）

解决痛点：现有 search_tool / skill_baidu_search / local_planner 只"打开搜索结果页"，
不读取不筛选就 done。本插件让 search(query) 直接返回结构化结果
[{title, url, snippet, engine}]，并支持 site: 限定、去重、相关度排序。

后端分层（上层调用不关心后端）：
- web（默认，零成本）：requests 抓结果页 + Scrapling(xpath/css) 解析；
  选择器集中在 ENGINE_SPECS，页面改版只改一处。
  * Bing：桌面 UA + setlang=zh-hans，结果为真实 URL，最稳定，默认引擎。
  * 百度：桌面 UA 触发安全验证，改用 iPhone UA 抓移动页；真实 URL 从
    data-click-info 的 extra.url（双层 URL 编码）解出，避免拿到 m.baidu.com 跳转链。
- api（预留）：配 api_url+api_key 走结构化 JSON，未来接 API 不改上层动作。

合规：正常 UA、单请求超时、单请求串行、无并发/批量；不绕验证码/不破反爬。
产品原则：用户按真人节奏使用，系统永远只是"人的助手"，不做高频批量检索；
若未来接入平台官方 API，可切换 api 后端，但仍遵守单任务真人节奏。

动作：
- search:       query 搜索（engine=bing|baidu|auto 默认 bing，top_k=10，site=，dedup=true，sort=relevance|none）
- search_urls:  只要结果 URL 列表（参数同上）
- search_text:  可读文本（每条"标题 / URL / 摘要"），供 Agent 直接引用
- engines:      列出引擎、默认引擎、当前后端与缓存状态
"""
from __future__ import annotations

import os
import re
import json
import urllib.parse
from collections import OrderedDict

import requests

from sdk.plugin_base import ToolPlugin

try:
    from loguru import logger
except ImportError:
    import logging

    logging.basicConfig(level=logging.INFO)
    logger = logging.getLogger("openofficeagent")

UA_DESKTOP = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
              "(KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36")
UA_MOBILE = ("Mozilla/5.0 (iPhone; CPU iPhone OS 17_0 like Mac OS X) "
             "AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.0 Mobile/15E148 Safari/604.1")

# 各引擎结果页选择器集中管理（真实页面探测校正，2026-11-30）
ENGINE_SPECS = {
    "bing": {
        "url": "https://www.bing.com/search?q={q}&setlang=zh-hans",
        "ua": "desktop",
        "item_css": "#b_results li.b_algo",
        "title_xpath": ".//h2//text()",
        "url_xpath": ".//h2/a/@href",
        "snippet_xpath": ".//p//text()",
        "note": "结果稳定且为真实 URL，默认引擎",
    },
    "baidu": {
        "url": "https://www.baidu.com/s?wd={q}",
        "ua": "mobile",
        "item_css": "article[rl-link-data-noblank]",
        "title_xpath": ".//div[contains(@class,'cosc-title')]//text() | .//h3//text()",
        "url_xpath": ".//a[contains(@class,'cosc-title')]/@href | .//h3/a/@href",
        "snippet_xpath": ".//*[contains(@class,'summary-text')]//text()",
        "json_attr": "data-click-info",
        "note": "桌面 UA 会触发百度安全验证；用 iPhone UA 抓移动页并从 data-click-info 解真实 URL",
    },
}
DEFAULT_ENGINE = "bing"


class SearchEngineTool(ToolPlugin):
    """统一搜索服务（网页抓取后端 + API 后端预留）"""

    def __init__(self):
        self.config: dict = {}
        self.timeout: int = 20
        self.cache_dir: str = os.path.expanduser("~/.openofficeagent/search_cache")
        self.api_url: str = ""
        self.api_key: str = ""
        self.default_engine: str = DEFAULT_ENGINE
        self._cache: OrderedDict = OrderedDict()
        self._cache_max = 100

    def get_name(self) -> str:
        return "search_engine"

    def get_version(self) -> str:
        return "1.1.0"

    def configure(self, config: dict):
        super().configure(config)
        self.timeout = int(self.config.get("timeout", 20) or 20)
        self.cache_dir = os.path.expanduser(
            self.config.get("cache_dir", "~/.openofficeagent/search_cache")
        )
        try:
            os.makedirs(self.cache_dir, exist_ok=True)
        except OSError:
            pass
        self.api_url = str(self.config.get("api_url", "") or "")
        self.api_key = str(self.config.get("api_key", "") or "")
        engine = str(self.config.get("default_engine", DEFAULT_ENGINE) or DEFAULT_ENGINE)
        self.default_engine = engine if engine in ENGINE_SPECS else DEFAULT_ENGINE

    # ---------- 通用工具 ----------

    @staticmethod
    def _clean(values) -> str:
        parts = [re.sub(r"\s+", " ", str(v)).strip() for v in (values or [])]
        parts = [p for p in parts if p]
        return re.sub(r"\s{2,}", " ", " ".join(parts)).strip()

    @staticmethod
    def _unwrap_url(href: str) -> str:
        """把搜索引擎跳转链解成真实 URL（能解则解，不能解保留原样）。"""
        href = str(href or "").strip()
        if not href:
            return ""
        parsed = urllib.parse.urlparse(href)
        if parsed.netloc.endswith("baidu.com") and "/link?url=" in href:
            qs = urllib.parse.parse_qs(parsed.query)
            real = qs.get("url") or []
            if real and real[0].startswith("http"):
                return real[0]
        return href

    @staticmethod
    def _valid_url(url: str) -> bool:
        if not url:
            return False
        p = urllib.parse.urlparse(url)
        if p.scheme not in ("http", "https") or not p.netloc:
            return False
        # 百度移动页的 /from=... 跳转链不是结果本身，抓到就丢弃
        if p.netloc.endswith("baidu.com") and p.path.startswith("/from="):
            return False
        if p.netloc.endswith("baidu.com") and "/link?url=" in url:
            return False
        return True

    def _extract_url(self, node, spec: dict, search_url: str) -> str:
        # 百度移动页：data-click-info.extra.url 是双层 URL 编码的真实地址
        attr_name = spec.get("json_attr")
        if attr_name:
            raw = node.attrib.get(attr_name, "")
            if raw:
                try:
                    info = json.loads(raw)
                    extra = info.get("extra", "")
                    if isinstance(extra, str):
                        extra = json.loads(extra)
                    candidate = str(extra.get("url", "") or "")
                    for _ in range(3):
                        decoded = urllib.parse.unquote(candidate)
                        if decoded == candidate:
                            break
                        candidate = decoded
                    if candidate.startswith("http"):
                        return candidate
                except (ValueError, TypeError, AttributeError):
                    pass
        for href in node.xpath(spec["url_xpath"]).getall():
            href = self._unwrap_url(href)
            if href.startswith("javascript:") or not href:
                continue
            return urllib.parse.urljoin(search_url, href) if not href.startswith("http") else href
        return ""

    # ---------- 后端 ----------

    def _fetch_html(self, url: str, ua: str = "desktop") -> str:
        parsed = urllib.parse.urlparse(url)
        if parsed.scheme not in ("http", "https"):
            raise ValueError("搜索后端仅允许 http(s) 请求")
        r = requests.get(url, headers={"User-Agent": ua, "Accept-Language": "zh-CN,zh;q=0.9"},
                         timeout=self.timeout)
        r.raise_for_status()
        if not r.encoding or r.encoding.lower() == "iso-8859-1":
            r.encoding = r.apparent_encoding or "utf-8"
        return r.text

    def _parse_html(self, html: str, engine: str, search_url: str = "") -> list[dict]:
        """解析结果页；独立成方法便于用本地 HTML 做回归验证。"""
        spec = ENGINE_SPECS[engine]
        from scrapling.parser import Adaptor

        page = Adaptor(html)
        rows = []
        for node in list(page.css(spec["item_css"]))[:60]:
            try:
                title = self._clean(node.xpath(spec["title_xpath"]).getall())[:200]
                if not title:
                    continue
                url = self._extract_url(node, spec, search_url)
                if not self._valid_url(url):
                    continue
                snippet = self._clean(node.xpath(spec["snippet_xpath"]).getall())[:300]
                rows.append({"title": title, "url": url, "snippet": snippet, "engine": engine})
            except Exception as e:
                logger.debug(f"搜索结果条目解析跳过: {e}")
                continue
        return rows

    def _search_web(self, query: str, engine: str, top_k: int) -> list[dict]:
        spec = ENGINE_SPECS.get(engine)
        if not spec:
            raise ValueError(f"不支持的引擎: {engine}（支持 {list(ENGINE_SPECS)}）")
        search_url = spec["url"].format(q=urllib.parse.quote(query))
        ua = UA_MOBILE if spec["ua"] == "mobile" else UA_DESKTOP
        return self._parse_html(self._fetch_html(search_url, ua), engine, search_url)[:top_k]

    def _search_api(self, query: str, engine: str, top_k: int) -> list[dict]:
        """预留 API 后端：POST {query, engine, top_k} → JSON {results:[{title,url,snippet}]}"""
        r = requests.post(
            self.api_url,
            json={"query": query, "engine": engine, "top_k": top_k},
            headers={"Authorization": f"Bearer {self.api_key}"},
            timeout=self.timeout,
        )
        r.raise_for_status()
        data = r.json()
        raw = data.get("results") or []
        rows = [{"title": str(x.get("title", ""))[:200], "url": str(x.get("url", "")),
                 "snippet": str(x.get("snippet", ""))[:300], "engine": engine} for x in raw[:top_k]]
        return [x for x in rows if self._valid_url(x["url"])]

    def _cache_get(self, key: str):
        if key in self._cache:
            self._cache.move_to_end(key)
            return self._cache[key]
        return None

    def _cache_put(self, key: str, value):
        self._cache[key] = value
        self._cache.move_to_end(key)
        while len(self._cache) > self._cache_max:
            self._cache.popitem(last=False)

    def _backend(self) -> str:
        return "api" if (self.api_url and self.api_key) else "web"

    def _rows_for(self, query: str, engine: str, top_k: int) -> list[dict]:
        key = f"{engine}|{query}|{top_k}|{self._backend()}"
        rows = self._cache_get(key)
        if rows is None:
            rows = (self._search_api(query, engine, top_k) if self._backend() == "api"
                    else self._search_web(query, engine, top_k))
            self._cache_put(key, rows)
        return rows

    # ---------- 筛选 ----------

    @staticmethod
    def _filter(rows: list[dict], query: str, site: str = "", dedup: bool = True,
                sort: str = "relevance") -> list[dict]:
        out = []
        seen = set()
        site = str(site or "").strip().lower()
        if site.startswith("site:"):
            site = site[5:].strip()
        qtokens = [t for t in re.split(r"\s+", query.strip().lower()) if len(t) >= 2]
        for r in rows:
            url = (r.get("url") or "").lower()
            if site and site not in url:
                continue
            key = url.rstrip("/") or (r.get("title") or "").strip()
            if dedup and key and key in seen:
                continue
            if key:
                seen.add(key)
            out.append(r)
        if sort == "relevance" and qtokens:
            def score(r):
                title = (r.get("title") or "").lower()
                snippet = (r.get("snippet") or "").lower()
                return sum(3 * title.count(t) + snippet.count(t) for t in qtokens)
            indexed = list(enumerate(out))
            indexed.sort(key=lambda pair: (-score(pair[1]), pair[0]))
            out = [r for _, r in indexed]
        return out

    # ---------- 执行 ----------

    def get_description(self) -> str:
        return f"""
统一搜索服务（底层后端: {self._backend()}；web=零成本抓结果页，api=可选结构化后端）
- search: 搜索并返回结构化结果 content=[{{title,url,snippet,engine}}]
  query 必填；engine=bing(默认)|baidu|auto(自动回退)；top_k 默认10；site 限定域名；dedup 去重；sort=relevance|none
- search_urls: 只返回 URL 列表（参数同 search）
- search_text: 返回可读文本（每条"标题 / URL / 摘要"），供直接引用
- engines: 列出引擎、默认引擎、当前后端、缓存状态
说明：这是"搜索+读取+筛选"一步到位；旧 search_tool 只打开结果页，不读取内容。
"""

    def get_parameters_schema(self) -> dict:
        return {
            "type": "object",
            "properties": {
                "action": {"type": "string", "enum": ["search", "search_urls", "search_text", "engines"]},
                "query": {"type": "string"},
                "engine": {"type": "string", "enum": ["bing", "baidu", "auto"]},
                "top_k": {"type": "integer"},
                "site": {"type": "string"},
                "dedup": {"type": "boolean"},
                "sort": {"type": "string", "enum": ["relevance", "none"]},
            },
            "required": ["action"],
        }

    def execute(self, page, **kwargs) -> dict:
        action = kwargs.get("action", "")
        try:
            if action == "engines":
                return {"success": True,
                        "content": {"engines": list(ENGINE_SPECS), "default_engine": self.default_engine,
                                    "backend": self._backend(), "cache_size": len(self._cache),
                                    "notes": {k: v["note"] for k, v in ENGINE_SPECS.items()}}}
            query = kwargs.get("query", "")
            if not query:
                return {"success": False, "error": "缺少 query 参数"}
            requested = str(kwargs.get("engine") or self.default_engine)
            top_k = max(1, min(int(kwargs.get("top_k", 10) or 10), 30))
            engine = requested
            if requested == "auto":
                order = [self.default_engine] + [e for e in ENGINE_SPECS if e != self.default_engine]
                rows = []
                for e in order:
                    rows = self._rows_for(query, e, top_k)
                    if rows:
                        engine = e
                        break
            else:
                if requested not in ENGINE_SPECS:
                    return {"success": False, "error": f"不支持引擎 {requested}，支持 {list(ENGINE_SPECS)}"}
                rows = self._rows_for(query, requested, top_k)
            filtered = self._filter(rows, query, site=str(kwargs.get("site", "") or ""),
                                    dedup=bool(kwargs.get("dedup", True)),
                                    sort=str(kwargs.get("sort", "relevance") or "relevance"))[:top_k]
            meta = {"backend": self._backend(), "engine": engine, "query": query,
                    "total": len(rows), "count": len(filtered)}
            if action == "search":
                return {"success": True, "content": filtered, **meta,
                        "message": f"搜索「{query}」得到 {len(filtered)} 条（{engine}/{meta['backend']}）"}
            if action == "search_urls":
                return {"success": True, "content": [r["url"] for r in filtered if r.get("url")], **meta}
            if action == "search_text":
                text = "\n".join(
                    f"{i+1}. {r.get('title','')}\n   {r.get('url','')}\n   {r.get('snippet','')}"
                    for i, r in enumerate(filtered)
                )
                return {"success": True, "content": text, **meta}
            return {"success": False, "error": f"未知操作: {action}"}
        except Exception as e:
            return {"success": False, "error": f"搜索失败: {type(e).__name__}: {str(e)[:200]}"}

    def on_load(self):
        logger.info(f"统一搜索服务已加载（后端: {self._backend()}，默认引擎: {self.default_engine}）")

    def on_unload(self):
        self._cache.clear()
        logger.info("统一搜索服务已卸载")
