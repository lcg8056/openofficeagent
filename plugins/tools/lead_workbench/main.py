# -*- coding: utf-8 -*-
"""合规获客工作台插件（对标竞品"拓客采集/好友任务/朋友圈"三件套）。

设计原则
--------
竞品用 iPad 协议 + 群控 + 概率化群发做这三件事；我们**不照搬**，
只把"玩法思路"重做成合规版：计划 → 预览 → 人工确认 → 受控执行。

三个能力：
1. `scout_plan`  —— 拓客采集计划：调用已有 `web_lead_scout` 真源做只读采集，
                    单次上限 + 间隔 + 证据链 + 租户隔离；不发帖、不评论、不接口。
2. `friend_plan` —— 好友任务工作单：用 `im_friend_store` 的验证语模板草拟，
                    复用 `im_contact_lookup.send_request` 的受控发送（仅智聊站内
                    principal 间、服务端成功后才记 pending），**每次一条、必先确认**。
3. `moment_plan` —— 朋友圈工作单：只草拟文案与素材清单，OOA 无朋友圈发布执行器，
                    且发布属高风险，必须人工确认后由用户自己操作。

🔴 硬边界：
- 不碰微信个人号协议 / DLL 注入 / 群控 / 多开；
- 不做批量群发、不做概率化私信关注、不做风控对抗；
- 不自动发布朋友圈；好友申请每次一条且需确认令牌；
- 只做工作单与预览，真正的发送仍走既有闸门（im_risk_policy / delivery_gate /
  board_executor），本插件不绕过。
"""
from __future__ import annotations

import os
from typing import Any

from sdk.plugin_base import ToolPlugin

try:
    from loguru import logger
except ImportError:
    import logging

    logging.basicConfig(level=logging.INFO)
    logger = logging.getLogger("openofficeagent")


MOMENT_TEMPLATES = (
    ("服务通告", "【服务通告】{topic}。有需要的朋友可以私信我了解详情。"),
    ("案例分享", "最近完成了一个 {topic} 的案例，简单记录一下过程和结果。"),
    ("日常互动", "关于 {topic}，大家有什么经验或想法？欢迎交流。"),
)


