# -*- coding: utf-8 -*-
"""本机 Office 工具插件（OFFICE-COM-CHANNEL-1212 / 2026-12-12）。

作用：把 `core.office_com_channel` 包装成 Agent 可见的工具，工具名
`office_com_create`，与能力表 adapter_op 一致。左侧对话 LLM 产出
`{"action":"office_com_create","params":{...}}` → AgentEngine.tools →
`dispatch_qt` 的 `if action in tools: tools[action].execute(page, **params)`
自动命中本插件 → 经 tool_registry.invoke 调度 → 本机已装 Office/WPS 生成文件。

🔴 纪律
- 不自带造文件库：真正生成文件的是 core.office_com_channel 调本机 ProgID；
  本插件只做参数归一 + 调度，不 import python-docx/openpyxl 造文件。
- 不自己签发 confirm / 不绕闸门：本能力 risk=write 非外发，闸门已在 dispatch_qt
  顶部用 action 名跑过；这里不二次确认、不改风险判定。
- 参数只从白名单键取（tool_contract.normalize_envelope 的 op_params 透传），
  不 transplant tenant/token 进真源。
- 路径边界：allowed_dirs 由宿主 configure 注入（默认空=允许任意绝对路径的
  用户数据根之外需宿主显式授权）；未配置时通道自身仍拒绝危险目录。
- 返回与 dispatch_qt 兼容结构，四态回执保真；失败如实，不伪造成功。
"""
from __future__ import annotations

import json
import os
from typing import Any

from sdk.plugin_base import ToolPlugin


class OfficeComTool(ToolPlugin):
    def __init__(self):
        self.config: dict = {}
        self.allowed_dirs: list[str] = []

    def get_name(self) -> str:
        return "office_com_create"

    def get_version(self) -> str:
        return "1.0.0"

    def configure(self, config: dict):
        super().configure(config)
        self.config = dict(config or {})
        dirs = self.config.get("allowed_dirs") or []
        self.allowed_dirs = [str(d) for d in dirs if d]

    def get_description(self) -> str:
        return (
            "用你电脑上已安装的 Office 套件（Word/Excel，经 COM；本机装的是 WPS 也能用）"
            "创建带内容的 Word/Excel 文件。传 op_params：for=word|excel, path=绝对路径, "
            "text=标题, fields=小标题JSON数组, roots=正文JSON数组(word); "
            "sheet/selectors=表头JSON数组/data=行数组(excel)。不自带造文件库，"
            "没装 Office 会如实失败。"
        )

    def get_parameters_schema(self) -> dict:
        return {
            "type": "object",
            "properties": {
                "action": {"type": "string", "enum": ["office_com_create"]},
                "for": {"type": "string", "enum": ["word", "excel"]},
                "path": {"type": "string", "description": "输出绝对路径"},
                "text": {"type": "string", "description": "Word 标题"},
                "fields": {"type": "array", "description": "小标题列表（word）"},
                "roots": {"type": "array", "description": "正文段落列表（word）"},
                "sheet": {"type": "string", "description": "工作表名（excel）"},
                "selectors": {"type": "array", "description": "表头列表（excel）"},
                "data": {"type": "array", "description": "行数据（excel）"},
            },
            "required": ["for", "path"],
        }

    @staticmethod
    def _as_list(value: Any) -> list:
        if isinstance(value, list):
            return value
        if isinstance(value, str):
            try:
                parsed = json.loads(value)
                return parsed if isinstance(parsed, list) else []
            except Exception:
                return []
        return []

    def execute(self, page, **kwargs) -> dict:
        from core import tool_contract as TC
        from core import tool_registry as TR
        from core import office_com_channel as OC

        # 兼容 dispatch_qt 两种传参：插件直调(params 顶层) 或 envelope 式 op_params。
        p = dict(kwargs)
        op = p.get("op_params") if isinstance(p.get("op_params"), dict) else p
        app = str(op.get("for") or op.get("app") or "").lower()
        path = str(op.get("path") or "")

        # 租户：未登录 fail-closed，由真源判定；不伪造。
        explicit = str(op.get("tenant") or op.get("tenant_id") or "")
        try:
            from core.data_source import account_tenant_or_empty as _atenant
            tenant = str(_atenant(explicit) or "")
        except Exception:
            tenant = explicit

        allowed = list(self.allowed_dirs)
        if not allowed and os.environ.get("OOA_OFFICE_COM_ALLOWED_DIRS"):
            allowed = [d for d in os.environ["OOA_OFFICE_COM_ALLOWED_DIRS"].split(";") if d]

        def executor(env: dict) -> dict:
            ep = ((env.get("input") or {}).get("op_params") or {})
            eapp = str(ep.get("for") or "").lower()
            return OC.create_document(
                app=eapp, path=str(ep.get("path") or ""), tenant=env.get("tenant", ""),
                title=str(ep.get("text") or ""),
                headings=self._as_list(ep.get("fields")),
                paragraphs=self._as_list(ep.get("roots")),
                sheet=str(ep.get("sheet") or ""),
                headers=self._as_list(ep.get("selectors")),
                data=ep.get("data") or [],
                allowed_dirs=allowed,
            )

        op_params = {
            "for": app, "path": path, "text": str(op.get("text") or ""),
            "fields": self._as_list(op.get("fields")),
            "roots": self._as_list(op.get("roots")),
            "sheet": str(op.get("sheet") or ""),
            "selectors": self._as_list(op.get("selectors")),
            "data": op.get("data") or [],
        }
        env = TC.normalize_envelope({
            "capability": "office_com_create",
            "adapter_op": "office_com_create",
            "host": "internal",
            "state": "issued",
            "intent": str(op.get("intent") or f"用本机 Office 创建 {app} 文件"),
            "input": {"op_params": op_params},
        }, tenant)
        rec = TR.invoke(env, executor=executor)
        ok = bool(rec.get("ok"))
        out = {"success": ok, "tool_receipt": rec}
        if ok:
            ev = rec.get("evidence") or {}
            out["value"] = str(ev.get("path") or "")
            out["path"] = str(ev.get("path") or "")
        else:
            failed = rec.get("failed") or []
            out["error"] = str(failed[0] if failed else rec.get("message") or "创建失败")
        if rec.get("needs_human"):
            out["confirm_required"] = True
        return out

    def on_load(self):
        pass

    def on_unload(self):
        pass
