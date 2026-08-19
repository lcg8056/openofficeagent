"""
内容提取工具插件 - 由开源库组装而成
- trafilatura: 网页正文/元数据提取（去除导航、广告等噪音）
- readability-lxml: Mozilla Readability 算法提取正文
- markdownify: HTML 转 Markdown

相比原生 innerText 提取，能拿到干净的正文与结构化 Markdown。
"""

import traceback

from sdk.plugin_base import ToolPlugin

try:
    from loguru import logger
except ImportError:
    import logging

    logging.basicConfig(level=logging.INFO)
    logger = logging.getLogger("openofficeagent")


class ContentTool(ToolPlugin):
    """高质量内容提取工具（开源组装）"""

    def get_name(self) -> str:
        return "content_tool"

    def get_version(self) -> str:
        return "1.0.0"

    def get_description(self) -> str:
        return """
高质量网页内容提取工具（基于 trafilatura / readability / markdownify 开源库）
- extract: 提取当前页面正文（去除导航/广告），参数: max_len 可选（默认 5000）
- markdown: 把当前页面正文转成 Markdown
- readability: 用 Mozilla Readability 算法提取正文
- metadata: 提取页面元数据（标题/作者/日期/描述）
"""

    def get_parameters_schema(self) -> dict:
        return {
            "type": "object",
            "properties": {
                "action": {
                    "type": "string",
                    "description": "操作: extract, markdown, readability, metadata",
                    "enum": ["extract", "markdown", "readability", "metadata"],
                },
                "max_len": {"type": "integer", "description": "返回内容最大长度（默认 5000）"},
            },
            "required": ["action"],
        }

    # ---------- 执行 ----------

    def execute(self, page, **kwargs) -> dict:
        action = kwargs.get("action", "extract")
        max_len = int(kwargs.get("max_len", 5000) or 5000)
        try:
            html = page.execute_js("document.documentElement.outerHTML") or ""
            url = page.get_current_url()
            if not html:
                return {"success": False, "error": "无法获取页面 HTML"}

            if action == "extract":
                return self._extract(html, url, max_len)
            elif action == "markdown":
                return self._markdown(html, url, max_len)
            elif action == "readability":
                return self._readability(html, url, max_len)
            elif action == "metadata":
                return self._metadata(html, url)
            return {"success": False, "error": f"未知操作: {action}"}
        except Exception as e:
            logger.error(f"内容提取失败: {e}\n{traceback.format_exc()}")
            return {"success": False, "error": f"内容提取失败: {e}"}

    # ---------- 开源库封装 ----------

    def _extract(self, html: str, url: str, max_len: int) -> dict:
        """trafilatura 提取正文"""
        import trafilatura

        text = trafilatura.extract(
            html, url=url, include_comments=False, include_tables=True,
            favor_precision=True,
        )
        text = (text or "").strip()
        if not text:
            # 降级：readability
            return self._readability(html, url, max_len)
        return {
            "success": True,
            "engine": "trafilatura",
            "content": text[:max_len],
            "length": len(text),
        }

    def _markdown(self, html: str, url: str, max_len: int) -> dict:
        """trafilatura 提取正文后转 Markdown"""
        import trafilatura

        md = trafilatura.extract(
            html, url=url, output_format="markdown",
            include_comments=False, include_tables=True,
        )
        md = (md or "").strip()
        if not md:
            # 降级：readability + markdownify
            import readability.readability as rd
            from markdownify import markdownify as mdify

            doc = rd.Document(html, url=url)
            md = mdify(doc.summary(html_partial=True)) or ""
            md = md.strip()
            engine = "readability+markdownify"
        else:
            engine = "trafilatura"
        return {
            "success": True,
            "engine": engine,
            "content": md[:max_len],
            "length": len(md),
        }

    def _readability(self, html: str, url: str, max_len: int) -> dict:
        """Mozilla Readability 提取正文"""
        from readability.readability import Document

        doc = Document(html, url=url)
        summary = doc.summary()
        # 提取纯文本
        from html.parser import HTMLParser

        class TextParser(HTMLParser):
            def __init__(self):
                super().__init__()
                self.parts = []

            def handle_data(self, data):
                self.parts.append(data)

        parser = TextParser()
        parser.feed(summary)
        text = " ".join(p.strip() for p in parser.parts if p.strip())
        return {
            "success": True,
            "engine": "readability",
            "title": doc.title() or "",
            "content": text[:max_len],
            "length": len(text),
        }

    def _metadata(self, html: str, url: str) -> dict:
        """trafilatura 元数据提取（兼容不同版本签名）"""
        import trafilatura

        try:
            meta = trafilatura.extract_metadata(html, url=url)
        except TypeError:
            try:
                meta = trafilatura.extract_metadata(html, default_url=url)
            except TypeError:
                meta = trafilatura.extract_metadata(html)
        if meta is None:
            return {"success": True, "content": {"url": url}}
        return {
            "success": True,
            "content": {
                "title": getattr(meta, "title", "") or "",
                "author": getattr(meta, "author", "") or "",
                "date": getattr(meta, "date", "") or "",
                "description": (getattr(meta, "description", "") or "")[:500],
                "language": getattr(meta, "language", "") or "",
                "url": url,
            },
        }

    def on_load(self):
        # 启动时验证开源库可用
        try:
            import trafilatura  # noqa: F401

            logger.info("内容提取工具已加载（trafilatura + readability + markdownify）")
        except ImportError:
            logger.warning("内容提取工具加载失败：缺少 trafilatura，请 pip install trafilatura")

    def on_unload(self):
        logger.info("内容提取工具已卸载")
