"""
语音转文字工具插件 - 由 OpenAI Whisper 开源库组装
支持 wav/mp3/m4a 等音频格式，默认中文识别。
首次运行会自动下载模型（网络），可用模型: tiny/base/small/medium。
"""

import os

from sdk.plugin_base import ToolPlugin

try:
    from loguru import logger
except ImportError:
    import logging

    logging.basicConfig(level=logging.INFO)
    logger = logging.getLogger("openofficeagent")


class SpeechTool(ToolPlugin):
    """语音转文字工具（Whisper 组装）"""

    def __init__(self):
        self.config: dict = {}
        self.model: str = "base"
        self.language: str = "zh"

    def get_name(self) -> str:
        return "speech_tool"

    def get_version(self) -> str:
        return "1.0.0"

    def configure(self, config: dict):
        super().configure(config)
        self.model = self.config.get("model", "base")
        self.language = self.config.get("language", "zh")

    def get_description(self) -> str:
        return f"""
语音转文字（OpenAI Whisper 开源组装，模型: {self.model}，语言: {self.language}）
- transcribe: 识别音频文件中的语音（参数: path 音频路径）
首次使用自动下载模型，需要网络。
"""

    def get_parameters_schema(self) -> dict:
        return {
            "type": "object",
            "properties": {
                "action": {
                    "type": "string",
                    "description": "操作: transcribe",
                    "enum": ["transcribe"],
                },
                "path": {"type": "string", "description": "音频文件路径（wav/mp3/m4a）"},
            },
            "required": ["action", "path"],
        }

    def execute(self, page, **kwargs) -> dict:
        action = kwargs.get("action", "")
        path = os.path.abspath(os.path.expanduser(kwargs.get("path", "")))
        if action != "transcribe":
            return {"success": False, "error": f"未知操作: {action}"}
        if not os.path.exists(path):
            return {"success": False, "error": f"音频文件不存在: {path}"}
        try:
            import whisper

            model = whisper.load_model(self.model)
            result = model.transcribe(path, language=self.language, fp16=False)
            return {
                "success": True,
                "engine": "whisper",
                "content": result["text"].strip(),
                "language": result.get("language", ""),
            }
        except Exception as e:
            msg = str(e)
            if "Download" in msg or "connection" in msg.lower() or "network" in msg.lower():
                return {"success": False, "error": "Whisper 模型下载失败，请检查网络后重试"}
            return {"success": False, "error": f"语音识别失败: {msg[:200]}"}

    def on_load(self):
        logger.info(f"语音工具已加载（OpenAI Whisper 开源组装，模型: {self.model}）")

    def on_unload(self):
        logger.info("语音工具已卸载")
