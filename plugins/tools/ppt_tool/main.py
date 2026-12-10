# -*- coding: utf-8 -*-
"""PPT 生成工具插件（python-pptx 开源组装，2026-12-10）。

- create: 由 slides=[{title, bullets, layout?}] 按本地模板生成本地 .pptx
- read:   只读回读已有 .pptx 的每页文字
- list_templates: 列出本地自制模板

🔴 边界：不联网、不起子进程、不发送、不覆盖已存在文件（除非显式 overwrite）；
模板只从插件目录 templates/*.json 读取，禁止路径穿越；条数与字数有上限；
失败如实返回 success=False，不谎报生成成功。
模板均为 OOA 自制（MIT，无第三方图片/字体素材），可离线使用与自行扩充。
"""
from __future__ import annotations

import json
import os
import re
from pathlib import Path

from sdk.plugin_base import ToolPlugin

try:
    from loguru import logger
except ImportError:
    import logging

    logging.basicConfig(level=logging.INFO)
    logger = logging.getLogger("openofficeagent")

MAX_SLIDES = 60
MAX_BULLETS = 12
MAX_TITLE = 120
MAX_BULLET = 400
DEFAULT_TEMPLATE = "business_blue"
TEMPLATES_DIR = Path(__file__).resolve().parent / "templates"
LAYOUTS = frozenset(("cover", "section", "content", "quote", "ending"))
HEX_RE = re.compile(r"^[0-9A-Fa-f]{6}$")
PALETTE_KEYS = ("bg", "primary", "accent", "text", "muted", "on_primary")


