# -*- coding: utf-8 -*-
"""可选工作流编排插件（langgraph，2026-12-09）。

边界（不可放宽）：
- 只把【硬编码白名单模板】编成步骤计划，不执行任何宿主动作，不调用工具、不发消息；
- 中断点只是把"需要真人确认"这个状态如实返回给宿主，由现有确认卡处理；
- 图状态只在内存、按 tenant 隔离、有上限；不落盘、不跨设备、不常驻后台；
- 缺 langgraph 时 fail-closed 报 needs_dependency，不降级成自写循环。
"""
from __future__ import annotations

import threading
import time
import uuid
from collections import OrderedDict
from typing import Any, TypedDict

from sdk.plugin_base import ToolPlugin

_ACTIONS = ("describe", "list_templates", "plan", "resume")

# 每个 step 只描述"宿主应做什么"，不携带可执行代码、不自动执行。
_TEMPLATES: dict[str, dict] = {
    "readonly_report": {
        "label": "只读巡检报告",
        "steps": [
            {"id": "S1", "host_action": "desktop_tool", "params": {"action": "capture_screen"},
             "confirm": False, "readback": True},
            {"id": "S2", "host_action": "desktop_tool", "params": {"action": "switch_app",
             "title_contains": "{window}"}, "confirm": False, "readback": True},
            {"id": "S3", "host_action": "desktop_tool", "params": {"action": "capture_screen"},
             "confirm": False, "readback": True},
        ],
    },
    "form_draft": {
        "label": "表单草稿（只填不提交）",
        "steps": [
            {"id": "S1", "host_action": "desktop_tool", "params": {"action": "switch_app",
             "title_contains": "{window}"}, "confirm": False, "readback": True},
            {"id": "S2", "host_action": "desktop_tool", "params": {"action": "uia_inspect_controls",
             "window_title_contains": "{window}"}, "confirm": False, "readback": False},
            {"id": "S3", "host_action": "desktop_tool", "params": {"action": "uia_set_control_text",
             "window_title_contains": "{window}", "control_name": "{field}"},
             "confirm": True, "readback": True},
        ],
    },
    "readonly_web_check": {
        "label": "网页只读核对",
        "steps": [
            {"id": "S1", "host_action": "browser_kit", "params": {"action": "navigate",
             "url": "{url}"}, "confirm": False, "readback": True},
            {"id": "S2", "host_action": "browser_kit", "params": {"action": "read"},
             "confirm": False, "readback": True},
        ],
    },
}

_THREADS: "OrderedDict[str, dict]" = OrderedDict()
_THREAD_LOCK = threading.RLock()


class FlowState(TypedDict, total=False):
    template: str
    params: dict
    steps: list[dict]
    status: str
    decision: str
    needs_human: bool
    tenant: str


def _ensure_langgraph():
    try:
        from langgraph.graph import END, StateGraph  # type: ignore
        from langgraph.checkpoint.memory import InMemorySaver  # type: ignore
        from langgraph.types import Command  # type: ignore
        return END, StateGraph, InMemorySaver, Command, ""
    except Exception as exc:
        return None, None, None, None, (
            f"{type(exc).__name__}: {str(exc)[:160]}"
            "；请安装可选依赖：pip install -r requirements-optional.txt")


def _expand(value: Any, params: dict) -> Any:
    if isinstance(value, str):
        out = value
        for key, val in params.items():
            out = out.replace("{" + str(key) + "}", str(val)[:300])
        return out
    if isinstance(value, list):
        return [_expand(v, params) for v in value]
    if isinstance(value, dict):
        return {k: _expand(v, params) for k, v in value.items()}
    return value


def _prepare(state: FlowState) -> dict:
    tpl = _TEMPLATES.get(str(state.get("template") or "")) or {}
    raw_steps = tpl.get("steps") or []
    steps = []
    for step in raw_steps:
        s = dict(step)
        s["params"] = _expand(s.get("params") or {}, state.get("params") or {})
        s["state"] = "planned"
        steps.append(s)
    # interrupt_before 停在 confirm_node 之前；此处先把状态标成待确认，
    # 让宿主拿到的 plan 结果如实反映"需要真人拍板"，不假装已经确认。
    return {"steps": steps, "status": "awaiting_confirm", "needs_human": True}


def _confirm(state: FlowState) -> dict:
    # 这个节点不做任何副作用；宿主看到 needs_human 后走既有确认卡。
    return {"status": "awaiting_confirm", "needs_human": True}


def _plan_steps(state: FlowState) -> dict:
    return {"status": "planned", "needs_human": False}


def _finish(state: FlowState) -> dict:
    return {"status": "done", "needs_human": False}


