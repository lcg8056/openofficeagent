"""
OCR 文字识别工具插件 - 由 easyocr / pytesseract 开源库组装
- recognize: 识别图片中的文字（参数: path, engine 可选 easyocr/tesseract）
- screenshot_ocr: 截取当前页面并识别文字（参数: engine 可选）

easyocr 首次运行会自动下载模型（网络）。
pytesseract 需要系统安装 tesseract-ocr（https://github.com/tesseract-ocr/tesseract）。
"""

import os
import tempfile

from sdk.plugin_base import ToolPlugin

try:
    from loguru import logger
except ImportError:
    import logging

    logging.basicConfig(level=logging.INFO)
    logger = logging.getLogger("openofficeagent")


class OcrTool(ToolPlugin):
    """OCR 文字识别工具"""

    def __init__(self):
        self.config: dict = {}
        self.engine: str = "easyocr"
        self.languages: list = ["ch_sim", "en"]

    def get_name(self) -> str:
        return "ocr_tool"

    def get_version(self) -> str:
        return "1.0.0"

    def configure(self, config: dict):
        super().configure(config)
        self.engine = self.config.get("engine", "easyocr")
        self.languages = self.config.get("languages", ["ch_sim", "en"])

    def get_description(self) -> str:
        return """
OCR 图片文字识别（easyocr / pytesseract 开源库组装）
- recognize: 识别图片文字（参数: path 图片路径, engine 可选 easyocr/tesseract）
- screenshot_ocr: 截取当前页面并识别文字（参数: engine 可选）
"""

    def get_parameters_schema(self) -> dict:
        return {
            "type": "object",
            "properties": {
                "action": {
                    "type": "string",
                    "description": "操作: recognize, screenshot_ocr",
                    "enum": ["recognize", "screenshot_ocr"],
                },
                "path": {"type": "string", "description": "图片路径（recognize）"},
                "engine": {"type": "string", "description": "引擎: easyocr / tesseract"},
            },
            "required": ["action"],
        }

    def execute(self, page, **kwargs) -> dict:
        action = kwargs.get("action", "")
        engine = kwargs.get("engine", self.engine)
        try:
            if action == "recognize":
                path = os.path.abspath(os.path.expanduser(kwargs.get("path", "")))
                if not os.path.exists(path):
                    return {"success": False, "error": f"图片不存在: {path}"}
                return self._recognize(path, engine)
            elif action == "screenshot_ocr":
                # 截取当前页面到临时文件再识别
                tmp = tempfile.NamedTemporaryFile(suffix=".png", delete=False)
                tmp.close()
                page.screenshot(tmp.name)
                result = self._recognize(tmp.name, engine)
                os.unlink(tmp.name)
                return result
            return {"success": False, "error": f"未知操作: {action}"}
        except Exception as e:
            return {"success": False, "error": f"OCR 失败: {e}"}

    def _recognize(self, path: str, engine: str) -> dict:
        if engine == "tesseract":
            return self._tesseract(path)
        return self._easyocr(path)

    def _easyocr(self, path: str) -> dict:
        import easyocr

        reader = easyocr.Reader(self.languages, gpu=False, verbose=False)
        results = reader.readtext(path)
        lines = [t for (_box, t, _conf) in results]
        conf = [float(c) for (_b, _t, c) in results]
        return {
            "success": True,
            "engine": "easyocr",
            "content": "\n".join(lines),
            "lines": lines,
            "avg_confidence": round(sum(conf) / len(conf), 2) if conf else 0,
        }

    def _tesseract(self, path: str) -> dict:
        import pytesseract
        from PIL import Image

        text = pytesseract.image_to_string(Image.open(path), lang="chi_sim+eng")
        return {"success": True, "engine": "tesseract", "content": text.strip()}

    def on_load(self):
        logger.info(f"OCR 工具已加载（easyocr + pytesseract 开源组装，默认引擎: {self.engine}）")

    def on_unload(self):
        logger.info("OCR 工具已卸载")
