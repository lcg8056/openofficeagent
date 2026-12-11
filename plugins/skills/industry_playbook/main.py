# -*- coding: utf-8 -*-
"""行业可执行方案插件（industry_playbook / 2026-12-11 / 1.0.16 W1）。

用户诉求：把「行业可执行方案」做成开箱即用的插件——用户选行业，Agent 按既定
skill 高效执行，不浪费时间和 token。

设计（只产候选/草稿/排期，发布仍人在环路）：
- 一个通用组装器 + `playbooks/*.json` 行业数据文件（画像/平台矩阵/选题库/话术骨架/
  排期/KPI口径/数据回填映射/红线）。
- plan(industry) 返回**确定性方案对象**：把该行业的选题接入点映射到营销数据查询通道
  （mkt_hotlist_query / mkt_keyword_expand）、把话术标成候选草稿、把排期交给 publish_calendar。
- 全程 0 次 LLM、0 网络出口、0 发布/发送：本插件不调 LLM、不联网、不发消息，
  只把行业数据组装成结构化编排参数，交由宿主按闸门逐次执行。

🔴 红线：事实观点不改只改形式（content_adapter 口径）；所有产出 candidate_only=true；
发布/发送/收款逐次 confirm；医疗/金融/教育等行业禁用词随方案注入，不靠云端每次推理。
"""
from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

_HERE = Path(__file__).resolve().parent
_BASE = _HERE.parents[2]
if str(_BASE) not in sys.path:
    sys.path.insert(0, str(_BASE))

from sdk.plugin_base import ToolPlugin  # noqa: E402

try:
    from loguru import logger
except ImportError:
    import logging
    logger = logging.getLogger("industry_playbook")

VERSION = "1.0.0"
_PLAYBOOKS_DIR = _HERE / "playbooks"


def _load(industry: str) -> dict | None:
    """只读加载行业方案 JSON；行业名做白名单化（只允许安全文件名）。"""
    key = str(industry or "").strip().lower()
    if not key or any(ch not in "abcdefghijklmnopqrstuvwxyz0123456789_-" for ch in key):
        return None
    path = _PLAYBOOKS_DIR / f"{key}.json"
    if not path.is_file():
        return None
    try:
        with path.open("r", encoding="utf-8") as fh:
            data = json.load(fh)
    except Exception:
        return None
    return data if isinstance(data, dict) else None


def list_industries() -> list[dict[str, str]]:
    """列出可用行业（id + 名称），供用户选择/Agent 展示。"""
    out: list[dict[str, str]] = []
    for p in sorted(_PLAYBOOKS_DIR.glob("*.json")):
        try:
            with p.open("r", encoding="utf-8") as fh:
                data = json.load(fh)
            out.append({"id": p.stem, "name": str(data.get("name") or p.stem)})
        except Exception:
            continue
    return out


class IndustryPlaybookTool(ToolPlugin):
    """行业方案组装器：只见习行业标准动作，不发布、不联网、不调 LLM。"""

    def get_name(self) -> str:
        return "industry_playbook"

    def get_version(self) -> str:
        return VERSION

    def get_description(self) -> str:
        names = "、".join(x["id"] for x in list_industries()) or "（无）"
        return ("行业可执行方案：按行业给出选题接入点、平台矩阵、话术骨架、排期与KPI口径，"
                f"产出候选/草稿，发布仍人在环路。可用行业：{names}")

    def get_parameters_schema(self) -> dict:
        return {"type": "object",
                "properties": {"industry": {"type": "string", "description": "行业 id"},
                               "action": {"type": "string", "enum": ["list", "plan"]}},
                "required": ["action"]}

    def plan(self, industry: str) -> dict:
        """把行业方案组装成确定性编排参数（无副作用）。"""
        pb = _load(industry)
        if not pb:
            return {"ok": False, "reason": "industry_not_found", "industry": industry,
                    "candidate_only": True}
        steps: list[dict[str, Any]] = []

        # 1) 选题接入点 → 营销数据查询通道（数据供给，候选事实）
        for src in (pb.get("topic_sources") or []):
            if not isinstance(src, dict):
                continue
            channel = str(src.get("channel") or "")
            if channel in ("mkt_hotlist_query", "mkt_keyword_expand"):
                steps.append({"stage": "topic", "node": "read", "capability": channel,
                              "params": {"query": src.get("seed", ""),
                                         "platform": src.get("platform", "zhihu")},
                              "candidate_only": True, "confirm": False})
            else:
                steps.append({"stage": "topic", "node": "manual",
                              "hint": str(src.get("hint") or "用户自备选题"),
                              "candidate_only": True, "confirm": False})

        # 2) 平台差异化内容 → content_adapter（事实不变只改形式）
        for plat in (pb.get("platform_matrix") or []):
            steps.append({"stage": "content", "node": "draft", "tool": "content_adapter",
                          "params": {"platform": plat, "profile": plat},
                          "candidate_only": True, "confirm": False})

        # 3) 话术骨架 → 接待草稿（发送仍 confirm）
        for script in (pb.get("scripts") or []):
            steps.append({"stage": "service", "node": "draft", "tool": "reply_fallback_template",
                          "params": {"template": str(script)[:300]},
                          "candidate_only": True, "confirm": True})

        # 4) 排期 → publish_calendar（发布逐次 confirm + 默认 dry-run）
        steps.append({"stage": "schedule", "node": "draft", "tool": "publish_calendar",
                      "params": {"rhythm": pb.get("publish_rhythm", ""),
                                 "dry_run": True},
                      "candidate_only": True, "confirm": True})

        # 5) 复盘口径 → marketing_review（漏斗，禁把曝光当结果）
        steps.append({"stage": "review", "node": "draft", "tool": "marketing_review",
                      "params": {"kpi": pb.get("kpi", {}), "funnel": pb.get("funnel", [])},
                      "candidate_only": True, "confirm": False})

        return {"ok": True, "industry": str(pb.get("id") or industry),
                "name": str(pb.get("name") or industry), "steps": steps,
                "redlines": list(pb.get("redlines") or []),
                "forbidden_claims": list(pb.get("forbidden_claims") or []),
                "candidate_only": True, "publishes": False, "version": VERSION}

    def execute(self, page=None, agent_engine=None, **kwargs) -> dict:
        """插件工具入口：action=list 列行业；action=plan 出方案。无副作用。"""
        action = str(kwargs.get("action") or self.config.get("action") or "list")
        if action == "list":
            return {"success": True, "industries": list_industries(), "candidate_only": True}
        industry = str(kwargs.get("industry") or self.config.get("industry") or "")
        plan = self.plan(industry)
        if not plan.get("ok"):
            return {"success": False, "error": plan.get("reason"), "candidate_only": True}
        return {"success": True, "plan": plan, "candidate_only": True,
                "message": f"行业方案 {plan['name']}：{len(plan['steps'])} 个候选步骤，发布需逐次确认"}


def describe() -> dict[str, Any]:
    return {"name": "industry_playbook", "version": VERSION,
            "industries": [x["id"] for x in list_industries()],
            "read_only": True, "no_llm": True, "no_network": True,
            "publishes": False, "candidate_only": True, "api": ("plan", "list_industries")}
