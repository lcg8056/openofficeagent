# -*- coding: utf-8 -*-
"""左侧对话可见的本机自主执行工具插件（DESKTOP-AUTO-EXEC-1212）。

把口语目标经 `core.desktop_autonomous_executor` 编译成候选步骤并逐步执行：
- plan：只决策+生成候选步骤（新建/改写/迁移），不执行、不签令牌，供审阅；
- run ：按候选步骤执行，本机纯操作由宿主预签令牌，高危/需真人即停住。

红线（一行不放宽）：
- 宿主必须显式注入 authorize（本会话已授权本机自主执行）与 token_factory，
  未注入则全部 fail-closed 转人工；模型参数带 token 一律拒收。
- 唯一出口仍是 desktop_tool_runtime.dispatch；本插件不新造执行器、不绕过闸门。
- 真人专属/外发/资金/发布/不可逆/身份冒用不自动执行；云端产出只作候选。
- 不联网、不自行抓屏、不落盘凭据、0 LLM（本插件自身）。
"""
from __future__ import annotations

from core.agent_input_approval import reject_model_supplied_token
from core.desktop_autonomous_executor import DesktopAutonomousExecutor
from sdk.plugin_base import ToolPlugin

OPS = ("plan", "run")

SCHEMA = {
    "type": "object",
    "properties": {
        "op": {"type": "string", "enum": list(OPS), "default": "plan",
               "description": "plan=只生成候选步骤供审阅；run=按候选步骤逐步执行并回执"},
        "goal": {"type": "string", "description": "用户的口语目标"},
        "kind": {"type": "string", "enum": ["create", "edit", "migrate", ""],
                 "description": "可选：显式指定新建/改写/迁移，缺省由目标语义判定"},
        "app_path": {"type": "string", "description": "可选：目标程序绝对路径(.exe)"},
        "target": {"type": "string", "description": "可选：待改写文件路径"},
        "src": {"type": "string", "description": "可选：迁移来源路径/目录"},
        "dst": {"type": "string", "description": "可选：迁移目标路径"},
        "max_steps": {"type": "integer", "description": "可选：最多执行步数，默认12"},
    },
    "required": ["op", "goal"],
}


class AppAutoExecTool(ToolPlugin):
    def __init__(self):
        self.config: dict = {}
        self._tenant: str = ""

    def get_name(self) -> str:
        return "app_auto_exec_tool"

    def get_version(self) -> str:
        return "1.0.0"

    def get_type(self) -> str:
        return "tool"

    def configure(self, config: dict):
        super().configure(config or {})
        self.config = dict(config or {})
        self._tenant = str(self.config.get("tenant") or "")

    def get_description(self) -> str:
        return (
            "本机软件自主执行：把一句话目标拆成候选步骤（新建/改写/迁移），"
            "按任务复杂度决定本机直做还是交云端拆解；启动/打开/复制/写文本本机免批准，"
            "但登录支付/验证码实名/外发/发布/删除一律停住请真人确认。"
            "plan 只出候选步骤供审阅，run 才逐步执行并回读核验。"
        )

    def get_parameters_schema(self) -> dict:
        return SCHEMA

    def execute(self, page, **kwargs) -> dict:
        bad = reject_model_supplied_token(kwargs)
        if bad:
            return {"ok": False, "success": False, "needs_human": True,
                    "reason": bad, "message": bad}
        op = str(kwargs.get("op") or "plan").strip().lower()
        if op not in OPS:
            return {"ok": False, "success": False,
                    "reason": f"未知 op：{op or '空'}", "needs_human": False}

        # 宿主注入：授权判定 + 令牌工厂；没有注入就 fail-closed（插件不自造令牌）。
        authorize = getattr(page, "desktop_auto_authorize", None) or self.config.get("authorize")
        token_factory = getattr(page, "desktop_auto_token_factory", None) or self.config.get("token_factory")
        tenant = self._tenant or str(getattr(page, "_tenant", "") or "")

        ex = DesktopAutonomousExecutor(
            tenant=tenant, authorize=authorize if callable(authorize) else None,
            token_factory=token_factory if callable(token_factory) else None)
        goal = str(kwargs.get("goal") or "")
        flow = {k: kwargs[k] for k in ("kind", "app_path", "target", "src", "dst")
                if kwargs.get(k)}
        if op == "plan":
            out = ex.plan(goal, **flow)
        else:
            out = ex.run(goal, max_steps=int(kwargs.get("max_steps") or 12), **flow)
        out["success"] = bool(out.get("ok")) or (op == "plan" and bool(out.get("executable")))
        return out
