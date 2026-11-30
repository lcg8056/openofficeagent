"""
页面监听工具 - "当 A 页面有新内容时"的触发机制
============================================
实现跨网页搬运流水线的关键等待环节：
  - wait_text:   轮询直到当前页面出现指定文本（如"生成完成"、"结果"）
  - wait_change: 轮询直到页面内容相对基线发生变化（新增了内容）
  - snapshot:    记录当前页面内容基线（供后续 wait_change 对比）
  - poll_interval 可调（默认 2 秒），timeout 默认 120 秒

典型流水线：A 页填表发送 → watch(A 出现"生成完成") → 提取结果 →
            切到 B 页 → fill 粘贴 → click 发送 → watch(B 出现结果) → ……
"""

import os
import sys
import time
from typing import Dict, List, Optional

BASE_DIR = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(
    os.path.abspath(__file__)))))
if BASE_DIR not in sys.path:
    sys.path.insert(0, BASE_DIR)

from sdk.plugin_base import ToolPlugin  # noqa: E402

try:
    from loguru import logger
except ImportError:
    import logging

    logging.basicConfig(level=logging.INFO)
    logger = logging.getLogger("openofficeagent")


class WatchTool(ToolPlugin):
    """页面监听：等待内容出现/变化"""

    def __init__(self):
        self.config: dict = {}
        #: 每个标签页的最近内容基线（id -> 文本摘要）
        self._baselines: Dict[str, str] = {}

    def get_name(self) -> str:
        return "watch_tool"

    def get_version(self) -> str:
        return "1.0.0"

    def get_description(self) -> str:
        return """
页面监听工具：等待网页出现指定内容或内容发生变化（"当 A 有新内容时"的触发器）。
- wait_text: 轮询直到当前页面出现指定文本。参数: text(必填), timeout(秒, 默认120), poll(秒, 默认2)
- wait_change: 轮询直到页面内容比 snapshot 基线发生变化。参数: timeout, poll
- snapshot: 记录当前页面内容基线（供 wait_change 对比）
适合场景：跨网页搬运流水线中等待上游网页"生成完成/出结果"后再搬运。
"""

    def get_parameters_schema(self) -> dict:
        return {
            "type": "object",
            "properties": {
                "action": {"type": "string", "description": "wait_text/wait_change/snapshot",
                           "enum": ["wait_text", "wait_change", "snapshot"]},
                "text": {"type": "string", "description": "要等待出现的文本（wait_text）"},
                "timeout": {"type": "integer", "description": "超时秒数（默认120）"},
                "poll": {"type": "integer", "description": "轮询间隔秒数（默认2）"},
            },
            "required": ["action"],
        }

    def _page_text(self, page) -> str:
        try:
            if hasattr(page, "get_page_text"):
                return page.get_page_text() or ""
            if hasattr(page, "page") and hasattr(page.page(), "toPlainText"):
                return page.page().toPlainText() or ""
        except Exception:
            pass
        return ""

    def _page_id(self, page) -> str:
        return getattr(page, "tab_id", None) or str(id(page))

    def execute(self, page, **kwargs) -> dict:
        action = (kwargs.get("action") or "").strip().lower()

        if action == "snapshot":
            text = self._page_text(page)
            pid = self._page_id(page)
            self._baselines[pid] = text
            return {"success": True, "message": f"已记录页面基线（{len(text)} 字符）"}

        if action in ("wait_text", "wait_change"):
            target = (kwargs.get("text") or "").strip()
            timeout = max(1, int(kwargs.get("timeout", 120) or 120))
            poll = max(1, int(kwargs.get("poll", 2) or 2))
            pid = self._page_id(page)
            baseline = self._baselines.get(pid, "")

            deadline = time.time() + timeout
            last_text = ""
            while time.time() < deadline:
                text = self._page_text(page)
                if action == "wait_text":
                    if target and target in text:
                        return {"success": True, "matched": target,
                                "message": f"页面已出现目标文本：{target}",
                                "elapsed": round(timeout - (deadline - time.time()), 1)}
                else:  # wait_change
                    if baseline and text != baseline and len(text) > len(baseline):
                        self._baselines[pid] = text
                        new_len = len(text) - len(baseline)
                        return {"success": True, "changed": True,
                                "new_content_len": new_len,
                                "message": f"页面内容已变化（新增约 {new_len} 字符）",
                                "elapsed": round(timeout - (deadline - time.time()), 1)}
                    last_text = text
                time.sleep(poll)

            hint = f"未在 {timeout}s 内出现「{target}」" if action == "wait_text" else \
                f"页面在 {timeout}s 内无变化"
            # 等待超时：可能是上游还没好，返回当前内容供 Agent 判断
            return {"success": False, "timeout": True, "message": hint,
                    "current_len": len(last_text)}

        return {"success": False, "error": f"未知操作: {action}"}

    def on_load(self):
        logger.info("页面监听工具已加载（支持跨网页搬运流水线等待）")