class LeadWorkbench(ToolPlugin):
    """合规获客工作台：拓客采集 / 好友任务 / 朋友圈，全部走工作单。"""

    def __init__(self) -> None:
        self.config: dict = {}
        self.max_batch: int = 10
        # 真人快速节奏：默认 2 秒/目标（约 30/分钟），不是高速连点。
        self.min_interval: float = 2.0

    def get_name(self) -> str:
        return "lead_workbench"

    def get_version(self) -> str:
        return "1.0.0"

    def get_description(self) -> str:
        return (
            "合规获客工作台：scout_plan（只读线索采集）/ friend_plan（好友申请草稿，"
            "每次一条需确认）/ moment_plan（朋友圈文案草稿，不发布）/ "
            "interact_plan（点赞/关注/评论/私信任务级授权：用户圈定目标≤10，写一次内容，"
            "一次确认后在单个浏览器会话内按真人节奏连续执行；单目标只点一次，"
            "评论/私信内容必须用户提供、系统不编造）。"
            "不碰微信个人号协议，不批量群发、不风控对抗。"
        )

    def get_parameters_schema(self) -> dict:
        return {
            "type": "object",
            "properties": {
                "action": {
                    "type": "string",
                    "enum": ["scout_plan", "friend_plan", "moment_plan",
                             "interact_plan", "list_templates"],
                },
                "interaction": {"type": "string",
                                "enum": ["like", "follow", "comment", "dm"],
                                "description": "interact_plan 用：点赞/关注/评论/私信"},
                "targets": {"type": "array", "description": "用户圈定的目标 URL 列表，interact_plan 用，最多 10 个"},
                "min_interval": {"type": "number", "description": "互动节奏间隔秒，默认 2 秒，最小 1 秒（固定节流，不随机规避）"},
                "content": {"type": "string", "description": "评论/私信内容，必须由用户提供，系统不编造"},
                "urls": {"type": "array", "description": "采集目标页面，scout_plan 用"},
                "tenant_id": {"type": "string", "description": "租户 ID，线索隔离必填"},
                "platform": {"type": "string", "description": "平台标识，如 douyin / xiaohongshu / kuaishou / wechat_channels，必填"},
                "contact": {"type": "object", "description": "好友申请对象，friend_plan 用"},
                "template": {"type": "string", "description": "验证语/文案模板名"},
                "name": {"type": "string", "description": "对方称呼，用于渲染模板"},
                "topic": {"type": "string", "description": "朋友圈主题，moment_plan 用"},
            },
            "required": ["action"],
        }

    def configure(self, config: dict) -> None:
        super().configure(config)
        self.max_batch = max(1, min(10, int(self.config.get("max_batch", 10) or 10)))
        self.min_interval = max(1.0, float(self.config.get("min_interval", 2.0) or 2.0))

    def _scout(self, tenant_id: str, platform: str, urls: Any) -> dict:
        """只读采集：复用 web_lead_scout 真源，本插件不自己发请求。

        🔴 platform 与 tenant_id 是该真源的必填参数（线索按租户隔离），缺一不可。
        """
        targets = [str(u) for u in (urls or []) if str(u).startswith(("http://", "https://"))]
        if not targets:
            return {"success": False, "message": "没有合法的 http(s) 采集目标"}
        if not tenant_id or not platform:
            return {"success": False, "message": "tenant_id 与 platform 必填（线索按租户隔离）"}
        try:
            from plugins.tools.web_lead_scout.main import WebLeadScoutTool

            tool = WebLeadScoutTool()
            result = tool.execute(
                page=None,
                urls=targets[: self.max_batch],
                platform=platform,
                tenant_id=tenant_id,
                interval=self.min_interval,
            )
            return {
                "success": bool(result.get("success")),
                "action": "scout_plan",
                "result": result,
                "boundary": "只读采集，不发帖不评论；单次上限 %d，间隔 ≥%.1fs"
                            % (self.max_batch, self.min_interval),
            }
        except Exception as exc:  # noqa: BLE001
            return {"success": False, "message": "采集调用失败: " + str(exc)}

    def _interact(self, interaction: str, platform: str, tenant_id: str,
                  targets: Any, authorized: bool, content: str = "") -> dict:
        """点赞/关注/评论/私信任务级授权工作单。

        🔴 设计（用户 2026-12-08 明确口径）：
        - 用户圈定目标清单（≤10），评论/私信写一次内容复用给所有目标；
        - 一次授权覆盖本工作单，**单个浏览器会话内按真人节奏连续处理**；
        - 核心调用 `EngagementSkill.run_interaction_batch`，不绕过五道闸；
        - 单目标只点一次/提交一次（防重复），任务内连续多目标（提生产力）；
        - 固定节奏（默认 2 秒/目标），不概率化、不随机间隔规避、不群控；
        - 未授权时只返回预览，不执行任何点击/提交。
        """
        valid = ("like", "follow", "comment", "dm")
        if interaction not in valid:
            return {"success": False, "message": "interaction 只能是 like/follow/comment/dm"}
        if not platform or not tenant_id:
            return {"success": False, "message": "platform 与 tenant_id 必填"}
        needs_content = interaction in ("comment", "dm")
        if needs_content and not str(content or "").strip():
            return {"success": False,
                    "message": "评论/私信内容必须由用户提供，系统不编造（宪法 B1）"}
        items = [str(u) for u in (targets or [])
                 if str(u).startswith(("http://", "https://"))]
        if not items:
            return {"success": False, "message": "没有合法的目标 URL"}
        items = items[: self.max_batch]

        _label = {"like": "点赞", "follow": "关注",
                  "comment": "评论", "dm": "私信"}[interaction]
        plan = {
            "action": "interact_plan",
            "interaction": interaction,
            "platform": platform,
            "tenant_id": tenant_id,
            "targets": items,
            "count": len(items),
            "human_confirmed": bool(authorized),
            "content_provided_by_user": needs_content,
            "boundary": (
                "用户圈定目标、一次授权覆盖本工作单；单浏览器会话内按固定真人节奏"
                f"（{self.min_interval:.1f} 秒/目标）连续处理，逐条走核心五道闸；"
                f"单目标只{_label}一次不重复，任务内连续多目标；"
                "不概率化、不随机间隔规避、不群控、不 auto_submit。" +
                ("评论/私信内容由用户提供一次、系统不编造；未授权仍只填不提交。"
                 if needs_content else "")
            ),
        }
        if not authorized:
            plan["needs_confirm"] = True
            plan["note"] = ("这是任务级授权预览；确认后在一个浏览器会话内按真人节奏"
                            "连续执行清单，不逐条弹窗")
            return {"success": True, **plan}

        # 已授权：一次调用核心批量执行器，单会话按真人节奏连续处理。
        try:
            from gateway.engagement_skill import EngagementSkill

            # 任务级授权频控：上限按"真人节奏"和"清单目标数"取较大者，
            # 仍是固定节奏串行，不是高速连点、不是无上限群发。
            human_rate = max(1, min(60, int(60 / self.min_interval)))
            rate = {"max_per_minute": max(len(items), human_rate), "window_seconds": 60}
            bucket = f"{interaction}_task{len(items)}"
            skill = EngagementSkill(tenant_id=tenant_id, rate_config=rate,
                                    rate_bucket=bucket)
            effective = getattr(skill, "tenant_id", "")
            if effective and str(effective) != str(tenant_id):
                return {"success": False,
                        "message": "租户不一致：工作单=%s，账号实际=%s，已停止执行"
                                   % (str(tenant_id)[:40], str(effective)[:40])}
            out = skill.run_interaction_batch(
                interaction, platform, items,
                content=str(content).strip() if needs_content else "",
                human_confirmed=True, cadence_seconds=self.min_interval,
            )
            results = out.get("results") or []
            plan["results"] = results
            plan["succeeded"] = int(out.get("succeeded", sum(1 for r in results if r["success"])))
            plan["cadence_seconds"] = out.get("cadence_seconds", self.min_interval)
            plan["all_succeeded"] = bool(out.get("success"))
            # 闸门/频控/崩溃前置失败，不能只回一个"失败"。
            if out.get("error_code") and not results:
                plan["rate_limited"] = None
                if out.get("error_code") == "rate_limited":
                    window = int(rate["window_seconds"])
                    limit = int(rate["max_per_minute"])
                    plan["rate_limited"] = {
                        "count": len(out.get("targets") or []),
                        "targets": out.get("targets") or [],
                        "message": ("命中频控（%d 次/%d 秒）。请等待约 %d 秒后，"
                                    "仅重试提示的目标；不要连续重试，也不要改成群发。"
                                    % (limit, window, window)),
                    }
                return {"success": False, **plan, "error_code": out.get("error_code"),
                        "message": out.get("error", "互动执行被拦截")}
            # 结果级频控提示：明确等待时长和重试范围。
            rate_hits = [r for r in results if r.get("error_code") == "rate_limited"]
            if rate_hits:
                window = int(rate["window_seconds"])
                limit = int(rate["max_per_minute"])
                plan["rate_limited"] = {
                    "count": len(rate_hits),
                    "targets": [r.get("url", "") for r in rate_hits],
                    "message": (
                        "%d 个目标命中频控（%d 次/%d 秒）。请等待约 %d 秒后，"
                        "仅对这些目标重新提交本工作单；不要连续重试，也不要改成群发。"
                        % (len(rate_hits), limit, window, window)
                    ),
                }
            return {"success": bool(out.get("success")), **plan}
        except Exception as exc:  # noqa: BLE001
            return {"success": False, "message": "互动执行失败: " + str(exc)}

    @staticmethod
    def _friend(contact: Any, template: str, name: str) -> dict:
        """好友申请工作单：只预览草稿，不直接发送。"""
        from core import im_friend_store as FS

        options = dict((t[0], t[1]) for t in FS.REQUEST_NOTE_TEMPLATES)
        raw = options.get(template) or options["普通问候"]
        note = FS.render_note(raw, name)
        return {
            "success": True,
            "action": "friend_plan",
            "preview": {
                "contact": {
                    "principal_id": str((contact or {}).get("principal_id") or ""),
                    "display_name": str((contact or {}).get("display_name") or name or ""),
                },
                "note": note,
            },
            "needs_confirm": True,
            "boundary": (
                "仅智聊站内 principal 间申请；每次一条；服务端成功后才记 pending；"
                "手机号形态对象拒绝；不碰微信个人号。发送须经用户确认并走既有闸门。"
            ),
        }

    @staticmethod
    def _moment(topic: str, template: str) -> dict:
        """朋友圈工作单：只草拟，OOA 无发布执行器，也不自动发布。"""
        options = dict((t[0], t[1]) for t in MOMENT_TEMPLATES)
        raw = options.get(template) or options["日常互动"]
        text = raw.replace("{topic}", str(topic or "近期服务").strip()[:60])
        return {
            "success": True,
            "action": "moment_plan",
            "draft": text,
            "needs_confirm": True,
            "boundary": "仅供人工发布；OOA 不自动发朋友圈、不群发、不碰微信个人号",
        }

    def execute(self, page: Any = None, **kwargs: Any) -> dict:
        action = str(kwargs.get("action") or "").strip()
        try:
            if action == "scout_plan":
                return self._scout(
                    str(kwargs.get("tenant_id") or ""),
                    str(kwargs.get("platform") or ""),
                    kwargs.get("urls"),
                )
            if action == "friend_plan":
                return self._friend(kwargs.get("contact"),
                                    str(kwargs.get("template") or "普通问候"),
                                    str(kwargs.get("name") or ""))
            if action == "moment_plan":
                return self._moment(str(kwargs.get("topic") or ""),
                                    str(kwargs.get("template") or "日常互动"))
            if action == "interact_plan":
                return self._interact(
                    str(kwargs.get("interaction") or "").strip(),
                    str(kwargs.get("platform") or "").strip(),
                    str(kwargs.get("tenant_id") or "").strip(),
                    kwargs.get("targets"),
                    bool(kwargs.get("authorized", False)),
                    str(kwargs.get("content") or ""),
                )
            if action == "list_templates":
                from core import im_friend_store as FS

                return {
                    "success": True,
                    "action": action,
                    "friend_templates": [t[0] for t in FS.REQUEST_NOTE_TEMPLATES],
                    "moment_templates": [t[0] for t in MOMENT_TEMPLATES],
                }
            return {"success": False, "message": "未知 action: " + action}
        except Exception as exc:  # noqa: BLE001 - 插件边界，如实报错
            logger.exception("lead_workbench 执行失败")
            return {"success": False, "message": str(exc)}
