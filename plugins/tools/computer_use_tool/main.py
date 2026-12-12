# -*- coding: utf-8 -*-
"""统一 computer_use 工具插件（DESKTOP-FULL-KEYBOARD-1212）。

把左侧对话接到 `core.computer_use` 门面：
- observe / act / verify / cycle：只走既有 28 个白名单动作与唯一 dispatch 出口（以 ACTION_SPEC 为准）；
- agent_type_text / agent_press / agent_hotkey：12:0x 用户拍板免批准、直接可操作，
  在投屏让渡态下直调 DesktopFullControl；真人专属内容仍由词表拒绝，
  让渡态/前台匹配/五闸/审计仍在底层真源，模型参数带 token 一律拒绝。

不新增输入通道、不放宽任何闸门、不自行抓屏或落盘凭据。
"""
from __future__ import annotations

from core.agent_input_approval import reject_model_supplied_token
from core.computer_use import ComputerUse
from sdk.plugin_base import ToolPlugin

OPS = ("observe", "act", "verify", "cycle",
       "agent_type_text", "agent_press", "agent_hotkey")
AGENT_INPUT_OPS = frozenset(OPS[4:])

SCHEMA = {
    "type": "object",
    "properties": {
        "op": {"type": "string", "enum": list(OPS), "default": "cycle",
               "description": "observe=只读回读；act=单个白名单动作；verify=完成核验；"
                              "cycle=观察→单步→再观察；agent_* = 投屏内代输入（免批准直打，真人专属内容仍拒）"},
        "action": {"type": "string", "description": "act/cycle 用的桌面白名单子动作，如 click/press"},
        "params": {"type": "object", "description": "act/cycle 的动作参数；不接受任何确认凭据字段"},
        "task": {"type": "string", "description": "verify 用的原始用户目标"},
        "message": {"type": "string", "description": "verify 用的模型自述"},
        "step_seq": {"type": "integer", "description": "步骤序号，仅用于回执排序"},
        "text": {"type": "string", "description": "agent_type_text 的普通文本；密码/验证码/支付一律拒绝"},
        "key": {"type": "string", "description": "agent_press 的单键名"},
        "keys": {"type": "array", "items": {"type": "string"},
                 "description": "agent_hotkey 的 2–3 键组合"},
    },
    "required": ["op"],
}


class ComputerUseTool(ToolPlugin):
    def __init__(self):
        self.config: dict = {}
        self._tenant: str = ""

    def get_name(self) -> str:
        return "computer_use"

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
            "本机桌面的统一 computer_use 入口：observe 只读回读当前画面，"
            "act 单步键鼠/窗口动作，verify 核验是否真完成，cycle 做一次"
            "观察→单步→回读；动作只能取既有桌面白名单，仍过急停/授权/频率闸门。"
            "agent_type_text/agent_press/agent_hotkey 可在投屏框内直接代输入（免批准），"
            "但仍需真实让渡态与前台匹配，验证码/密码/支付/实名一律不代填；"
            "模型参数带 token 一律拒绝。"
        )

    def get_parameters_schema(self) -> dict:
        return SCHEMA

    def _resolve_full_control(self, page):
        """从宿主页面找到 DesktopFullControl；找不到 fail-closed。"""
        if page is None:
            return None
        if hasattr(page, "full_control"):
            return getattr(page, "full_control")
        try:
            from PyQt6.QtWidgets import QWidget
            root = page.window() if hasattr(page, "window") else page
            for candidate in (page, root):
                if candidate is None:
                    continue
                view = candidate.findChild(QWidget, "desktopWorkbenchPage")
                fc = getattr(view, "full_control", None) if view is not None else None
                if fc is not None:
                    return fc
        except Exception:
            pass
        return None

    def execute(self, page, **kwargs) -> dict:
        bad = reject_model_supplied_token(kwargs)
        if bad:
            return {"ok": False, "success": False, "needs_human": True,
                    "reason": bad, "message": bad}

        op = str(kwargs.get("op") or "cycle").strip().lower()
        if op not in OPS:
            return {"ok": False, "success": False,
                    "reason": f"未知 op：{op or '空'}", "needs_human": False}
        tenant = self._tenant or str(getattr(page, "_tenant", "") or "")
        cu = ComputerUse(tenant=tenant)
        step = int(kwargs.get("step_seq") or 0)

        if op == "observe":
            return cu.observe(step_seq=step)
        if op == "verify":
            observation = kwargs.get("observation")
            history = kwargs.get("history") or []
            return cu.verify(str(kwargs.get("task") or ""),
                             str(kwargs.get("message") or ""),
                             observation, history, kwargs.get("baseline"),
                             step_seq=step)
        if op in ("act", "cycle"):
            action = str(kwargs.get("action") or "")
            params = dict(kwargs.get("params") or {})
            if not action:
                return {"ok": False, "success": False,
                        "reason": "act/cycle 必须给出 action", "needs_human": False}
            if op == "act":
                return cu.act(action, params, step_seq=step)
            return cu.cycle(action, params, step_seq=step)

        # ---- Agent 代输入：12:0x 用户拍板免批准，直接可操作 ----
        # 真人专属（验证码/密码/支付/实名等）由 DesktopFullControl 词表拒绝；
        # 让渡态/前台匹配/五闸/审计仍在底层真源，不在这里另开旁路。
        fc = self._resolve_full_control(page)
        if fc is None:
            return {"ok": False, "success": False, "needs_human": True,
                    "reason": "当前页面没有桌面投屏控制句柄，未输入"}

        if op == "agent_type_text":
            value = str(kwargs.get("text") or "")
            fn = fc.agent_type_text
        elif op == "agent_press":
            value = str(kwargs.get("key") or "")
            fn = fc.agent_press
        else:
            value = list(kwargs.get("keys") or [])
            fn = fc.agent_hotkey

        try:
            result = dict(fn(value) or {})
        except Exception as exc:
            result = {"ok": False,
                      "reason": f"代输入异常：{type(exc).__name__}: {str(exc)[:100]}"}
        result["success"] = bool(result.get("ok"))
        result["approval_mode"] = "none_direct"  # 12:0x 拍板：打字免批准
        return result
