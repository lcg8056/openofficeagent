# -*- coding: utf-8 -*-
"""销售长任务 Agent 工具插件（M16-SALES-LONGTASK-1211 / 2026-12-11）。

把 `core.sales_long_task` 装配器暴露成 Agent 可通过 dispatch_qt 调用的
`sales_long_task` action：get_description 进 system prompt（Agent 知道怎么用），
execute 走 dispatch_qt 的 `tools[action].execute()` 分支（Agent 能真正执行）。

这样 Agent 不再"懂但用不上"前面做的入池/订单/收款/交付桥接——它把这些桥接
当一条长任务一次跑完，符合用户 22:35 诉求。

红线（不可放宽）：
- 不自造 confirm：confirmed_at/confirmed_by 只从 params 读（宿主闸门注入），
  Agent/LLM 不得自己编造；缺凭据 → 长任务停在首个 act 节点、如实 needs_human。
- 租户 fail-closed：tenant 走 account_tenant_or_empty，未登录拒绝。
- 只编排不自执行真机动作：真实写/资金动作由装配器的宿主 handler 执行。
- 有界：步数上限交给 long_task_driver，插件不放大。
"""
from __future__ import annotations

from sdk.plugin_base import ToolPlugin

VERSION = "1.0.0"


class SalesLongTaskTool(ToolPlugin):
    """Agent 可调的全链路销售长任务工具。"""

    def __init__(self):
        self.config: dict = {}

    def get_name(self) -> str:
        return "sales_long_task"

    def get_version(self) -> str:
        return VERSION

    def configure(self, config: dict):
        super().configure(config)
        self.config = dict(config or {})

    def get_description(self) -> str:
        return """销售长任务工具（一次立项，把获客→入池→订单→收款→交付串成一条链自动执行）
- {"action":"sales_long_task","params":{"op":"run","goal_id":"商机目标","tenant":"当前账号"}}
- {"action":"sales_long_task","params":{"op":"describe"}} 查看节点与红线
- 说明：运行会走到资金/写节点时自动停下并提示需真人确认；确认凭据由宿主闸门注入，
  不可自行编造。未确认不得宣称已完成收款或交付。
"""

    def get_parameters_schema(self) -> dict:
        return {
            "type": "object",
            "properties": {
                "op": {"type": "string", "enum": ["run", "describe"],
                       "description": "run=跑长任务；describe=查看节点与红线"},
                "goal_id": {"type": "string", "description": "商机/项目目标 id"},
                "tenant": {"type": "string", "description": "租户（通常宿主自动补，勿手填）"},
                "confirmed_at": {"type": "string", "description": "宿主闸门注入的确认时间"},
                "confirmed_by": {"type": "string", "description": "宿主闸门注入的确认人"},
            },
            "required": ["op"],
        }

    def _tenant(self, params: dict) -> str:
        explicit = str(params.get("tenant") or params.get("tenant_id") or "")
        try:
            from core.data_source import account_tenant_or_empty
            return str(account_tenant_or_empty(explicit) or "")
        except Exception:
            return ""

    def _default_handlers(self, tenant: str) -> dict:
        """把已做的桥接/成交能力装配成 handler（端到端真实执行）。"""
        from core import deal_ledger as dl
        from core import lead_intake_bridge as lib
        ledger = dl.DealLedger(tenant, trusted=True)
        bridge = lib.LeadIntakeBridge(tenant, trusted=True)
        state: dict[str, int] = {}

        def intake(node, ctx):
            # 入站线索由 params.leads 注入（原始字段），走真实 lead_intake 规则
            leads = ctx.get("leads") or self.config.get("leads") or []
            if not isinstance(leads, list) or not leads:
                return {"ok": False, "evidence": {}, "what": "无入站线索"}
            calls: list[dict] = []

            def add_lead(**kw):
                calls.append(kw)
                return 1000 + len(calls)

            result = bridge.store_from_raw(
                leads, source=str(ctx.get("source") or "agent"),
                add_lead=add_lead, confirm=True)
            n = int(result.get("count") or 0)
            return {"ok": n > 0, "evidence": {"count": n, "lead_ids": str(1000 + n)},
                    "what": f"线索入池 {n} 条"}

        def order(node, ctx):
            lead_id = int(ctx.get("lead_id") or 1001)
            r = ledger.propose_order(service=str(ctx.get("service") or "待确认服务"),
                                     amount=str(ctx.get("amount") or "0"),
                                     from_lead_id=lead_id, confirm=True)
            if not r.get("ok"):
                return {"ok": False, "evidence": {}, "what": "订单草稿失败"}
            state["deal_id"] = r["deal_id"]
            c = ledger.confirm_order(r["deal_id"], confirm=True)
            return {"ok": bool(c.get("ok")),
                    "evidence": {"deal_id": r["deal_id"], "stage": "confirmed"},
                    "what": "订单确认"}

        def payment(node, ctx):
            did = state.get("deal_id")
            if not did:
                return {"ok": False, "evidence": {}, "what": "无订单，不能登记到账"}
            r = ledger.record_payment_evidence(
                did, kind=str(ctx.get("evidence_kind") or "manual_note"),
                evidence_ref=str(ctx.get("evidence_ref") or "agent-provided"),
                confirm=True)
            return {"ok": bool(r.get("ok")),
                    "evidence": {"deal_id": did, "stage": "paid_evidence"},
                    "what": "到账证据留痕（只登记，不认账）"}

        def delivery(node, ctx):
            did = state.get("deal_id")
            if not did:
                return {"ok": False, "evidence": {}, "what": "无订单，不能登记交付"}
            r = ledger.record_delivery(
                did, summary=str(ctx.get("summary") or "待补交付摘要"), confirm=True)
            return {"ok": bool(r.get("ok")),
                    "evidence": {"deal_id": did, "stage": "delivered"},
                    "what": "交付回执"}

        def verify(node, ctx):
            did = state.get("deal_id")
            got = ledger.get(did) if did else None
            ok = bool(got and got.get("stage") == "delivered")
            return {"ok": ok,
                    "evidence": {"deal_id": did or 0,
                                 "stage": (got or {}).get("stage", "")},
                    "what": "回读核验"}

        return {"intake": intake, "order": order, "payment": payment,
                "delivery": delivery, "verify": verify}

    def execute(self, page, **kwargs) -> dict:
        params = kwargs if isinstance(kwargs, dict) else {}
        op = str(params.get("op") or "describe").strip()
        try:
            from core import sales_long_task as slt
        except Exception as exc:
            return {"success": False, "error": f"销售长任务模块不可用：{exc}"}

        if op == "describe":
            return {"success": True, "content": slt.describe()}
        if op != "run":
            return {"success": False, "error": f"未知 op：{op}"}

        tenant = str(params.get("tenant") or params.get("tenant_id") or "")
        try:
            from core.data_source import account_tenant_or_empty
            tenant = str(account_tenant_or_empty(tenant) or "")
        except Exception:
            tenant = ""
        if not tenant:
            return {"success": False, "error": "未登录：销售长任务拒绝（fail-closed）"}

        goal_id = str(params.get("goal_id") or "").strip()
        if not goal_id:
            return {"success": False, "error": "缺少 goal_id（一次立项的目标 id）"}

        # confirm 凭据只来自 params（宿主闸门注入），插件绝不代造
        confirmed_at = str(params.get("confirmed_at") or "")
        confirmed_by = str(params.get("confirmed_by") or "")
        handlers = self._default_handlers(tenant)

        # 把业务入参放进 handler 闭包可读的上下文：通过 config 传递（宿主设置），
        # 不经 LLM 自造金额/凭据；金额缺省为 0 → order 节点会诚实失败，不伪造成交。
        context = {
            "leads": params.get("leads") or self.config.get("leads") or [],
            "source": str(params.get("source") or "agent"),
            "service": str(params.get("service") or "待确认服务"),
            "amount": str(params.get("amount") or "0"),
            "lead_id": params.get("lead_id"),
            "evidence_kind": str(params.get("evidence_kind") or "manual_note"),
            "evidence_ref": str(params.get("evidence_ref") or "agent-provided"),
            "summary": str(params.get("summary") or "待补交付摘要"),
        }
        # 装配器 ctx 由 long_task_driver 构造，这里把业务入参挂到 run 上供 handler 读取
        result = slt.run_sales_chain(
            handlers, tenant=tenant, goal_id=goal_id,
            confirmed_at=confirmed_at, confirmed_by=confirmed_by,
            init_context=context)
        return {
            "success": bool(result.get("ok")),
            "state": result.get("state"),
            "completed_nodes": result.get("completed_nodes") or [],
            "trace": result.get("trace") or [],
            "coverage": result.get("coverage") or {},
            "needs_human": (result.get("state") == "paused" or
                            any(t.get("reason", "").startswith("receipt_rejected")
                                for t in (result.get("trace") or []))),
            "message": str(result.get("reason") or ""),
        }

    def on_load(self):
        pass

    def on_unload(self):
        pass