class PPTTool(ToolPlugin):
    """本地模板驱动的 PPT 生成/只读回读工具。"""

    def __init__(self):
        self.config: dict = {}
        self.save_dir: str = os.path.expanduser("~/OOAWorkspace/ppt")

    def get_name(self) -> str:
        return "ppt_tool"

    def get_version(self) -> str:
        return "1.1.0"

    def get_type(self) -> str:
        return "tool"

    def configure(self, config: dict):
        super().configure(config)
        self.save_dir = os.path.expanduser(
            str(self.config.get("save_dir") or "~/OOAWorkspace/ppt"))

    def get_description(self) -> str:
        return (
            f"PPT 生成工具（python-pptx + 本地自制模板，保存目录: {self.save_dir}）；"
            "list_templates 列出模板；create 生成 .pptx"
            "（参数 filename, template 可选, title/subtitle 可选, "
            "slides=[{title,bullets,layout?}]，layout 支持 cover/section/content/quote/ending）；"
            "read 只读回读每页文字。模板离线自制、无第三方素材，不联网、不发送、默认不覆盖。"
        )

    def get_parameters_schema(self) -> dict:
        return {
            "type": "object",
            "properties": {
                "action": {"type": "string", "enum": ["create", "read", "list_templates"]},
                "filename": {"type": "string", "description": "输出/读取的文件名"},
                "template": {"type": "string",
                             "description": "模板 id，默认 business_blue；用 list_templates 查看"},
                "title": {"type": "string", "description": "封面标题（可选）"},
                "subtitle": {"type": "string", "description": "封面/章节副标题（可选）"},
                "slides": {
                    "type": "array",
                    "description": "页面列表，每项 {title, bullets:[...], layout?: cover/section/content/quote/ending}",
                },
                "overwrite": {"type": "boolean", "description": "显式允许覆盖，默认 false"},
            },
            "required": ["action"],
        }

    # ---------- 模板 ----------
    def _templates(self) -> list[dict]:
        out: list[dict] = []
        for path in sorted(TEMPLATES_DIR.glob("*.json")):
            try:
                data = json.loads(path.read_text(encoding="utf-8"))
            except Exception:
                continue
            if not isinstance(data, dict):
                continue
            palette = data.get("palette") or {}
            if not isinstance(palette, dict) or any(
                    not HEX_RE.fullmatch(str(palette.get(k) or "")) for k in PALETTE_KEYS):
                continue
            if not str(data.get("id") or "") or not str(data.get("name") or ""):
                continue
            out.append({
                "id": str(data["id"]),
                "name": str(data["name"]),
                "description": str(data.get("description") or "")[:200],
                "license": str(data.get("license") or "")[:200],
                "font": str(data.get("font") or "Microsoft YaHei")[:60],
                "palette": {k: str(palette[k]) for k in PALETTE_KEYS},
                "cover_layout": str(data.get("cover_layout") or "band"),
                "content_layout": str(data.get("content_layout") or "classic"),
            })
        return out

    def _template(self, template_id: str) -> dict:
        wanted = str(template_id or DEFAULT_TEMPLATE).strip() or DEFAULT_TEMPLATE
        for item in self._templates():
            if item["id"] == wanted:
                return item
        available = ", ".join(t["id"] for t in self._templates())
        raise ValueError(f"未知模板：{wanted}；可用：{available}")

    def _list_templates(self) -> dict:
        items = self._templates()
        if not items:
            return {"success": False, "error": "未找到可用模板"}
        return {
            "success": True,
            "count": len(items),
            "default": DEFAULT_TEMPLATE,
            "templates": [{k: t[k] for k in ("id", "name", "description", "license",
                                             "cover_layout", "content_layout")}
                          for t in items],
        }

    # ---------- 绘图原语 ----------
    @staticmethod
    def _rgb(value: str):
        from pptx.dml.color import RGBColor

        return RGBColor.from_string(str(value).lstrip("#").upper())

    @staticmethod
    def _rect(slide, kind, x, y, w, h, fill: str, line: str = ""):
        from pptx.util import Inches

        shape = slide.shapes.add_shape(kind, Inches(x), Inches(y), Inches(w), Inches(h))
        shape.fill.solid()
        shape.fill.fore_color.rgb = PPTTool._rgb(fill)
        if line:
            shape.line.color.rgb = PPTTool._rgb(line)
            shape.line.width = Inches(0.015)
        else:
            shape.line.fill.background()
        return shape

    @staticmethod
    def _text(slide, x, y, w, h, text, size, color, font,
              bold=False, align=None, anchor=None):
        from pptx.enum.text import MSO_ANCHOR, PP_ALIGN
        from pptx.util import Inches, Pt

        box = slide.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(h))
        frame = box.text_frame
        frame.clear()
        frame.word_wrap = True
        frame.vertical_anchor = anchor or MSO_ANCHOR.MIDDLE
        para = frame.paragraphs[0]
        if align is not None:
            para.alignment = align
        run = para.add_run()
        run.text = str(text)[:1000]
        run.font.name = font
        run.font.size = Pt(size)
        run.font.bold = bold
        run.font.color.rgb = PPTTool._rgb(color)
        return box

    @staticmethod
    def _bg(slide, color: str) -> None:
        slide.background.fill.solid()
        slide.background.fill.fore_color.rgb = PPTTool._rgb(color)

    # ---------- 版式 ----------
    def _cover(self, slide, tpl: dict, title: str, subtitle: str, index: int) -> None:
        from pptx.enum.shapes import MSO_SHAPE
        from pptx.enum.text import PP_ALIGN

        p, f = tpl["palette"], tpl["font"]
        self._bg(slide, p["bg"])
        layout = tpl["cover_layout"]
        if layout == "band":
            self._rect(slide, MSO_SHAPE.RECTANGLE, 0, 0, 13.333, 2.5, p["primary"])
            self._rect(slide, MSO_SHAPE.RECTANGLE, 0, 2.5, 13.333, 0.09, p["accent"])
            self._text(slide, 0.9, 0.7, 11.5, 1.2, title, 38, p["on_primary"], f, True)
            if subtitle:
                self._text(slide, 0.9, 3.0, 11.5, 0.8, subtitle, 18, p["muted"], f)
        elif layout == "split":
            self._rect(slide, MSO_SHAPE.RECTANGLE, 0, 0, 4.6, 7.5, p["primary"])
            self._rect(slide, MSO_SHAPE.RECTANGLE, 4.6, 0, 0.12, 7.5, p["accent"])
            self._text(slide, 0.6, 2.2, 3.5, 2.4, title, 32, p["on_primary"], f, True)
            if subtitle:
                self._text(slide, 5.2, 3.1, 7.3, 1.2, subtitle, 18, p["text"], f)
        else:
            self._rect(slide, MSO_SHAPE.RECTANGLE, 0.9, 2.0, 1.2, 0.08, p["accent"])
            self._text(slide, 0.9, 2.3, 11.5, 1.2, title, 38, p["text"], f, True)
            if subtitle:
                self._text(slide, 0.9, 3.5, 11.5, 0.8, subtitle, 18, p["muted"], f)
        self._footer(slide, p, f, index)

    def _section(self, slide, tpl: dict, title: str, subtitle: str, index: int) -> None:
        from pptx.enum.text import PP_ALIGN

        p, f = tpl["palette"], tpl["font"]
        self._bg(slide, p["primary"])
        self._text(slide, 1.0, 2.5, 11.3, 1.4, title, 40, p["on_primary"], f, True,
                   align=PP_ALIGN.CENTER)
        if subtitle:
            self._text(slide, 1.0, 4.0, 11.3, 0.8, subtitle, 20, p["accent"], f,
                       align=PP_ALIGN.CENTER)
        self._footer(slide, p, f, index, on_primary=True)

    def _content(self, slide, tpl: dict, title: str, bullets: list[str],
                 index: int, override: str = "") -> None:
        from pptx.enum.shapes import MSO_SHAPE
        from pptx.util import Inches, Pt

        p, f = tpl["palette"], tpl["font"]
        self._bg(slide, p["bg"])
        layout = override or tpl["content_layout"]
        if layout == "cards":
            self._text(slide, 0.7, 0.35, 11.9, 0.8, title, 26, p["text"], f, True)
            self._rect(slide, MSO_SHAPE.RECTANGLE, 0.7, 1.2, 1.4, 0.06, p["accent"])
            step = 0.72 if len(bullets) > 7 else 0.9
            for i, item in enumerate(bullets):
                y = 1.55 + i * step
                self._rect(slide, MSO_SHAPE.ROUNDED_RECTANGLE, 0.7, y, 11.9, step - 0.12,
                           p["bg"], line=p["accent"])
                self._rect(slide, MSO_SHAPE.RECTANGLE, 0.7, y + 0.06, 0.08, step - 0.24,
                           p["primary"])
                self._text(slide, 1.0, y + 0.04, 11.2, step - 0.2,
                           f"{i + 1:02d}  {item}", 17, p["text"], f)
        elif layout == "classic":
            self._text(slide, 0.9, 0.45, 11.5, 0.85, title, 26, p["text"], f, True)
            self._rect(slide, MSO_SHAPE.RECTANGLE, 0.9, 1.35, 2.0, 0.05, p["accent"])
            frame = slide.shapes.add_textbox(
                Inches(0.9), Inches(1.7), Inches(11.5), Inches(5.1)).text_frame
            frame.clear()
            frame.word_wrap = True

            for i, item in enumerate(bullets):
                para = frame.paragraphs[0] if i == 0 else frame.add_paragraph()
                run = para.add_run()
                run.text = "• " + item
                run.font.name = f
                run.font.size = Pt(18)
                run.font.color.rgb = self._rgb(p["text"])
        else:
            self._rect(slide, MSO_SHAPE.RECTANGLE, 0, 0, 0.22, 7.5, p["primary"])
            self._text(slide, 0.85, 0.45, 11.5, 0.85, title, 26, p["text"], f, True)
            self._rect(slide, MSO_SHAPE.RECTANGLE, 0.85, 1.35, 1.8, 0.06, p["accent"])
            frame = slide.shapes.add_textbox(
                Inches(0.9), Inches(1.7), Inches(11.4), Inches(5.1)).text_frame
            frame.clear()
            frame.word_wrap = True

            for i, item in enumerate(bullets):
                para = frame.paragraphs[0] if i == 0 else frame.add_paragraph()
                run = para.add_run()
                run.text = "• " + item
                run.font.name = f
                run.font.size = Pt(18)
                run.font.color.rgb = self._rgb(p["text"])
        self._footer(slide, p, f, index)

    def _quote(self, slide, tpl: dict, title: str, index: int) -> None:
        from pptx.enum.shapes import MSO_SHAPE
        from pptx.enum.text import PP_ALIGN

        p, f = tpl["palette"], tpl["font"]
        self._bg(slide, p["bg"])
        self._rect(slide, MSO_SHAPE.RECTANGLE, 2.0, 2.0, 0.1, 3.0, p["accent"])
        self._text(slide, 2.5, 2.2, 8.5, 2.6, title, 30, p["text"], f,
                   align=PP_ALIGN.LEFT)
        self._footer(slide, p, f, index)

    def _ending(self, slide, tpl: dict, title: str, index: int) -> None:
        from pptx.enum.text import PP_ALIGN

        p, f = tpl["palette"], tpl["font"]
        self._bg(slide, p["primary"])
        self._text(slide, 1.0, 2.6, 11.3, 1.4, title or "谢谢", 40,
                   p["on_primary"], f, True, align=PP_ALIGN.CENTER)
        self._footer(slide, p, f, index, on_primary=True)

    @staticmethod
    def _footer(slide, palette: dict, font: str, index: int, on_primary: bool = False) -> None:
        from pptx.enum.shapes import MSO_SHAPE
        from pptx.enum.text import PP_ALIGN

        color = palette["on_primary"] if on_primary else palette["muted"]
        PPTTool._rect(slide, MSO_SHAPE.RECTANGLE, 0.7, 7.05, 11.9, 0.015, color)
        PPTTool._text(slide, 11.0, 7.1, 1.6, 0.3, str(index), 11, color, font,
                      align=PP_ALIGN.RIGHT)

    # ---------- 主流程 ----------
    def _out_path(self, filename: str) -> Path:
        raw = str(filename or "").strip()
        if not raw:
            raise ValueError("filename 不能为空")
        path = Path(raw).expanduser()
        if not path.is_absolute():
            safe = Path(path.name)
            if not safe.name or safe.name in (".", ".."):
                raise ValueError("文件名非法")
            path = Path(self.save_dir) / safe
        return path.resolve()

    def execute(self, page, **kwargs) -> dict:
        action = str(kwargs.get("action") or "").strip().lower()
        if action == "list_templates":
            return self._list_templates()
        try:
            path = self._out_path(kwargs.get("filename"))
        except Exception as exc:
            return {"success": False, "error": f"路径非法：{exc}"}
        try:
            if action == "create":
                return self._create(path, kwargs)
            if action == "read":
                return self._read(path)
            return {"success": False, "error": f"未知操作：{action[:40]}"}
        except Exception as exc:
            return {"success": False,
                    "error": f"PPT 操作失败：{type(exc).__name__}: {str(exc)[:200]}"}

    def _create(self, path: Path, kwargs: dict) -> dict:
        from pptx import Presentation
        from pptx.util import Inches

        if path.suffix.lower() != ".pptx":
            path = path.with_suffix(".pptx")
        if path.exists() and not bool(kwargs.get("overwrite")):
            return {"success": False, "error": f"文件已存在，未覆盖：{path}"}

        try:
            tpl = self._template(str(kwargs.get("template") or ""))
        except ValueError as exc:
            return {"success": False, "error": str(exc)}

        slides = kwargs.get("slides") or []
        if not isinstance(slides, list) or not slides:
            return {"success": False, "error": "slides 不能为空"}
        if len(slides) > MAX_SLIDES:
            return {"success": False, "error": f"页数上限 {MAX_SLIDES}"}

        prs = Presentation()
        prs.slide_width = Inches(13.333)
        prs.slide_height = Inches(7.5)
        blank = prs.slide_layouts[6]
        cover = str(kwargs.get("title") or "").strip()[:MAX_TITLE]
        subtitle = str(kwargs.get("subtitle") or "").strip()[:MAX_BULLET]
        page_no = 1
        if cover:
            self._cover(prs.slides.add_slide(blank), tpl, cover, subtitle, page_no)
            page_no += 1

        for raw in slides:
            if not isinstance(raw, dict):
                return {"success": False, "error": "slides 每项须为 {title, bullets, layout} 对象"}
            title = str(raw.get("title") or "").strip()[:MAX_TITLE]
            bullets = raw.get("bullets") or []
            if not isinstance(bullets, list):
                return {"success": False, "error": "bullets 必须是数组"}
            if len(bullets) > MAX_BULLETS:
                return {"success": False, "error": f"单页要点上限 {MAX_BULLETS}"}
            clean = [str(x).strip()[:MAX_BULLET] for x in bullets if str(x).strip()]
            layout = str(raw.get("layout") or "content").strip().lower()
            if layout not in LAYOUTS:
                return {"success": False,
                        "error": f"未知版式：{layout}；可用：{', '.join(sorted(LAYOUTS))}"}
            sub = str(raw.get("subtitle") or "").strip()[:MAX_BULLET]
            slide = prs.slides.add_slide(blank)
            if layout == "cover":
                self._cover(slide, tpl, title, sub, page_no)
            elif layout == "section":
                self._section(slide, tpl, title, sub, page_no)
            elif layout == "quote":
                self._quote(slide, tpl, title or (clean[0] if clean else ""), page_no)
            elif layout == "ending":
                self._ending(slide, tpl, title, page_no)
            else:
                self._content(slide, tpl, title, clean, page_no)
            page_no += 1

        path.parent.mkdir(parents=True, exist_ok=True)
        prs.save(str(path))
        if not path.is_file() or path.stat().st_size < 1000:
            return {"success": False, "error": "文件未落盘或过小，未验收"}
        return {"success": True, "path": str(path), "template": tpl["id"],
                "slides": len(prs.slides), "bytes": path.stat().st_size,
                "message": f"PPT 已生成 -> {path}（{len(prs.slides)} 页，模板 {tpl['name']}）"}

    @staticmethod
    def _read(path: Path) -> dict:
        from pptx import Presentation

        if not path.is_file():
            return {"success": False, "error": f"文件不存在：{path}"}
        prs = Presentation(str(path))
        pages = []
        for slide in prs.slides:
            texts = []
            for shape in slide.shapes:
                if getattr(shape, "has_text_frame", False):
                    text = shape.text_frame.text.strip()
                    if text:
                        texts.append(text[:1000])
            pages.append(texts)
        return {"success": True, "path": str(path),
                "slides": len(pages), "content": pages}

    def on_load(self):
        logger.info("PPT 工具已加载（python-pptx + 本地自制模板）")

    def on_unload(self):
        logger.info("PPT 工具已卸载")
