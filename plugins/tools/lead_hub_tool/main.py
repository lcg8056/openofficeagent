# -*- coding: utf-8 -*-
"""线索中枢工具插件（lead_hub_tool）

把 core/lead_hub.py 的轻量 CRM 暴露给 Agent：
  录入 → 意向分级 → 排跟进 → 话术 → 状态流转 → 日报/导出

🔴 获客闭环的断点修复：engagement_skill 识别的评论区意向，通过
   import_draft 动作写进线索库（按 tenant_id 硬匹配），不再"识别完就丢"。

设计纪律：
- 每张表带 tenant_id，所有读写限定本租户；
- tenant_id 从参数传入（Agent 会话上下文），缺省回落当前登录账号；未登录拒绝写入；
- 强容错：异常返回 JSON 错误，不抛到 Agent 主链；
- 零重依赖：只用 core/lead_hub.py（sqlite3 标准库）。
"""
from __future__ import annotations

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
    logger = logging.getLogger("lead_hub_tool")


class LeadHubTool(ToolPlugin):
    """租户线索中枢：录入/分级/跟进/话术/日报/导出，租户硬隔离。"""

    def __init__(self):
        self.config: dict = {}

    def get_name(self) -> str:
        return "lead_hub_tool"

    def get_version(self) -> str:
        return "1.0.0"

    def configure(self, config: dict):
        super().configure(config)
        self.config = config or {}

    def get_description(self) -> str:
        return """
线索中枢（获客闭环）：把识别到的意向变成跟得住的客户，按租户硬隔离。
动作：
- add: 录入线索 {name,contact,platform,source,raw_text,intent(note/score)}
- import_draft: 从运营闭环草稿入库 {draft(dict)}，tenant_id 必须匹配
- list: 列出线索（status/intent 过滤）
- due: 今日/到期该跟进的线索
- intent: 调意向等级 {id, intent(hot/warm/cold)}
- score: 按信号自动打分 {id}
- schedule: 排跟进 {id, when, note}
- follow: 记一次跟进 {id, content, channel}
- draft: 生成跟进话术（注入租户画像）
- close: 关单 {id, won(bool), note}
- brief: 今日待办简报
- stats / export: 统计 / 全量导出
适合：评论区获客、私信首触后沉淀、老客户复购跟进。不做批量骚扰。
"""

    def get_parameters_schema(self) -> dict:
        return {
            "type": "object",
            "properties": {
                "action": {"type": "string", "enum": [
                    "add", "import_draft", "list", "due", "intent", "score",
                    "schedule", "follow", "draft", "close", "brief", "stats", "export"]},
                "tenant_id": {"type": "string", "description": "账号数据域（缺省当前登录账号；未登录拒绝写入）"},
                "id": {"type": "integer", "description": "线索 ID"},
                "name": {"type": "string"}, "contact": {"type": "string"},
                "platform": {"type": "string"}, "source": {"type": "string"},
                "raw_text": {"type": "string"},
                "intent": {"type": "string", "enum": ["hot", "warm", "cold"]},
                "note": {"type": "string"}, "score": {"type": "integer"},
                "status": {"type": "string"},
                "when": {"type": "string", "description": "跟进时间 YYYY-MM-DDTHH:MM:SS"},
                "content": {"type": "string"}, "channel": {"type": "string"},
                "won": {"type": "boolean"},
                "draft": {"type": "object", "description": "engagement_skill 的线索草稿对象"},
            },
            "required": ["action"],
        }

    def execute(self, page=None, **kwargs) -> dict:
        action = str(kwargs.get("action") or "").strip()
        tenant = __import__("core.data_source", fromlist=["account_tenant_or_empty"]).account_tenant_or_empty(kwargs.get("tenant_id"))
        try:
            from core.lead_hub import LeadHub
            hub = LeadHub(tenant)
        except Exception as e:
            return {"success": False, "error": f"线索库不可用: {type(e).__name__}: {str(e)[:200]}"}

        try:
            if action == "add":
                lid = hub.add_lead(
                    name=str(kwargs.get("name") or ""),
                    contact=str(kwargs.get("contact") or ""),
                    platform=str(kwargs.get("platform") or ""),
                    source=str(kwargs.get("source") or ""),
                    raw_text=str(kwargs.get("raw_text") or ""),
                    intent=str(kwargs.get("intent") or "warm"),
                    note=str(kwargs.get("note") or ""),
                    score=int(kwargs.get("score") or 0),
                )
                if lid is None:
                    return {"success": False, "error": "录入失败（线索库写入异常）"}
                return {"success": True, "action": "add", "id": lid,
                        "message": f"线索已录入 #{lid}（租户 {tenant}）"}

            if action == "import_draft":
                draft = kwargs.get("draft")
                if not isinstance(draft, dict):
                    return {"success": False, "error": "import_draft 需要 draft 对象"}
                lid = hub.import_from_draft(draft)
                if lid is None:
                    return {"success": False, "error": "草稿导入失败：动作不符或租户不匹配（防串租户）"}
                return {"success": True, "action": "import_draft", "id": lid,
                        "message": f"运营线索已入库 #{lid}"}

            if action == "list":
                rows = hub.list_leads(
                    status=kwargs.get("status") or None,
                    intent=kwargs.get("intent") or None,
                    limit=int(kwargs.get("limit") or 50),
                )
                return {"success": True, "action": "list", "count": len(rows), "leads": rows}

            if action == "due":
                rows = hub.due_followups(limit=int(kwargs.get("limit") or 20))
                return {"success": True, "action": "due", "count": len(rows), "leads": rows}

            if action in ("intent", "score"):
                try:
                    lid = int(kwargs.get("id") or 0)
                except (TypeError, ValueError):
                    return {"success": False, "error": "需要合法 id"}
                if action == "intent":
                    ok = hub.set_intent(lid, str(kwargs.get("intent") or "warm"))
                    return {"success": bool(ok), "action": "intent", "id": lid}
                val = hub.auto_score(lid)
                return {"success": val is not None, "action": "score", "id": lid, "score": val}

            if action == "schedule":
                try:
                    lid = int(kwargs.get("id") or 0)
                except (TypeError, ValueError):
                    return {"success": False, "error": "需要合法 id"}
                ok = hub.schedule_follow(lid, str(kwargs.get("when") or ""),
                                         note=str(kwargs.get("note") or ""))
                return {"success": bool(ok), "action": "schedule", "id": lid}

            if action == "follow":
                try:
                    lid = int(kwargs.get("id") or 0)
                except (TypeError, ValueError):
                    return {"success": False, "error": "需要合法 id"}
                fid = hub.log_followup(
                    lid, content=str(kwargs.get("content") or ""),
                    channel=str(kwargs.get("channel") or ""),
                    result=str(kwargs.get("result") or ""))
                return {"success": fid is not None, "action": "follow",
                        "id": lid, "followup_id": fid}

            if action == "draft":
                try:
                    lid = int(kwargs.get("id") or 0)
                except (TypeError, ValueError):
                    return {"success": False, "error": "需要合法 id"}
                d = hub.draft_followup(lid)
                if not d or (isinstance(d, dict) and d.get("error")):
                    return {"success": False, "error": (d or {}).get("error", "话术生成失败") if isinstance(d, dict) else "话术生成失败"}
                return {"success": True, "action": "draft", "id": lid, "draft": d}

            if action == "close":
                try:
                    lid = int(kwargs.get("id") or 0)
                except (TypeError, ValueError):
                    return {"success": False, "error": "需要合法 id"}
                ok = hub.close(lid, bool(kwargs.get("won", False)),
                               note=str(kwargs.get("note") or ""))
                return {"success": bool(ok), "action": "close", "id": lid,
                        "won": bool(kwargs.get("won", False))}

            if action == "brief":
                return {"success": True, "action": "brief", "brief": hub.daily_brief()}

            if action == "stats":
                return {"success": True, "action": "stats", "stats": hub.stats()}

            if action == "export":
                return {"success": True, "action": "export", "data": hub.export()}

            return {"success": False, "error": f"未知动作: {action}"}
        except Exception as e:
            return {"success": False, "error": f"{action} 失败: {type(e).__name__}: {str(e)[:240]}"}

    def on_load(self):
        logger.info(f"工具已加载: {self.get_name()}")
