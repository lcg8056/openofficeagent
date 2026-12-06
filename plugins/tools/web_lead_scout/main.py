# -*- coding: utf-8 -*-
"""Web 线索采集工具插件（web_lead_scout）

批量对多个平台 Web 页面采集评论区意向线索，自动沉淀进租户线索库。

复用而非重写：
- 采集识别走 gateway/engagement_skill 的 lead 动作（只读，不发帖不评论）；
- 线索入库走 core/lead_hub（engagement_skill 已内置 import_from_draft）；
- 租户闸 / 频控 / profile_lock / 证据链全部沿用主链，不另起一套。

🔴 安全边界：
- 只读采集，不在目标页面发布任何内容；
- 单次批量上限 + 间隔，禁止高频骚扰式访问；
- 不绕验证码/风控；遇到需要登录/验证码的页面如实报告跳过；
- 每条线索带 tenant_id 硬隔离，结果可追溯到证据链。
"""
from __future__ import annotations

import sys
import time
from pathlib import Path
from typing import Any, Dict

BASE_DIR = Path(__file__).resolve().parents[3]
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

from sdk.plugin_base import ToolPlugin  # noqa: E402

try:
    from loguru import logger
except ImportError:
    import logging
    logging.basicConfig(level=logging.INFO)
    logger = logging.getLogger("web_lead_scout")

MAX_BATCH = 10       # 单次最多采集页面数，防批量骚扰
MIN_INTERVAL = 1.0   # 页面间最小间隔秒


def _make_skill(tenant_id: str, rate_config: dict | None = None):
    """工厂函数：验收时可 monkeypatch，生产走真实 EngagementSkill。"""
    from gateway.engagement_skill import EngagementSkill
    return EngagementSkill(tenant_id=tenant_id, rate_config=rate_config)


class WebLeadScoutTool(ToolPlugin):
    """批量 Web 意向线索采集 → 自动入库，租户隔离 + 频控 + 审计。"""

    def __init__(self):
        self.config: dict = {}

    def get_name(self) -> str:
        return "web_lead_scout"

    def get_version(self) -> str:
        return "1.0.0"

    def configure(self, config: dict):
        super().configure(config)
        self.config = config or {}

    def get_description(self) -> str:
        return """
批量 Web 线索采集（获客）：对多个平台帖子/内容页采集评论区意向留言，自动存入线索库。
- urls: 目标页面 URL 列表（必填，最多 10 个）
- platform: 平台名（xiaohongshu/douyin/weibo/zhihu 等，决定复用哪个登录 profile）
- hint: 采集指引，如"识别评论区询问价格/联系方式/想了解的留言"
- tenant_id: 租户 ID（必填，线索按租户硬隔离）
- max_items: 本次最多处理几条（默认 min(urls,10)）
- interval: 每条之间的间隔秒（默认 1，防高频）
- dry_run: true=只过闸不打开浏览器
🔴 只读采集，不在目标页面发帖/评论；不绕验证码/风控；需登录的页面会跳过并报告。
每条线索带证据链与 tenant_id，可用 lead_hub_tool 跟进。
"""

    def get_parameters_schema(self) -> dict:
        return {
            "type": "object",
            "properties": {
                "urls": {"type": "array", "items": {"type": "string"}},
                "platform": {"type": "string"},
                "hint": {"type": "string"},
                "tenant_id": {"type": "string"},
                "max_items": {"type": "integer"},
                "interval": {"type": "number"},
                "dry_run": {"type": "boolean"},
            },
            "required": ["urls", "platform", "tenant_id"],
        }

    def execute(self, page=None, **kwargs) -> dict:
        urls = kwargs.get("urls") or []
        if not isinstance(urls, list) or not urls:
            return {"success": False, "error": "urls 必须是非空列表"}
        platform = str(kwargs.get("platform") or "").strip()
        tenant = str(kwargs.get("tenant_id") or "").strip()
        if not platform or not tenant:
            return {"success": False, "error": "platform 与 tenant_id 必填（线索按租户隔离）"}

        try:
            max_items = min(int(kwargs.get("max_items") or len(urls)), MAX_BATCH)
        except (TypeError, ValueError):
            max_items = min(len(urls), MAX_BATCH)
        try:
            interval = max(MIN_INTERVAL, float(kwargs.get("interval") or MIN_INTERVAL))
        except (TypeError, ValueError):
            interval = MIN_INTERVAL
        dry_run = bool(kwargs.get("dry_run", False))
        hint = str(kwargs.get("hint") or "识别评论区有意向的留言（询价/联系方式/想了解/预约）")

        # 批量场景连续采集，给 EngagementSkill 放宽频控；本层用 max_items+interval 自约束。
        rate = {"max_per_minute": max_items + 5, "window_seconds": 60}
        try:
            skill = _make_skill(tenant, rate_config=rate)
        except Exception as e:
            return {"success": False, "error": f"运营技能不可用: {type(e).__name__}: {str(e)[:200]}"}

        self._audit(skill, "scout_batch_start",
                    f"tenant={tenant} platform={platform} items={max_items} dry_run={dry_run}")

        results = []
        for idx, url in enumerate(urls[:max_items], 1):
            item: Dict[str, Any] = {"index": idx, "url": str(url)}
            try:
                out = skill.run("lead", platform, hint, target_url=str(url), dry_run=dry_run)
                item.update({
                    "success": bool(out.get("success")),
                    "lead_id": out.get("lead_id"),
                    "draft_id": out.get("draft_id"),
                    "error": out.get("error"),
                    "error_code": out.get("error_code"),
                    "submitted": bool(out.get("submitted")),
                })
                ev = out.get("evidence") or {}
                item["screenshot"] = ev.get("screenshot", "")
            except Exception as e:
                item.update({"success": False,
                             "error": f"{type(e).__name__}: {str(e)[:200]}"})
            results.append(item)
            if idx < max_items and not dry_run:
                time.sleep(interval)

        ok_n = sum(1 for r in results if r.get("success"))
        lead_n = sum(1 for r in results if r.get("lead_id"))
        self._audit(skill, "scout_batch_done",
                    f"tenant={tenant} platform={platform} ok={ok_n}/{len(results)} leads={lead_n}")
        return {
            "success": ok_n > 0, "tenant_id": tenant, "platform": platform,
            "total": len(results), "succeeded": ok_n, "leads_ingested": lead_n,
            "dry_run": dry_run, "results": results,
            "message": f"采集完成：{ok_n}/{len(results)} 页成功，{lead_n} 条线索入库",
        }

    @staticmethod
    def _audit(skill, action: str, detail: str):
        gw = getattr(skill, "gateway", None)
        if not gw:
            return
        try:
            tid = getattr(skill, "tenant_id", "")
            gw.record_action(action, tid, detail)
        except Exception:
            pass

    def on_load(self):
        logger.info(f"工具已加载: {self.get_name()}（批量上限 {MAX_BATCH}）")
