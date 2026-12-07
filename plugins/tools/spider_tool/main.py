"""
精准网页抓取插件 spider_tool - 整合开源 Scrapling（BSD-3-Clause, github.com/D4Vinci/Scrapling）

定位（与 crawler_tool 区分）：
- crawler_tool = 批量抓固定字段（标题/正文/链接），广撒网
- spider_tool   = 按用户"指定网页 + 指定内容"精准抓取：CSS / XPath / 文本 / 正则选择器，
                  支持字段模板一次抓多项、列表页逐项抓取、多规则批量、结果落盘。

来源项目（不重复造轮子）：
- Scrapling 解析器 Adaptor（css/xpath/attrib/regex，性能远超 BS4），BSD-3-Clause
- requests 负责 HTTP 抓取（已有依赖），无需下载浏览器或模型

动作：
- fetch:        抓单个 URL 并按选择器提取（url, css/xpath/text/regex, attr, first, max_items）
- fields:       字段模板一次抓取（url, base_css, fields={name:{selector,type,attr}}）
- list:         列表页逐项抓取（url, item_css, fields, limit, follow_href 可选逐条抓详情）
- multi:        多 URL × 规则批量抓取（items=[{url, ...}]）
- save:         把上次内容保存到 JSON/CSV（content 或 path）
- links:        按选择器抓链接（url, css/xpath, attr=href）

强容错：网络失败/选择器无命中/单条异常都如实返回，不伪造成功；不写明文凭据。
"""
from __future__ import annotations

import os
import re
import json
import csv
import datetime
from urllib.parse import urljoin

import requests

from sdk.plugin_base import ToolPlugin

try:
    from loguru import logger
except ImportError:
    import logging

    logging.basicConfig(level=logging.INFO)
    logger = logging.getLogger("openofficeagent")

# HTTP User-Agent 必须是 ASCII：requests/http.client 用 latin-1 编码请求头，
# 中文 UA 会在真实抓取时抛 UnicodeEncodeError（场景5已实测）。
DEFAULT_UA = "OOA-Spider/1.0 (+scrapling)"
_SENSITIVE = ("password", "passwd", "token", "api_key", "secret")


