"""
PDF 解析工具插件 - 由 pypdf / pdfplumber 开源库组装
- info: PDF 基本信息（页数/元数据）
- extract: 提取全部文本
- search: 搜索关键字所在页
- tables: 提取表格（pdfplumber，可选）
"""

import os

from sdk.plugin_base import ToolPlugin

try:
    from loguru import logger
except ImportError:
    import logging

    logging.basicConfig(level=logging.INFO)
    logger = logging.getLogger("openofficeagent")


class PdfTool(ToolPlugin):
    """PDF 解析工具"""

    def get_name(self) -> str:
        return "pdf_tool"

    def get_version(self) -> str:
        return "1.0.0"

    def get_description(self) -> str:
        return """
PDF 解析工具（pypdf / pdfplumber 开源库组装）
- info: 获取 PDF 基本信息（参数: path）
- extract: 提取 PDF 全部文本（参数: path, page 可选指定页）
- search: 搜索关键字并返回所在页（参数: path, keyword）
- tables: 提取 PDF 表格（参数: path, page）
"""

    def get_parameters_schema(self) -> dict:
        return {
            "type": "object",
            "properties": {
                "action": {
                    "type": "string",
                    "description": "操作: info, extract, search, tables",
                    "enum": ["info", "extract", "search", "tables"],
                },
                "path": {"type": "string", "description": "PDF 文件路径"},
                "page": {"type": "integer", "description": "页码（从 0 开始，可选）"},
                "keyword": {"type": "string", "description": "搜索关键字"},
            },
            "required": ["action", "path"],
        }

    def execute(self, page, **kwargs) -> dict:
        action = kwargs.get("action", "")
        path = os.path.abspath(os.path.expanduser(kwargs.get("path", "")))
        if not os.path.exists(path):
            return {"success": False, "error": f"文件不存在: {path}"}
        try:
            if action == "info":
                return self._info(path)
            elif action == "extract":
                return self._extract(path, kwargs.get("page"))
            elif action == "search":
                return self._search(path, kwargs.get("keyword", ""))
            elif action == "tables":
                return self._tables(path, kwargs.get("page"))
            return {"success": False, "error": f"未知操作: {action}"}
        except Exception as e:
            return {"success": False, "error": f"PDF 解析失败: {e}"}

    def _info(self, path: str) -> dict:
        from pypdf import PdfReader

        reader = PdfReader(path)
        meta = reader.metadata
        return {
            "success": True,
            "content": {
                "pages": len(reader.pages),
                "title": getattr(meta, "title", None) or "",
                "author": getattr(meta, "author", None) or "",
                "creator": getattr(meta, "creator", None) or "",
                "path": path,
            },
        }

    def _extract(self, path: str, page_num=None) -> dict:
        from pypdf import PdfReader

        reader = PdfReader(path)
        if page_num is not None:
            text = reader.pages[int(page_num)].extract_text() or ""
            return {"success": True, "content": text, "page": int(page_num)}
        texts = []
        for i, p in enumerate(reader.pages):
            texts.append(f"--- 第 {i} 页 ---\n{(p.extract_text() or '')}")
        return {"success": True, "content": "\n".join(texts), "pages": len(reader.pages)}

    def _search(self, path: str, keyword: str) -> dict:
        from pypdf import PdfReader

        if not keyword:
            return {"success": False, "error": "缺少 keyword 参数"}
        reader = PdfReader(path)
        hits = []
        for i, p in enumerate(reader.pages):
            text = p.extract_text() or ""
            if keyword.lower() in text.lower():
                idx = text.lower().find(keyword.lower())
                snippet = text[max(0, idx - 60): idx + len(keyword) + 60].replace("\n", " ")
                hits.append({"page": i, "snippet": snippet})
        return {"success": True, "content": hits, "count": len(hits)}

    def _tables(self, path: str, page_num=None) -> dict:
        import pdfplumber

        with pdfplumber.open(path) as pdf:
            pages = [pdf.pages[int(page_num)]] if page_num is not None else pdf.pages
            tables = []
            for i, p in enumerate(pages):
                for t in p.extract_tables() or []:
                    tables.append({"page": i, "rows": t})
            return {"success": True, "content": tables, "count": len(tables)}

    def on_load(self):
        logger.info("PDF 工具已加载（pypdf + pdfplumber 开源组装）")

    def on_unload(self):
        logger.info("PDF 工具已卸载")
