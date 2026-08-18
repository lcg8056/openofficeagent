"""
文档生成工具插件 - 由 python-docx / fpdf2 开源库组装
- word: 生成 Word 文档（参数: path, title, paragraphs 列表, headings 可选）
- pdf: 生成 PDF 文档（参数: path, title, paragraphs 列表）
"""

import os

from sdk.plugin_base import ToolPlugin

try:
    from loguru import logger
except ImportError:
    import logging

    logging.basicConfig(level=logging.INFO)
    logger = logging.getLogger("agentbrowser")


class DocTool(ToolPlugin):
    """文档生成工具（python-docx + fpdf2 组装）"""

    def __init__(self):
        self.config: dict = {}
        self.save_dir: str = os.path.expanduser("~/AgentBrowserWorkspace/docs")

    def get_name(self) -> str:
        return "doc_tool"

    def get_version(self) -> str:
        return "1.0.0"

    def configure(self, config: dict):
        super().configure(config)
        self.save_dir = os.path.expanduser(
            self.config.get("save_dir", "~/AgentBrowserWorkspace/docs")
        )
        os.makedirs(self.save_dir, exist_ok=True)

    def get_description(self) -> str:
        return f"""
文档生成工具（python-docx + fpdf2 开源组装，保存目录: {self.save_dir}）
- word: 生成 Word .docx（参数: filename, title, paragraphs 列表, headings 列表可选）
- pdf: 生成 PDF（参数: filename, title, paragraphs 列表）
"""

    def get_parameters_schema(self) -> dict:
        return {
            "type": "object",
            "properties": {
                "action": {
                    "type": "string",
                    "description": "操作: word, pdf",
                    "enum": ["word", "pdf"],
                },
                "filename": {"type": "string", "description": "输出文件名"},
                "title": {"type": "string", "description": "文档标题"},
                "paragraphs": {"type": "array", "description": "段落文本列表"},
                "headings": {"type": "array", "description": "小标题列表（可选，与段落交替）"},
            },
            "required": ["action", "filename", "paragraphs"],
        }

    def _out_path(self, filename: str, ext: str) -> str:
        if not filename.endswith(ext):
            filename += ext
        return filename if os.path.isabs(filename) else os.path.join(self.save_dir, filename)

    def execute(self, page, **kwargs) -> dict:
        action = kwargs.get("action", "")
        filename = kwargs.get("filename", "document")
        title = kwargs.get("title", "")
        paragraphs = kwargs.get("paragraphs") or []
        headings = kwargs.get("headings") or []
        try:
            if action == "word":
                return self._word(filename, title, paragraphs, headings)
            elif action == "pdf":
                return self._pdf(filename, title, paragraphs)
            return {"success": False, "error": f"未知操作: {action}"}
        except Exception as e:
            return {"success": False, "error": f"文档生成失败: {e}"}

    def _word(self, filename, title, paragraphs, headings) -> dict:
        from docx import Document

        path = self._out_path(filename, ".docx")
        os.makedirs(os.path.dirname(path), exist_ok=True)
        doc = Document()
        if title:
            doc.add_heading(title, level=0)
        if headings:
            for i, h in enumerate(headings):
                doc.add_heading(h, level=1)
                if i < len(paragraphs):
                    doc.add_paragraph(paragraphs[i])
        else:
            for p in paragraphs:
                doc.add_paragraph(p)
        doc.save(path)
        return {"success": True, "message": f"Word 文档已生成 -> {path}", "path": path}

    @staticmethod
    def _find_cjk_font() -> str:
        """查找系统中文字体（fpdf2 默认字体不支持中文）"""
        candidates = [
            r"C:\Windows\Fonts\simhei.ttf",     # Windows 黑体
            r"C:\Windows\Fonts\msyh.ttc",       # Windows 微软雅黑
            r"C:\Windows\Fonts\simsun.ttc",     # Windows 宋体
            "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc",
            "/usr/share/fonts/truetype/wqy/wqy-microhei.ttc",
        ]
        for c in candidates:
            if os.path.exists(c):
                return c
        return ""

    def _pdf(self, filename, title, paragraphs) -> dict:
        from fpdf import FPDF

        path = self._out_path(filename, ".pdf")
        os.makedirs(os.path.dirname(path), exist_ok=True)
        pdf = FPDF()
        pdf.add_page()
        # 使用中文字体（如有），否则退回 helvetica
        font_path = self._find_cjk_font()
        use_cjk = bool(font_path)
        if use_cjk:
            pdf.add_font("cjk", "", font_path)
            pdf.add_font("cjk", "B", font_path)  # 标题粗体样式
        if title:
            pdf.set_font("cjk" if use_cjk else "helvetica", "B", 18)
            pdf.multi_cell(0, 10, title)
            pdf.ln(5)
        pdf.set_font("cjk" if use_cjk else "helvetica", "", 12)
        for p in paragraphs:
            pdf.multi_cell(0, 8, str(p))
            pdf.ln(2)
        pdf.output(path)
        return {
            "success": True,
            "message": f"PDF 已生成 -> {path}（中文字体: {'是' if use_cjk else '否'}）",
            "path": path,
        }

    def on_load(self):
        logger.info("文档工具已加载（python-docx + fpdf2 开源组装）")

    def on_unload(self):
        logger.info("文档工具已卸载")
