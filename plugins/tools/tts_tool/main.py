"""
文字转语音工具插件 - 由 Microsoft edge-tts 开源库组装
生成 mp3 语音文件，支持多种中文/英文音色。
"""

import os
import datetime

from sdk.plugin_base import ToolPlugin

try:
    from loguru import logger
except ImportError:
    import logging

    logging.basicConfig(level=logging.INFO)
    logger = logging.getLogger("agentbrowser")


class TtsTool(ToolPlugin):
    """文字转语音工具（edge-tts 组装）"""

    def __init__(self):
        self.config: dict = {}
        self.voice: str = "zh-CN-XiaoxiaoNeural"
        self.save_dir: str = os.path.expanduser("~/AgentBrowserWorkspace/tts")

    def get_name(self) -> str:
        return "tts_tool"

    def get_version(self) -> str:
        return "1.0.0"

    def configure(self, config: dict):
        super().configure(config)
        self.voice = self.config.get("voice", "zh-CN-XiaoxiaoNeural")
        self.save_dir = os.path.expanduser(
            self.config.get("save_dir", "~/AgentBrowserWorkspace/tts")
        )
        os.makedirs(self.save_dir, exist_ok=True)

    def get_description(self) -> str:
        return f"""
文字转语音（Microsoft edge-tts 开源组装，音色: {self.voice}）
- speak: 把文字转为 mp3 语音（参数: text 文本, filename 可选, voice 可选）
- list_voices: 列出可用音色
"""

    def get_parameters_schema(self) -> dict:
        return {
            "type": "object",
            "properties": {
                "action": {
                    "type": "string",
                    "description": "操作: speak, list_voices",
                    "enum": ["speak", "list_voices"],
                },
                "text": {"type": "string", "description": "要朗读的文本"},
                "filename": {"type": "string", "description": "输出文件名（可选）"},
                "voice": {"type": "string", "description": "音色，如 zh-CN-XiaoxiaoNeural"},
            },
            "required": ["action"],
        }

    def execute(self, page, **kwargs) -> dict:
        action = kwargs.get("action", "")
        try:
            if action == "list_voices":
                return self._list_voices()
            elif action == "speak":
                return self._speak(
                    kwargs.get("text", ""),
                    kwargs.get("filename", ""),
                    kwargs.get("voice", self.voice),
                )
            return {"success": False, "error": f"未知操作: {action}"}
        except Exception as e:
            return {"success": False, "error": f"TTS 失败: {e}"}

    def _list_voices(self) -> dict:
        import asyncio

        import edge_tts

        voices = asyncio.run(edge_tts.list_voices())
        filtered = [
            v["ShortName"] for v in voices
            if v["ShortName"].startswith(("zh-", "en-"))
        ]
        return {"success": True, "content": filtered, "count": len(filtered)}

    def _speak(self, text: str, filename: str, voice: str) -> dict:
        import edge_tts

        if not text:
            return {"success": False, "error": "缺少 text 参数"}
        if not filename:
            filename = f"tts_{datetime.datetime.now():%Y%m%d_%H%M%S}.mp3"
        path = filename if os.path.isabs(filename) else os.path.join(self.save_dir, filename)
        os.makedirs(os.path.dirname(path), exist_ok=True)

        import asyncio

        async def _run():
            communicate = edge_tts.Communicate(text, voice)
            await communicate.save(path)

        asyncio.run(_run())
        return {
            "success": True,
            "message": f"语音已生成 -> {path}",
            "path": path,
            "size": os.path.getsize(path) if os.path.exists(path) else 0,
        }

    def on_load(self):
        logger.info(f"TTS 工具已加载（edge-tts 开源组装，音色: {self.voice}）")

    def on_unload(self):
        logger.info("TTS 工具已卸载")