class WorkflowGraphTool(ToolPlugin):
    def __init__(self):
        self.config: dict = {}
        self._max_threads = 32

    def get_name(self) -> str:
        return "workflow_graph_tool"

    def get_version(self) -> str:
        return "1.0.0"

    def configure(self, config: dict):
        super().configure(config or {})
        self.config = dict(config or {})
        try:
            self._max_threads = max(1, min(128, int(self.config.get("max_threads", 32))))
        except Exception:
            self._max_threads = 32

    def get_description(self) -> str:
        return (
            "可选工作流编排（langgraph）：把白名单模板编成可审计步骤计划，"
            "确认节点前中断并交真人确认；只产出计划，不执行宿主动作。"
            "action=describe/list_templates/plan/resume；"
            "plan 传 template+params+tenant，返回 thread_id；"
            "resume 传 thread_id+decision(approve/skip)+tenant。"
            "缺 langgraph 时报 needs_dependency，不降级自写循环。"
        )

    def get_parameters_schema(self) -> dict:
        return {
            "type": "object",
            "properties": {
                "action": {"type": "string", "enum": list(_ACTIONS)},
                "template": {"type": "string", "description": "模板 id（plan 必填）"},
                "params": {"type": "object", "description": "模板占位符参数（plan 必填）"},
                "tenant": {"type": "string", "description": "租户号（plan/resume 必填）"},
                "thread_id": {"type": "string", "description": "resume 目标线程"},
                "decision": {"type": "string", "enum": ["approve", "skip"],
                             "description": "真人确认结果"},
            },
            "required": ["action"],
            "additionalProperties": False,
        }

    def _describe(self) -> dict:
        _, _, _, _, err = _ensure_langgraph()
        return {
            "success": True,
            "dependency": "langgraph",
            "available": not err,
            "error": err,
            "templates": {k: v["label"] for k, v in _TEMPLATES.items()},
            "executes_host_actions": False,
            "replaces_agent_runtime": False,
            "state_store": "memory_only_tenant_isolated",
        }

    @staticmethod
    def _tenant(value: object) -> str:
        t = str(value or "").strip()
        if not t or t in ("local", "__default__"):
            return ""
        return t

    @staticmethod
    def _remember(thread_id: str, record: dict, max_threads: int) -> None:
        with _THREAD_LOCK:
            _THREADS[thread_id] = record
            _THREADS.move_to_end(thread_id)
            while len(_THREADS) > max_threads:
                _THREADS.popitem(last=False)

    def _plan(self, template: str, params: dict, tenant: str) -> dict:
        END, StateGraph, InMemorySaver, _Command, err = _ensure_langgraph()
        if err:
            return {"success": False, "blocked_by": "needs_dependency",
                    "error": err, "install": "pip install -r requirements-optional.txt"}
        tpl = _TEMPLATES.get(str(template or ""))
        if not tpl:
            return {"success": False, "blocked_by": "unknown_template",
                    "error": "未知模板：" + str(template or "空")}
        params = dict(params or {})
        if not isinstance(params, dict) or len(params) > 20:
            return {"success": False, "blocked_by": "invalid_params",
                    "error": "params 必须是对象且最多 20 项"}
        graph = StateGraph(FlowState)
        graph.add_node("prepare", _prepare)
        graph.add_node("confirm_node", _confirm)
        graph.add_node("plan_steps", _plan_steps)
        graph.add_node("finish", _finish)
        graph.set_entry_point("prepare")
        graph.add_edge("prepare", "confirm_node")
        graph.add_edge("confirm_node", "plan_steps")
        graph.add_edge("plan_steps", "finish")
        graph.add_edge("finish", END)
        app = graph.compile(checkpointer=InMemorySaver(), interrupt_before=["confirm_node"])
        thread_id = f"{tenant}:{uuid.uuid4().hex[:12]}"
        initial: FlowState = {"template": str(template), "params": params,
                              "tenant": tenant, "status": "created"}
        try:
            snapshot = app.invoke(initial, config={"configurable": {"thread_id": thread_id}})
        except Exception as exc:
            return {"success": False, "blocked_by": "graph_error",
                    "error": f"{type(exc).__name__}: {str(exc)[:160]}"}
        self._remember(thread_id, {"app": app, "tenant": tenant,
                                   "created": time.time()}, self._max_threads)
        state = dict(snapshot or {})
        return {
            "success": True,
            "thread_id": thread_id,
            "status": state.get("status", "awaiting_confirm"),
            "steps": [],
            "pending_confirm": bool(state.get("needs_human")),
            "needs_human": bool(state.get("needs_human")),
            "hint": "确认节点已中断；宿主按既有确认卡处理后调用 resume。",
        }

    def _resume(self, thread_id: str, decision: str, tenant: str) -> dict:
        END, StateGraph, InMemorySaver, Command, err = _ensure_langgraph()
        if err:
            return {"success": False, "blocked_by": "needs_dependency", "error": err}
        if decision not in ("approve", "skip"):
            return {"success": False, "blocked_by": "invalid_params",
                    "error": "decision 只能是 approve 或 skip"}
        with _THREAD_LOCK:
            record = _THREADS.get(str(thread_id) or "")
        if not record or str(record.get("tenant") or "") != tenant:
            return {"success": False, "blocked_by": "thread_not_found",
                    "error": "线程不存在或租户不匹配"}
        try:
            snapshot = record["app"].invoke(
                Command(resume={"decision": decision}),
                config={"configurable": {"thread_id": thread_id}})
        except Exception as exc:
            return {"success": False, "blocked_by": "graph_error",
                    "error": f"{type(exc).__name__}: {str(exc)[:160]}"}
        state = dict(snapshot or {})
        return {
            "success": True,
            "thread_id": thread_id,
            "status": state.get("status", "planned"),
            "steps": state.get("steps") or [],
            "decision": decision,
            "executed_host_actions": False,
        }

    def execute(self, page, **kwargs) -> dict:
        action = str(kwargs.get("action") or "").strip()
        if action not in _ACTIONS:
            return {"success": False, "blocked_by": "unknown_action",
                    "error": "未知工作流动作：" + (action or "空")}
        if action in ("plan", "resume"):
            tenant = self._tenant(kwargs.get("tenant"))
            if not tenant:
                return {"success": False, "blocked_by": "tenant_required",
                        "error": "未登录或租户不明，工作流拒绝执行"}
        if action == "describe":
            return self._describe()
        if action == "list_templates":
            return {"success": True, "templates": {k: v["label"] for k, v in _TEMPLATES.items()}}
        if action == "plan":
            return self._plan(str(kwargs.get("template") or ""),
                              kwargs.get("params") or {}, tenant)
        return self._resume(str(kwargs.get("thread_id") or ""),
                            str(kwargs.get("decision") or ""), tenant)
