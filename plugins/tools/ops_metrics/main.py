# -*- coding: utf-8 -*-
"""数据罗盘统计插件（借鉴竞品「数据罗盘」维度，零核心/UI 改动）。

输入：调用方传入的账本摘要列表（由 `browser_task_state.summary()` 产出），
      或已落盘的 JSONL 记录路径。
输出：Markdown 统计报告文件（执行量 / 完成率 / 人工接管率 / 失败数）。

🔴 硬边界：
- 只读账本摘要，不读消息正文、不读凭据、不写 PII；
- 不接入任何 UI，不改界面；只写报告文件；
- 不统计"接口成功"为送达——账本 failed / done_rejections 如实透出。
"""
from __future__ import annotations

import json
import os
from typing import Any, Iterable

from sdk.plugin_base import ToolPlugin

try:
    from loguru import logger
except ImportError:
    import logging

    logging.basicConfig(level=logging.INFO)
    logger = logging.getLogger("openofficeagent")


class OpsMetrics(ToolPlugin):
    """从脱敏账本摘要生成统计报告。"""

    def __init__(self) -> None:
        self.config: dict = {}
        self.report_dir: str = os.path.expanduser("~/OOAWorkspace/reports")

    def get_name(self) -> str:
        return "ops_metrics"

    def get_version(self) -> str:
        return "1.0.0"

    def get_description(self) -> str:
        return (
            "数据罗盘：从任务账本摘要生成执行量/完成率/人工接管率报告。"
            "动作：summarize（返回统计字典）/ report（写 Markdown 文件）。"
        )

    def get_parameters_schema(self) -> dict:
        return {
            "type": "object",
            "properties": {
                "action": {"type": "string", "enum": ["summarize", "report"]},
                "records": {
                    "type": "array",
                    "description": "browser_task_state.summary() 产出的摘要列表",
                    "items": {"type": "object"},
                },
                "jsonl_path": {"type": "string", "description": "可选：账本摘要 JSONL 路径"},
                "filename": {"type": "string", "description": "报告文件名，report 用"},
            },
            "required": ["action"],
        }

    def configure(self, config: dict) -> None:
        super().configure(config)
        self.report_dir = os.path.expanduser(
            str(self.config.get("report_dir", "~/OOAWorkspace/reports"))
        )
        os.makedirs(self.report_dir, exist_ok=True)

    @staticmethod
    def _load(records: Any, jsonl_path: Any) -> list[dict]:
        out: list[dict] = []
        if isinstance(records, (list, tuple)):
            out.extend(r for r in records if isinstance(r, dict))
        if jsonl_path:
            path = str(jsonl_path)
            if os.path.isfile(path):
                with open(path, "r", encoding="utf-8") as fh:
                    for line in fh:
                        line = line.strip()
                        if not line:
                            continue
                        try:
                            obj = json.loads(line)
                        except json.JSONDecodeError:
                            continue
                        if isinstance(obj, dict):
                            out.append(obj)
        return out

    @staticmethod
    def _compute(rows: Iterable[dict]) -> dict:
        rows = list(rows)
        total = len(rows)
        completed = 0
        failed = 0
        rejections = 0
        human = 0
        evidence: dict[str, int] = {}
        for row in rows:
            checkpoints = row.get("checkpoints") or []
            if isinstance(checkpoints, list) and checkpoints:
                done = sum(1 for c in checkpoints
                           if isinstance(c, dict) and c.get("done"))
                if done == len([c for c in checkpoints if isinstance(c, dict)]):
                    completed += 1
            failed += int(row.get("failed") or 0)
            rejections += int(row.get("done_rejections") or 0)
            counts = row.get("evidence_counts") or {}
            if isinstance(counts, dict):
                human += int(counts.get("human_takeover") or 0)
                for key, value in counts.items():
                    evidence[str(key)] = evidence.get(str(key), 0) + int(value or 0)
        def rate(n: int) -> str:
            return "0.0%" if not total else "%.1f%%" % (100.0 * n / total)
        return {
            "total": total,
            "completed": completed,
            "completion_rate": rate(completed),
            "human_takeovers": human,
            "human_takeover_rate": rate(human),
            "failed_actions": failed,
            "done_rejections": rejections,
            "evidence_counts": evidence,
            "note": "仅统计账本摘要；接口成功不等于送达，失败如实透出",
        }

    @staticmethod
    def _markdown(stats: dict) -> str:
        lines = [
            "# 数据罗盘 · 执行统计",
            "",
            "> 数据源：脱敏任务账本摘要（不含正文、凭据与 PII）",
            "",
            "| 指标 | 数值 |",
            "|---|---:|",
            "| 任务总数 | %d |" % stats["total"],
            "| 完成数 | %d |" % stats["completed"],
            "| 完成率 | %s |" % stats["completion_rate"],
            "| 人工接管次数 | %d |" % stats["human_takeovers"],
            "| 人工接管率 | %s |" % stats["human_takeover_rate"],
            "| 失败动作数 | %d |" % stats["failed_actions"],
            "| done 驳回数 | %d |" % stats["done_rejections"],
            "",
            "## 证据计数",
            "",
        ]
        for key, value in sorted(stats["evidence_counts"].items()):
            lines.append("- %s: %d" % (key, value))
        lines.extend(["", "> " + stats["note"], ""])
        return "\n".join(lines)

    def execute(self, page: Any = None, **kwargs: Any) -> dict:
        action = str(kwargs.get("action") or "").strip()
        try:
            rows = self._load(kwargs.get("records"), kwargs.get("jsonl_path"))
            stats = self._compute(rows)
            if action == "summarize":
                return {"success": True, "action": action, "stats": stats}
            if action == "report":
                name = str(kwargs.get("filename") or "ops_metrics.md")
                safe = os.path.basename(name) or "ops_metrics.md"
                path = os.path.join(self.report_dir, safe)
                with open(path, "w", encoding="utf-8") as fh:
                    fh.write(self._markdown(stats))
                return {"success": True, "action": action, "path": path, "stats": stats}
            return {"success": False, "message": "未知 action: " + action}
        except Exception as exc:  # noqa: BLE001 - 插件边界，如实报错
            logger.exception("ops_metrics 执行失败")
            return {"success": False, "message": str(exc)}
