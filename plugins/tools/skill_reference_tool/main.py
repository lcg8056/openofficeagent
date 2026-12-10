# -*- coding: utf-8 -*-
"""只读技能参考插件（2026-12-10）。

借用 vercel-labs/skills 的 SKILL.md frontmatter + 渐进式披露格式，
以及 agent-desktop skills 的「按需加载、不把全文塞进 prompt」做法。

🔴 硬边界：
- 只读插件自带 references/ 下【人工白名单】的 SKILL.md；
- 只列摘要 / 按需读正文，不执行技能、不注册命令、不注入 system prompt；
- 不得覆盖 core/agent_constitution.py 与 core/agent_sop.py 单一真源；
- 不联网、不写文件、不启子进程、不接受用户传入路径。
"""
from __future__ import annotations

import os
import re
from pathlib import Path
from typing import Any

from sdk.plugin_base import ToolPlugin

try:
    from loguru import logger
except ImportError:
    import logging

    logging.basicConfig(level=logging.INFO)
    logger = logging.getLogger("openofficeagent")

ROOT = Path(__file__).resolve().parent
REF_ROOT = (ROOT / "references").resolve()
_NAME_RE = re.compile(r"^[a-z0-9][a-z0-9-]{1,39}$")
_ALLOWED_KEYS = frozenset(("name", "description", "source", "license"))
_FOLDED_KEYS = frozenset(("description",))
_MAX_FILE_CHARS = 20000


def _scrub(value: str, limit: int) -> str:
    s = str(value or "")
    s = re.sub(r"\b1[3-9]\d{9}\b", "***", s)
    s = re.sub(r"\b[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}\b", "***@***", s)
    return s.strip()[:max(1, limit)]


def _parse_frontmatter(raw: str) -> tuple[dict, str]:
    """只解析 name/description/source/license，支持 description: > 折叠行。"""
    lines = raw.splitlines()
    if not lines or lines[0].strip() != "---":
        return {}, ""
    meta: dict[str, str] = {}
    i = 1
    while i < len(lines) and lines[i].strip() != "---":
        line = lines[i]
        if ":" in line:
            key, _, val = line.partition(":")
            key = key.strip().lower()
            if key in _ALLOWED_KEYS:
                meta[key] = val.strip()
                if key in _FOLDED_KEYS and val.strip() in (">", "|"):
                    meta[key] = ""
                    i += 1
                    while i < len(lines) and lines[i].startswith((" ", "\t")):
                        part = lines[i].strip()
                        if part:
                            meta[key] = (meta[key] + " " + part).strip()
                        i += 1
                    continue
        i += 1
    body = "\n".join(lines[i + 1:]) if i < len(lines) else ""
    return meta, body.strip()


class SkillReferenceTool(ToolPlugin):
    def __init__(self):
        self.config: dict = {}
        self.allowed_names: tuple[str, ...] = ("uia-observe-loop", "windows-uia-notes")
        self.max_body_chars = 8000

    def configure(self, config: dict) -> None:
        self.config = dict(config or {})
        names = self.config.get("allowed_names")
        if isinstance(names, (list, tuple)):
            picked = tuple(n for n in names
                           if isinstance(n, str) and _NAME_RE.fullmatch(n))
            if picked:
                self.allowed_names = picked[:20]
        try:
            self.max_body_chars = max(500, min(8000,
                                               int(self.config.get("max_body_chars", 8000))))
        except (TypeError, ValueError):
            self.max_body_chars = 8000

    def get_name(self) -> str:
        return "skill_reference_tool"

    def get_version(self) -> str:
        return "1.0.0"

    def get_description(self) -> str:
        return (
            "只读技能参考（SKILL.md 格式）：list 列出人工白名单技能的 name/description；"
            "read 按 name 读取单篇正文（有界、脱敏）。"
            "仅参考，不执行技能、不注入系统提示词、不覆盖宪法与作业标准。"
        )

    def get_parameters_schema(self) -> dict:
        return {
            "type": "object",
            "properties": {
                "action": {"type": "string", "enum": ["list", "read"]},
                "name": {"type": "string", "pattern": "^[a-z0-9][a-z0-9-]{1,39}$",
                         "description": "read 时必填；只能是白名单中的技能名"},
            },
            "required": ["action"],
            "additionalProperties": False,
        }

    def _safe_path(self, name: Any) -> tuple[Path | None, str]:
        key = str(name or "")
        if not _NAME_RE.fullmatch(key):
            return None, "技能名只能是小写字母、数字与连字符（2..40 字符）"
        if key not in self.allowed_names:
            return None, f"技能「{_scrub(key, 40)}」不在人工白名单中"
        path = (REF_ROOT / key / "SKILL.md").resolve()
        try:
            inside = os.path.commonpath([str(REF_ROOT), str(path)]) == str(REF_ROOT)
        except ValueError:
            inside = False
        if not inside or not path.is_file():
            return None, "技能文件不存在或越出白名单目录"
        return path, ""

    def _catalog_entry(self, path: Path) -> dict | None:
        try:
            raw = path.read_text(encoding="utf-8", errors="replace")[:_MAX_FILE_CHARS]
        except OSError:
            return None
        meta, _ = _parse_frontmatter(raw)
        name = str(meta.get("name") or path.parent.name)
        if not _NAME_RE.fullmatch(name):
            return None
        return {
            "name": name,
            "description": _scrub(meta.get("description", ""), 200),
            "source": _scrub(meta.get("source", ""), 120),
            "license": _scrub(meta.get("license", ""), 40),
        }

    def execute(self, page, **kwargs) -> dict:
        action = str(kwargs.get("action") or "")
        if action not in ("list", "read"):
            return {"success": False, "error": "action 只能是 list 或 read",
                    "blocked_by": "unknown_action"}
        if action == "list":
            items = []
            for name in self.allowed_names:
                path, why = self._safe_path(name)
                if path is None:
                    continue
                entry = self._catalog_entry(path)
                if entry is not None:
                    items.append(entry)
                if len(items) >= 20:
                    break
            return {"success": True, "value": {
                "items": items,
                "note": "仅供按需参考；不执行、不注入 system prompt、不覆盖宪法与作业标准。",
            }}
        path, why = self._safe_path(kwargs.get("name"))
        if path is None:
            return {"success": False, "error": why, "blocked_by": "not_allowed"}
        try:
            raw = path.read_text(encoding="utf-8", errors="replace")
        except OSError as exc:
            return {"success": False,
                    "error": f"读取失败：{type(exc).__name__}", "blocked_by": "read_failed"}
        meta, body = _parse_frontmatter(raw[:_MAX_FILE_CHARS])
        return {"success": True, "value": {
            "name": str(meta.get("name") or path.parent.name),
            "description": _scrub(meta.get("description", ""), 200),
            "source": _scrub(meta.get("source", ""), 120),
            "license": _scrub(meta.get("license", ""), 40),
            "body": _scrub(body, self.max_body_chars),
            "truncated": len(body) > self.max_body_chars,
        }}

    def on_load(self):
        logger.info("只读技能参考插件已加载（不执行、不注入）")

    def on_unload(self):
        logger.info("只读技能参考插件已卸载")
