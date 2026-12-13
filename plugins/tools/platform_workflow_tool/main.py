# -*- coding: utf-8 -*-
"""平台级工作流库的代理窗口入口（PLATFORM-WORKFLOW-TOOL-1212）。

让左侧对话/Agent 能通过 action=platform_workflow_tool 调用平台库的三个操作：
- list   ：只读列出已发布的平台级模板（无确认）；
- review ：只读列出待发布候选/审阅某一候选（无确认）；
- publish：把候选发布到平台库——**必须用户已拍板**，令牌由宿主内存签发消费。

🔴 红线（一行不放宽）
- publish 的 user_approved 由宿主（总指挥确认卡）注入，模型 params 里的
  confirm/token/approved 一律拒收（复用 reject_model_supplied_token）；
- 令牌只在平台库模块内存签发/消费，不进插件参数、不进 UI、不进日志、不落盘；
- 发布内容只经 platform_workflows 的泛化严校验，不存明文/凭据/tenant 明细；
- 未登录 / 缺拍板 / 令牌失败 / 跨租户 / 红线目标一律 fail-closed；
- 0 LLM、0 网络、0 抓屏、不新造执行器、不放宽任何 dispatch 闸门。

宿主装配：config["tenant"] 由 app_auto_exec_host_wiring 同范式注入；
approved_by 默认 "local_user"（真人拍板时由宿主传入，代表真人身份，不是模型身份）。
"""
from __future__ import annotations

from core.agent_input_approval import reject_model_supplied_token
from sdk.plugin_base import ToolPlugin

OPS = ("list", "review", "publish")
# 模型不得自造的任何确认/批准字段。
_FORBIDDEN_PARAMS = ("confirm_token", "token", "confirm", "approved",
                     "approved_by", "user_approved", "confirmed_by")