class SpiderTool(ToolPlugin):
    """精准网页抓取工具（Scrapling 解析器 + requests）"""

    def __init__(self):
        self.config: dict = {}
        self.save_dir: str = os.path.expanduser("~/OOAWorkspace/spider")
        self._last_content = None

    def get_name(self) -> str:
        return "spider_tool"

    def get_version(self) -> str:
        return "1.0.0"

    def configure(self, config: dict):
        super().configure(config)
        self.save_dir = os.path.expanduser(
            self.config.get("save_dir", "~/OOAWorkspace/spider")
        )
        os.makedirs(self.save_dir, exist_ok=True)

    # ---------- 抓取与解析 ----------

    def _fetch_html(self, url: str, timeout: int = 20, headers: dict | None = None) -> str:
        if not url or not isinstance(url, str):
            raise ValueError("缺少合法 url")
        low = url.lower()
        if any(low.startswith(p) for p in ("javascript:", "data:", "vbscript:", "file:")):
            raise ValueError(f"危险协议禁止抓取: {url[:40]}")
        h = {"User-Agent": DEFAULT_UA}
        if isinstance(headers, dict):
            for k, v in headers.items():
                kl = str(k).lower()
                if any(s in kl for s in _SENSITIVE):
                    continue  # 不接收疑似凭据头
                h[str(k)] = str(v)
        resp = requests.get(url, headers=h, timeout=timeout)
        resp.raise_for_status()
        if not resp.encoding or resp.encoding.lower() == "iso-8859-1":
            resp.encoding = resp.apparent_encoding or "utf-8"
        return resp.text

    def _adaptor(self, html: str):
        """按需导入 Scrapling 解析器（基础包即可，无需 fetchers/浏览器）"""
        from scrapling.parser import Adaptor
        return Adaptor(html)

    def _select(self, page, *, css=None, xpath=None, text=None, regex=None,
                attr=None, first=False, max_items=50) -> list[str]:
        """统一选择器分派：返回字符串列表。Scrapling 的 css/xpath 支持 ::text / ::attr(x) 伪元素。"""
        out: list[str] = []
        if attr and not css:
            # 取当前节点自身属性（fields 模板里 selector 为空、只要 attr 的场景）
            out = list(page.css(f"::attr({attr})").getall())
        elif css:
            query = css
            if attr:
                query = f"{css}::attr({attr})"
            elif not any(p in css for p in ("::text", "::attr")):
                query = f"{css}::text"
            out = list(page.css(query).getall())
        elif xpath:
            out = list(page.xpath(xpath).getall())
        elif text:
            found = page.css("::text").getall()
            out = [t for t in found if str(text) in str(t)]
            if not out:
                out = [str(text)] if str(text) in page.html else []
        elif regex:
            found = page.css("::text").getall()
            pat = re.compile(str(regex))
            for t in found:
                out.extend(pat.findall(str(t)))
        else:
            out = [page.css("::text").get()]
        out = [str(x).strip() for x in out if x is not None and str(x).strip()]
        if first:
            return out[:1]
        return out[:max(1, min(int(max_items), 500))]

    def _fetch_and_select(self, url: str, **sel) -> dict:
        # headers/timeout 是抓取参数，不能透传给 _select（会 TypeError）
        timeout = sel.pop("timeout", 20)
        headers = sel.pop("headers", None)
        html = self._fetch_html(url, timeout=int(timeout or 20), headers=headers)
        page = self._adaptor(html)
        values = self._select(page, **sel)
        return {
            "url": url,
            "count": len(values),
            "content": values,
            "title": (page.css("title::text").get() or "").strip(),
        }

    def _parse_fields(self, page, fields: dict) -> dict:
        """字段模板：{name: {selector, type: css|xpath|text|regex, attr, first}}"""
        if not isinstance(fields, dict) or not fields:
            raise ValueError("fields 必须是非空对象")
        result = {}
        for name, spec in fields.items():
            if not isinstance(spec, dict):
                spec = {"selector": str(spec)}
            selector = spec.get("selector") or spec.get("css") or spec.get("xpath") or ""
            typ = str(spec.get("type", "css")).lower()
            attr = spec.get("attr")
            kw = {"attr": attr, "first": bool(spec.get("first", True)), "max_items": 50}
            if typ == "xpath":
                kw["xpath"] = selector
            elif typ == "text":
                kw["text"] = selector
            elif typ == "regex":
                kw["regex"] = selector
            else:
                kw["css"] = selector
            vals = self._select(page, **kw)
            result[str(name)] = vals[0] if (spec.get("first", True) and vals) else vals
        return result

    # ---------- 执行 ----------

    def get_description(self) -> str:
        return f"""
精准网页抓取工具（整合开源 Scrapling 解析器 BSD-3 + requests，结果目录 {self.save_dir}）
按"指定网页 + 指定内容"抓取，支持 CSS / XPath / 文本 / 正则选择器：
- fetch: 抓单页按选择器提取（url 必填；css/xpath/text/regex 四选一；attr 可选取属性；first 只取首个；max_items）
- fields: 字段模板一次抓多项（url, fields={{字段名: {{selector, type: css|xpath|text|regex, attr, first}}}}, base_css 可选限定容器）
- list: 列表页逐项抓取（url, item_css, fields, limit；follow_href 可逐条抓详情页）
- multi: 多 URL 批量（items=[{{url, css/xpath/...}}]）
- links: 按选择器抓链接（url, css/xpath, attr=href）
- save: 保存上次抓取结果（format=json|csv, name 可选）
说明：静态页用 requests 直抓；JS 渲染页请先用 browser_kit 取 HTML 再交给本工具解析。
"""

    def get_parameters_schema(self) -> dict:
        return {
            "type": "object",
            "properties": {
                "action": {"type": "string",
                           "description": "操作: fetch, fields, list, multi, links, save",
                           "enum": ["fetch", "fields", "list", "multi", "links", "save"]},
                "url": {"type": "string"},
                "urls": {"type": "array"},
                "css": {"type": "string"},
                "xpath": {"type": "string"},
                "text": {"type": "string"},
                "regex": {"type": "string"},
                "attr": {"type": "string"},
                "fields": {"type": "object"},
                "base_css": {"type": "string"},
                "item_css": {"type": "string"},
                "limit": {"type": "integer"},
                "follow_href": {"type": "boolean"},
                "first": {"type": "boolean"},
                "max_items": {"type": "integer"},
                "items": {"type": "array"},
                "format": {"type": "string"},
                "name": {"type": "string"},
            },
            "required": ["action"],
        }

    def execute(self, page, **kwargs) -> dict:
        action = kwargs.get("action", "")
        try:
            if action == "fetch":
                url = kwargs.get("url", "")
                if not url:
                    return {"success": False, "error": "缺少 url 参数"}
                r = self._fetch_and_select(url, **self._sel_kwargs(kwargs))
                self._last_content = r
                return {"success": True, **r,
                        "message": f"抓取完成，命中 {r['count']} 项"}
            if action == "fields":
                url = kwargs.get("url", "")
                if not url:
                    return {"success": False, "error": "缺少 url 参数"}
                html = self._fetch_html(url, headers=kwargs.get("headers"))
                root = self._adaptor(html)
                nodes = root.css(kwargs["base_css"]) if kwargs.get("base_css") else [root]
                rows = [self._parse_fields(n, kwargs.get("fields", {})) for n in nodes[:200]]
                r = {"url": url, "count": len(rows), "content": rows}
                self._last_content = r
                return {"success": True, **r,
                        "message": f"字段模板抓取完成，{len(rows)} 条"}
            if action == "list":
                return self._list_action(kwargs)
            if action == "multi":
                return self._multi_action(kwargs)
            if action == "links":
                return self._links_action(kwargs)
            if action == "save":
                return self._save_action(kwargs)
            return {"success": False, "error": f"未知操作: {action}"}
        except Exception as e:
            return {"success": False, "error": f"抓取失败: {type(e).__name__}: {str(e)[:200]}"}

    @staticmethod
    def _sel_kwargs(kwargs) -> dict:
        return {k: kwargs.get(k) for k in ("css", "xpath", "text", "regex", "attr")
                if kwargs.get(k) is not None} | {
            "first": bool(kwargs.get("first", False)),
            "max_items": int(kwargs.get("max_items", 50) or 50),
            "timeout": int(kwargs.get("timeout", 20) or 20),
            "headers": kwargs.get("headers"),
        }

    def _list_action(self, kwargs) -> dict:
        url = kwargs.get("url", "")
        item_css = kwargs.get("item_css", "")
        if not url or not item_css:
            return {"success": False, "error": "缺少 url 或 item_css 参数"}
        html = self._fetch_html(url, headers=kwargs.get("headers"))
        page = self._adaptor(html)
        items = list(page.css(item_css))[:max(1, min(int(kwargs.get("limit", 20) or 20), 200))]
        fields = kwargs.get("fields") or {"text": {"selector": "::text", "type": "css"}}
        rows = []
        for node in items:
            row = self._parse_fields(node, fields)
            href = node.css("a::attr(href)").get()
            if kwargs.get("follow_href") and href:
                detail_url = urljoin(url, href)
                try:
                    dhtml = self._fetch_html(detail_url)
                    row["_detail"] = self._parse_fields(self._adaptor(dhtml), fields)
                    row["_detail_url"] = detail_url
                except Exception as e:
                    row["_detail_error"] = str(e)[:120]
            rows.append(row)
        r = {"url": url, "count": len(rows), "content": rows}
        self._last_content = r
        return {"success": True, **r, "message": f"列表抓取完成，{len(rows)} 条"}

    def _multi_action(self, kwargs) -> dict:
        items = kwargs.get("items") or []
        if not isinstance(items, list) or not items:
            return {"success": False, "error": "items 必须是非空数组"}
        results = []
        for it in items[:50]:
            if not isinstance(it, dict) or not it.get("url"):
                results.append({"error": "缺少 url", "item": it})
                continue
            try:
                sub = dict(it)
                sub["action"] = "fetch"
                results.append(self._fetch_and_select(sub.pop("url"), **self._sel_kwargs(sub)))
            except Exception as e:
                results.append({"url": it.get("url"), "error": f"{type(e).__name__}: {str(e)[:120]}"})
        ok = sum(1 for r in results if "error" not in r)
        r = {"count": len(results), "ok": ok, "content": results}
        self._last_content = r
        return {"success": True, **r, "message": f"批量抓取 {ok}/{len(results)} 成功"}

    def _links_action(self, kwargs) -> dict:
        url = kwargs.get("url", "")
        if not url:
            return {"success": False, "error": "缺少 url 参数"}
        html = self._fetch_html(url, headers=kwargs.get("headers"))
        page = self._adaptor(html)
        sel = self._sel_kwargs(kwargs)
        sel["attr"] = kwargs.get("attr") or "href"
        if kwargs.get("xpath") and not kwargs.get("css"):
            vals = self._select(page, xpath=kwargs["xpath"], max_items=int(kwargs.get("limit", 50) or 50))
        else:
            vals = self._select(page, css=kwargs.get("css") or "a", attr=sel["attr"],
                                max_items=int(kwargs.get("limit", 50) or 50))
        links = [urljoin(url, v) for v in vals]
        r = {"url": url, "count": len(links), "content": links}
        self._last_content = r
        return {"success": True, **r}

    def _save_action(self, kwargs) -> dict:
        if self._last_content is None:
            return {"success": False, "error": "没有可保存的抓取结果（先执行 fetch/fields/list/multi/links）"}
        fmt = str(kwargs.get("format", "json")).lower()
        ts = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
        name = re.sub(r"[^0-9A-Za-z_-]", "_", str(kwargs.get("name", "spider")))[:40]
        if fmt == "csv":
            path = os.path.join(self.save_dir, f"{name}_{ts}.csv")
            rows = self._last_content.get("content") or []
            if not rows or not isinstance(rows[0], dict):
                return {"success": False, "error": "CSV 需要字典列表结果（fields/list）"}
            with open(path, "w", encoding="utf-8-sig", newline="") as f:
                w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
                w.writeheader()
                for row in rows:
                    w.writerow({k: (json.dumps(v, ensure_ascii=False) if isinstance(v, (list, dict)) else v)
                                for k, v in row.items()})
        else:
            path = os.path.join(self.save_dir, f"{name}_{ts}.json")
            with open(path, "w", encoding="utf-8") as f:
                json.dump(self._last_content, f, ensure_ascii=False, indent=2)
        return {"success": True, "path": path, "format": fmt,
                "message": f"结果已保存 -> {path}"}

    def on_load(self):
        logger.info("精准抓取工具已加载（Scrapling 解析器 + requests）")

    def on_unload(self):
        self._last_content = None
        logger.info("精准抓取工具已卸载")
