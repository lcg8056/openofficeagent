"""
图片处理工具插件 - 由 Pillow 开源库组装
- resize: 缩放（参数: path, width, height 可选, output 可选）
- crop: 裁剪（参数: path, box [x,y,w,h], output 可选）
- convert: 格式转换（参数: path, format png/jpeg/webp, output 可选）
- rotate: 旋转（参数: path, degrees, output 可选）
- info: 图片信息（尺寸/模式/格式）
- watermark: 添加文字水印（参数: path, text, output 可选）
- merge: 横向拼接多张图片（参数: paths 列表, output 可选）
"""

import os

from sdk.plugin_base import ToolPlugin

try:
    from loguru import logger
except ImportError:
    import logging

    logging.basicConfig(level=logging.INFO)
    logger = logging.getLogger("agentbrowser")


class ImageTool(ToolPlugin):
    """图片处理工具（Pillow 组装）"""

    def __init__(self):
        self.config: dict = {}
        self.save_dir: str = os.path.expanduser("~/AgentBrowserWorkspace/images")

    def get_name(self) -> str:
        return "image_tool"

    def get_version(self) -> str:
        return "1.0.0"

    def configure(self, config: dict):
        super().configure(config)
        self.save_dir = os.path.expanduser(
            self.config.get("save_dir", "~/AgentBrowserWorkspace/images")
        )
        os.makedirs(self.save_dir, exist_ok=True)

    def get_description(self) -> str:
        return f"""
图片处理工具（Pillow 开源库组装，保存目录: {self.save_dir}）
- resize: 缩放（参数: path, width, height 可选, output 可选）
- crop: 裁剪（参数: path, box [x,y,w,h], output 可选）
- convert: 格式转换（参数: path, format png/jpeg/webp, output 可选）
- rotate: 旋转（参数: path, degrees, output 可选）
- info: 图片信息（参数: path）
- watermark: 文字水印（参数: path, text, output 可选）
- merge: 横向拼接（参数: paths 列表, output 可选）
"""

    def get_parameters_schema(self) -> dict:
        return {
            "type": "object",
            "properties": {
                "action": {
                    "type": "string",
                    "description": "操作: resize, crop, convert, rotate, info, watermark, merge",
                    "enum": ["resize", "crop", "convert", "rotate", "info", "watermark", "merge"],
                },
                "path": {"type": "string", "description": "图片路径"},
                "paths": {"type": "array", "description": "图片路径列表（merge）"},
                "output": {"type": "string", "description": "输出路径（可选）"},
                "width": {"type": "integer", "description": "目标宽度（resize）"},
                "height": {"type": "integer", "description": "目标高度（resize）"},
                "box": {"type": "array", "description": "裁剪区域 [x, y, w, h]"},
                "format": {"type": "string", "description": "目标格式 png/jpeg/webp"},
                "degrees": {"type": "integer", "description": "旋转角度"},
                "text": {"type": "string", "description": "水印文字"},
            },
            "required": ["action"],
        }

    def _resolve_output(self, output: str, default_name: str) -> str:
        if output:
            return output if os.path.isabs(output) else os.path.join(self.save_dir, output)
        return os.path.join(self.save_dir, default_name)

    def execute(self, page, **kwargs) -> dict:
        from PIL import Image

        action = kwargs.get("action", "")
        try:
            if action == "info":
                path = os.path.abspath(os.path.expanduser(kwargs.get("path", "")))
                with Image.open(path) as img:
                    return {
                        "success": True,
                        "content": {
                            "size": img.size,
                            "format": img.format,
                            "mode": img.mode,
                            "path": path,
                        },
                    }
            path = os.path.abspath(os.path.expanduser(kwargs.get("path", "")))
            if not os.path.exists(path):
                return {"success": False, "error": f"图片不存在: {path}"}
            with Image.open(path) as img:
                if action == "resize":
                    w = int(kwargs.get("width", 0) or img.width)
                    h = int(kwargs.get("height", 0) or img.height)
                    out = self._resolve_output(kwargs.get("output"), f"resized_{os.path.basename(path)}")
                    img.resize((w, h)).save(out)
                elif action == "crop":
                    box = kwargs.get("box") or [0, 0, img.width, img.height]
                    x, y, w, h = [int(v) for v in box]
                    out = self._resolve_output(kwargs.get("output"), f"cropped_{os.path.basename(path)}")
                    img.crop((x, y, x + w, y + h)).save(out)
                elif action == "convert":
                    fmt = kwargs.get("format", "png").lower()
                    name = os.path.splitext(os.path.basename(path))[0] + f".{fmt}"
                    out = self._resolve_output(kwargs.get("output"), name)
                    img.convert("RGB").save(out, fmt.upper())
                elif action == "rotate":
                    degrees = int(kwargs.get("degrees", 90) or 90)
                    out = self._resolve_output(kwargs.get("output"), f"rotated_{os.path.basename(path)}")
                    img.rotate(degrees, expand=True).save(out)
                elif action == "watermark":
                    text = kwargs.get("text", "AgentBrowser")
                    out = self._resolve_output(kwargs.get("output"), f"wm_{os.path.basename(path)}")
                    from PIL import ImageDraw, ImageFont

                    canvas = img.copy()
                    draw = ImageDraw.Draw(canvas)
                    try:
                        font = ImageFont.truetype("C:/Windows/Fonts/arial.ttf", 24)
                    except Exception:
                        font = ImageFont.load_default()
                    draw.text((10, 10), text, fill=(255, 0, 0, 128), font=font)
                    canvas.save(out)
                elif action == "merge":
                    paths = kwargs.get("paths") or []
                    imgs = [Image.open(os.path.abspath(os.path.expanduser(p))) for p in paths]
                    total_w = sum(i.width for i in imgs)
                    h_max = max(i.height for i in imgs)
                    canvas = Image.new("RGB", (total_w, h_max), "white")
                    x = 0
                    for i in imgs:
                        canvas.paste(i, (x, 0))
                        x += i.width
                    out = self._resolve_output(kwargs.get("output"), "merged.png")
                    canvas.save(out)
                else:
                    return {"success": False, "error": f"未知操作: {action}"}
            return {"success": True, "message": f"图片处理完成 -> {out}", "path": out}
        except Exception as e:
            return {"success": False, "error": f"图片处理失败: {e}"}

    def on_load(self):
        logger.info(f"图片工具已加载（Pillow 开源组装，保存目录: {self.save_dir}）")

    def on_unload(self):
        logger.info("图片工具已卸载")
