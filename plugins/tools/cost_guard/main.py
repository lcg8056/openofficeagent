"""
省成本引擎工具 - 让用户看到"省钱"效果
======================================
- stats: 查询成本统计（调用次数/缓存命中率/本地路由率/预估节省 token）
- clear: 清空统计
- route: 判断一个任务走本地还是云端（返回建议）
- cache_info: 缓存规模
核心逻辑在 core/cost_guard.py（CostGuard），本插件是它的 Agent 接口。
"""

import os
import sys

BASE_DIR = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(
    os.path.abspath(__file__)))))
if BASE_DIR not in sys.path:
    sys.path.insert(0, BASE_DIR)

from sdk.plugin_base import ToolPlugin  # noqa: E402
from core.cost_guard import CostGuard  # noqa: E402

try:
    from loguru import logger
except ImportError:
    import logging

    logging.basicConfig(level=logging.INFO)
    logger = logging.getLogger("openofficeagent")


class CostGuardTool(ToolPlugin):
    """省成本引擎接口"""

    def __init__(self):
        self.config: dict = {}
        self._guard: CostGuard = None  # 由 main.py 注入共享实例

    def get_name(self) -> str:
        return "cost_guard"

    def get_version(self) -> str:
        return "1.0.0"

    def get_description(self) -> str:
        return """
省成本引擎：统计并优化 LLM token 消耗（用户的钱）。
- stats: 查询成本报告（总调用/缓存命中率/本地路由率/预估节省 token）
- route: 判断任务建议走本地小模型还是云端大模型（参数 task 必填）
- clear: 清空统计
- cache_info: 缓存规模
适合场景：用户关心 token 成本时；Agent 决策是否值得调用云端时。
"""

    def get_parameters_schema(self) -> dict:
        return {
            "type": "object",
            "properties": {
                "action": {"type": "string", "description": "stats/route/clear/cache_info",
                           "enum": ["stats", "route", "clear", "cache_info"]},
                "task": {"type": "string", "description": "要路由判断的任务描述（route 用）"},
            },
            "required": ["action"],
        }

    def _g(self) -> CostGuard:
        if self._guard is None:
            self._guard = CostGuard()
        return self._guard

    def execute(self, page, **kwargs) -> dict:
        action = (kwargs.get("action") or "").strip().lower()
        g = self._g()

        if action == "stats":
            r = g.report()
            return {"success": True, "stats": r,
                    "message": (f"成本报告：总调用 {r['total_calls']} · 缓存命中率 "
                                f"{r['cache_hit_rate']}% · 本地路由 {r['local_ratio']}% · "
                                f"预估节省 {r['tokens_saved_est']} token")}

        if action == "route":
            task = (kwargs.get("task") or "").strip()
            if not task:
                return {"success": False, "error": "缺少 task 参数"}
            decision = g.route(task)
            reason = "简单任务，建议本地小模型（免费）" if decision == "local" else \
                "复杂任务，建议云端大模型（更聪明）"
            return {"success": True, "route": decision, "reason": reason,
                    "message": f"任务「{task[:30]}」→ {decision}（{reason}）"}

        if action == "clear":
            g.reset_stats()
            return {"success": True, "message": "成本统计已清空"}

        if action == "cache_info":
            try:
                col = g._get_collection()
                count = col.count() if col != "memory" else 0
            except Exception:
                count = 0
            return {"success": True, "cache_entries": count,
                    "message": f"语义缓存 {count} 条（目录: {g.cache_dir}）"}

        return {"success": False, "error": f"未知操作: {action}（应为 stats/route/clear/cache_info）"}

    def on_load(self):
        logger.info("省成本引擎工具已加载（为用户省钱）")