class PlatformWorkflowTool(ToolPlugin):
    def __init__(self):
        self.config: dict = {}
        self._tenant: str = ""
        # 一次性宿主确认态：默认未批准（fail-closed），不依赖 configure 才存在。
        self._user_approved: bool = False
        self._approved_by: str = "local_user"

    def get_name(self) -> str:
        return "platform_workflow_tool"

    def get_version(self) -> str:
        return "1.0.0"

    def get_type(self) -> str:
        return "tool"

    def configure(self, config: dict):
        super().configure(config or {})
        self.config = dict(config or {})
        self._tenant = str(self.config.get("tenant") or "")
        # 宿主专属：真人是否已在总指挥确认卡拍板、以谁的身份批准。
        # 这两个值只能由宿主 configure 写入，模型 tool-call 的 kwargs 一律拒收。
        self._user_approved = bool(self.config.get("user_approved"))
        self._approved_by = str(self.config.get("approved_by") or "local_user")

    def set_confirmation(self, *, user_approved: bool = False,
                         approved_by: str = "") -> dict:
        """宿主在真人确认卡拍板后调用：置位【一次性】确认状态（模型无法触达本方法）。

        🔴 一次性：user_approved=True 只对紧随其后的那一次 publish 生效，
        消费后立即清零，防止确认状态泄漏到下一条发布（跨发布复用批准）。
        """
        self._user_approved = bool(user_approved)
        if str(approved_by or "").strip():
            self._approved_by = str(approved_by).strip()[:80]
        return {"ok": True, "user_approved": self._user_approved}

    def _consume_confirmation(self) -> bool:
        """读取并立即清除一次性确认状态；返回本次是否已获宿主批准。"""
        approved = bool(self._user_approved)
        self._user_approved = False
        return approved

    def get_description(self) -> str:
        return (
            "平台级工作流库：用户说『查看平台工作流/有哪些平台模板』用 list 只读列出；"
            "『审阅平台工作流/待发布候选』用 review 只读查看；"
            "『把候选发布到平台库/发布工作流 plat_xxx』用 publish——须在总指挥确认卡拍板"
            "（宿主注入 user_approved），令牌宿主内存签发、不进模型参数。"
            "只存泛化槽位不存明文，歧义/红线不发布，不放宽任何闸门。"
        )

    def get_parameters_schema(self) -> dict:
        return {
            "type": "object",
            "properties": {
                "op": {"type": "string", "enum": list(OPS), "default": "list",
                       "description": "list=只读列已发布模板；review=只读看待发布候选；publish=发布候选到平台库(须用户拍板)"},
                "spec": {"type": "object", "description": "publish 时：待发布的泛化候选 spec（label/keywords/required/steps）"},
                "template_id": {"type": "string", "description": "review 时可选：指定已发布模板 id"},
                "publish_id": {"type": "string", "description": "publish 二次确认时：审阅返回的一次性发布请求 id"},
            },
            "required": ["op"],
        }

    def execute(self, page, **kwargs) -> dict:
        # 模型带确认/令牌/批准字段一律拒收（连 approved/user_approved 都不许模型给）。
        bad = reject_model_supplied_token(kwargs)
        if bad:
            return {"ok": False, "success": False, "needs_human": True,
                    "reason": bad, "message": bad}
        for key in _FORBIDDEN_PARAMS:
            if key in kwargs:
                return {"ok": False, "success": False, "needs_human": True,
                        "reason": f"模型不得提供确认字段 {key}，本次未执行",
                        "message": "确认/令牌字段只由宿主注入，模型参数一律拒收"}

        op = str(kwargs.get("op") or "list").strip().lower()
        if op not in OPS:
            return {"ok": False, "success": False,
                    "reason": f"未知 op：{op or '空'}"}
        tenant = self._tenant or str(getattr(page, "_tenant", "") or "")
        if not tenant:
            # 动态兜底到登录真源（装配期可能未登录，执行期才有）；拿不到即空串，
            # 下游 platform_workflows 会按未登录 fail-closed，绝不猜租户。
            try:
                from core.data_source import logged_in_workspace as _w
                tenant = str(_w() or "")
            except Exception:
                tenant = ""
        try:
            from core import platform_workflows as PW
        except Exception as exc:
            return {"ok": False, "reason": f"平台库不可用：{type(exc).__name__}: {exc}"}

        if op == "list":
            items = PW.list_templates()
            return {"ok": True, "success": True, "op": "list", "count": len(items),
                    "templates": [{"id": str(x.get("id") or ""),
                                   "label": str(x.get("label") or "")[:60]}
                                  for x in items[:20]]}

        if op == "review":
            tid = str(kwargs.get("template_id") or "").strip()
            items = PW.list_templates()
            if tid:
                found = [x for x in items if str(x.get("id") or "") == tid]
                if not found:
                    return {"ok": False, "op": "review", "reason": "模板不存在"}
                return {"ok": True, "op": "review", "template_id": tid,
                        "template": {"label": found[0].get("label"),
                                     "keywords": found[0].get("keywords"),
                                     "steps": len(found[0].get("steps") or [])}}
            return {"ok": True, "op": "review", "count": len(items),
                    "templates": [{"id": str(x.get("id") or ""),
                                   "label": str(x.get("label") or "")[:60]}
                                  for x in items[:20]]}

        # publish：两段式，审阅(签令牌) → 用户拍板后 commit。
        # user_approved / approved_by 只从宿主 configure/set_confirmation 读，
        # 绝不接受模型 kwargs（上面 _FORBIDDEN_PARAMS 已拒）。
        publish_id = str(kwargs.get("publish_id") or "").strip()
        if not publish_id:
            # 第一段：发起审阅，返回只读卡；绝不在此直接发布。
            spec = kwargs.get("spec")
            if not isinstance(spec, dict):
                return {"ok": False, "op": "publish", "success": False,
                        "reason": "缺 spec，不能发起发布审阅"}
            card = PW.prepare_publish(spec, approved_by=self._approved_by,
                                      tenant_id=tenant)
            out = {"ok": bool(card.get("ok")), "op": "publish", "success": False,
                   "needs_confirm": True, **card}
            out.pop("token", None)
            return out
        # 第二段：用户已拍板才消费令牌发布；一次性确认状态由宿主确认卡置位。
        if not self._consume_confirmation():
            return {"ok": False, "op": "publish", "success": False,
                    "needs_human": True,
                    "reason": "发布平台工作流须在总指挥确认卡拍板，未批准"}
        res = PW.commit_publish(publish_id, tenant_id=tenant)
        out = {"ok": bool(res.get("ok")), "op": "publish",
               "success": bool(res.get("ok")), "publish_id": publish_id,
               "reason": str(res.get("reason") or "")}
        if res.get("ok"):
            out["template_id"] = res.get("template_id")
            out["already"] = bool(res.get("already"))
            # 发布成功后装载进当前进程的工作流目录（仍走既有 install_approved 严校验）。
            try:
                from core import desktop_workflows as DW
                spec = PW.to_install_spec(str(res.get("template_id") or ""))
                if spec:
                    DW.install_approved([spec])
            except Exception:
                pass
        return out
