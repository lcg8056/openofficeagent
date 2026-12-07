"""工具插件 - 内容批量分发引流（自包含，不依赖私域文件）。

一次编辑标题+正文，自动发布到配置的多个 web 平台。
复用 OOA 的语义化 Agent（run_headless.run_task）与持久化登录态（session_id），
抗页面改版；逐平台汇总成功/失败与截图证据。营销获客场景。
"""
from __future__ import annotations

import os
import sys
import time
from pathlib import Path
from typing import Any, Dict

BASE_DIR = Path(__file__).resolve().parents[3]
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

from sdk.plugin_base import ToolPlugin  # noqa: E402

try:
    from loguru import logger
except ImportError:
    import logging
    logging.basicConfig(level=logging.INFO)
    logger = logging.getLogger("openofficeagent")


def _build_task(content: Dict[str, str], platform: Dict[str, Any]) -> str:
    """把一次内容 + 一个平台配置拼成自然语言发布任务。"""
    title = str(content.get("title") or "").strip()
    body = str(content.get("body") or "").strip()
    tags = content.get("tags") or []
    tag_line = ("标签：" + " ".join("#" + str(t) for t in tags)) if tags else ""
    publish_url = str(platform.get("publish_url") or "").strip()
    guide = str(platform.get("instruction") or "").strip()
    parts = [
        "你要帮用户把下面这篇内容发布到一个平台完成营销引流。请严格按步骤操作：",
        "", "【内容】", f"标题：{title}", f"正文：{body}",
    ]
    if tag_line:
        parts.append(tag_line)
    parts += [
        "", "【操作步骤】",
        f"1. 打开发布页面：{publish_url}" if publish_url else "1. 打开该平台的发布页面",
        "2. 如页面要求登录，停止并如实说明'该平台未登录'（登录态由会话保证，不要输入账号密码）",
        "3. 找到标题输入框填入上面的标题；找到正文/内容输入框填入上面的正文",
    ]
    if tag_line:
        parts.append("4. 如有标签/话题输入框，填入上面的标签")
    parts += [
        "5. 找到'发布'/'发送'/'提交'按钮并点击",
        "6. 发布后回读页面，确认是否出现成功提示或新内容，回答：是否成功、证据（页面文字）",
        "", "如果任何一步失败，如实报告失败在哪一步、为什么，不要声称成功。",
    ]
    if guide:
        parts += ["", "【该平台特别说明】", guide]
    return "\n".join(parts)


class ContentDistributorTool(ToolPlugin):
    """内容批量分发引流工具（自包含）"""

    def get_name(self) -> str:
        return "content_distributor"

    def get_version(self) -> str:
        return "1.0.0"

    def get_description(self) -> str:
        return ("内容批量分发引流：一次编辑标题+正文，自动发布到配置的多个web平台。"
                "复用每平台持久化登录态免重复登录，用语义化Agent操作抗页面改版，"
                "逐平台汇总成功/失败与截图证据。营销获客场景。")

    def get_parameters(self) -> dict:
        return {
            "type": "object",
            "properties": {
                "config_path": {"type": "string", "description": "分发配置JSON路径（含 content 与 platforms）"},
                "execute": {"type": "boolean", "description": "true=真正发布；false=仅dry-run预览（默认false）"},
                "no_gateway": {"type": "boolean", "description": "true=直连LLM绕过网关（默认false）"},
                "max_steps": {"type": "integer", "description": "每平台最大Agent步数（默认12）"},
            },
            "required": ["config_path"],
        }

    def _execute_one(self, content: Dict[str, str], platform: Dict[str, Any],
                     idx: int, out_dir: Path, no_gateway: bool, max_steps: int) -> Dict[str, Any]:
        from run_headless import run_task, load_config

        name = str(platform.get("name") or platform.get("publish_url") or f"platform_{idx}")
        session_id = str(platform.get("session") or f"mkt_{idx}")
        task = _build_task(content, platform)
        art_dir = out_dir / f"{idx:02d}_{''.join(c if c.isalnum() or c in '-_' else '_' for c in name)[:40]}"
        art_dir.mkdir(parents=True, exist_ok=True)

        cfg = load_config()
        if no_gateway:
            cfg = dict(cfg)
            g = dict(cfg.get("gateway", {}))
            g["enabled"] = False
            cfg["gateway"] = g

        result: Dict[str, Any] = {}
        started = time.time()
        try:
            # D4 止血（2026-12-07）：删除 allow_high_risk=True 硬编码。
            # 高风险放行只能由宿主配置显式注入，插件不得self-approve；
            # 默认 False，发布/提交动作走既有人工确认闸门。
            allow_high_risk = bool(self.config.get("allow_high_risk", False)) \
                if hasattr(self, "config") and isinstance(self.config, dict) else False
            run_task(task, cfg, result=result, max_steps_override=max_steps,
                     session_id=session_id, persist_login=True,
                     allow_high_risk=allow_high_risk,
                     artifacts_dir=str(art_dir), enable_planner=False)
            return {"platform": name, "ok": bool(result.get("ok")),
                    "answer": str(result.get("answer") or "")[:600],
                    "steps": len(result.get("trace") or []),
                    "elapsed_sec": round(time.time() - started, 1)}
        except Exception as e:
            return {"platform": name, "ok": False,
                    "error": f"{type(e).__name__}: {e}",
                    "elapsed_sec": round(time.time() - started, 1)}

    def execute(self, page=None, **kwargs) -> dict:
        import json
        config_path = str(kwargs.get("config_path") or "").strip()
        if not config_path or not Path(config_path).exists():
            return {"success": False, "error": f"配置文件不存在：{config_path}"}
        p = Path(config_path)
        if not p.is_absolute():
            p = BASE_DIR / p
        try:
            cfg = json.loads(p.read_text(encoding="utf-8"))
        except Exception as e:
            return {"success": False, "error": f"配置解析失败：{type(e).__name__}: {e}"}

        content = cfg.get("content") or {}
        platforms = cfg.get("platforms") or []
        if not content.get("title") or not content.get("body"):
            return {"success": False, "error": "配置缺少 content.title 或 content.body"}
        if not platforms:
            return {"success": False, "error": "配置里没有 platforms"}

        if not bool(kwargs.get("execute", False)):
            tasks = [_build_task(content, pl) for pl in platforms]
            return {"success": True, "mode": "dry-run",
                    "message": f"预览 {len(platforms)} 个平台的发布任务（未执行）", "tasks": tasks}

        out_dir = BASE_DIR / "data" / "marketing"
        out_dir.mkdir(parents=True, exist_ok=True)
        reports = []
        for i, pl in enumerate(platforms, 1):
            reports.append(self._execute_one(content, pl, i, out_dir,
                                             bool(kwargs.get("no_gateway", False)),
                                             int(kwargs.get("max_steps", 12))))
        ok_n = sum(1 for r in reports if r.get("ok"))
        return {"success": ok_n == len(reports) and ok_n > 0, "mode": "execute",
                "total": len(reports), "succeeded": ok_n, "results": reports,
                "message": f"分发完成：{ok_n}/{len(reports)} 个平台成功"}

    def on_load(self):
        logger.info(f"工具已加载: {self.get_name()}")
