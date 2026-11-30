"""工具插件 - 内容批量分发引流。

把 tools/marketing/distribute.py 的核心能力包装成插件，供 PluginManager/GUI 发现调用。
真正的执行逻辑在 tools/marketing/distribute.py（唯一真源），本插件只做薄封装。
"""
import os
import sys
from pathlib import Path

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


class ContentDistributorTool(ToolPlugin):
    """内容批量分发引流工具"""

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

    def execute(self, page=None, **kwargs) -> dict:
        config_path = str(kwargs.get("config_path") or "").strip()
        if not config_path or not Path(config_path).exists():
            return {"success": False, "error": f"配置文件不存在：{config_path}"}
        p = Path(config_path)
        if not p.is_absolute():
            p = BASE_DIR / p

        import io
        import contextlib
        import json
        sys.path.insert(0, str(BASE_DIR / "tools" / "marketing"))
        try:
            import distribute as D
        except Exception as e:
            return {"success": False, "error": f"加载分发核心失败：{type(e).__name__}: {e}"}

        execute = bool(kwargs.get("execute", False))
        buf = io.StringIO()
        try:
            with contextlib.redirect_stdout(buf):
                cfg = D.load_config(p)
                content = cfg.get("content") or {}
                platforms = cfg.get("platforms") or []
                if not execute:
                    tasks = [D.build_task(content, pl) for pl in platforms]
                    return {"success": True, "mode": "dry-run",
                            "message": f"预览 {len(platforms)} 个平台的发布任务（未执行）",
                            "tasks": tasks}
                out_dir = BASE_DIR / "data" / "marketing"
                reports = []
                for i, pl in enumerate(platforms, 1):
                    rep = D.execute_platform(content, pl, i, out_dir,
                                             no_gateway=bool(kwargs.get("no_gateway", False)),
                                             max_steps=int(kwargs.get("max_steps", 12)))
                    reports.append(rep)
                ok_n = sum(1 for r in reports if r.get("ok"))
                return {"success": ok_n == len(reports) and ok_n > 0,
                        "mode": "execute", "total": len(reports), "succeeded": ok_n,
                        "results": reports,
                        "message": f"分发完成：{ok_n}/{len(reports)} 个平台成功"}
        except Exception as e:
            return {"success": False, "error": f"分发执行失败：{type(e).__name__}: {e}",
                    "raw": buf.getvalue()[-500:]}

    def on_load(self):
        logger.info(f"工具已加载: {self.get_name()}")
