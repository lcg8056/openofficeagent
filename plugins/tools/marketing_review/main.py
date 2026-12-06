# -*- coding: utf-8 -*-
"""营销效果复盘插件（marketing_review）

痛点：企业新媒体最假的动作是周会贴十张后台截图。用户要的是"一张总账"：
同一条内容在各平台的表现放一张表对比，导出周报，把曝光/点赞接上线索转化。

纯本地 JSON 持久化，零依赖。与 content_adapter / publish_calendar / content_distributor 串联：
  content_adapter(改写) → publish_calendar(排期) → content_distributor(发布)
  → marketing_review(数据回填+复盘) → 私域 lead_hub(线索跟进)

动作：
- record: 回填一条内容在某平台的数据 {topic,platform,views,likes,comments,shares,conversions,leads,date}
- topics: 列出所有选题（同源内容组）
- compare: 同一选题跨平台对比（谁表现最好）
- report: 生成周报（区间汇总 + 平台效率 + 线索转化）
- trend: 某选题/平台随时间的趋势（发布后第1/3/7天对比）
- export: 导出 CSV 路径
"""
from __future__ import annotations

import csv
import json
import os
from datetime import datetime, timedelta
from pathlib import Path

from sdk.plugin_base import ToolPlugin

try:
    from loguru import logger
except ImportError:
    import logging
    logging.basicConfig(level=logging.INFO)
    logger = logging.getLogger("marketing_review")

METRICS = ["views", "likes", "comments", "shares", "conversions", "leads"]


class MarketingReviewTool(ToolPlugin):
    def __init__(self):
        self.config: dict = {}
        self.db_path = Path(os.path.expanduser("~/OOAWorkspace/marketing_review.json"))

    def get_name(self) -> str:
        return "marketing_review"

    def get_version(self) -> str:
        return "1.0.0"

    def configure(self, config: dict):
        super().configure(config)
        self.config = config or {}
        self.db_path = Path(os.path.expanduser(
            self.config.get("db_path", "~/OOAWorkspace/marketing_review.json")))
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        if not self.db_path.exists():
            self._write({"version": 1, "records": []})

    def get_description(self) -> str:
        return f"""
营销效果复盘（存储: {self.db_path}）
- record: 回填数据 (topic,platform,views,likes,comments,shares,conversions,leads,date)
- topics: 列出所有选题组
- compare: 同一选题跨平台对比，找出最能打的平台
- report: 周报/区间汇总（平台效率 + 线索转化）
- trend: 随时间趋势（发布后第1/3/7天口径）
- export: 导出 CSV
"""

    def get_parameters_schema(self) -> dict:
        return {
            "type": "object",
            "properties": {
                "action": {"type": "string",
                           "enum": ["record", "topics", "compare", "report", "trend", "export"]},
                "topic": {"type": "string", "description": "选题/内容标识（同源内容用同一个）"},
                "platform": {"type": "string"},
                "views": {"type": "number"}, "likes": {"type": "number"},
                "comments": {"type": "number"}, "shares": {"type": "number"},
                "conversions": {"type": "number"}, "leads": {"type": "number"},
                "date": {"type": "string", "description": "数据日期 YYYY-MM-DD"},
                "days": {"type": "number", "description": "report 统计最近N天，默认7"},
                "csv_path": {"type": "string"},
            },
            "required": ["action"],
        }

    def _read(self) -> dict:
        try:
            data = json.loads(self.db_path.read_text(encoding="utf-8"))
            if not isinstance(data, dict) or "records" not in data:
                raise ValueError("bad shape")
            return data
        except Exception:
            return {"version": 1, "records": []}

    def _write(self, data: dict) -> None:
        # 直接写目标：Windows 下 os.replace 遇到刚读过的目标会 WinError 5。
        # 本地小 JSON 无需原子替换，直接覆盖更可靠。
        self.db_path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")

    def _record(self, k: dict) -> dict:
        topic = str(k.get("topic") or "").strip()
        platform = str(k.get("platform") or "").strip()
        date = str(k.get("date") or datetime.now().strftime("%Y-%m-%d"))
        if not topic or not platform:
            return {"success": False, "error": "topic/platform 必填"}
        rec = {"topic": topic, "platform": platform, "date": date,
               "recorded_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S")}
        for m in METRICS:
            try:
                rec[m] = max(0, int(k.get(m, 0) or 0))
            except (TypeError, ValueError):
                rec[m] = 0
        data = self._read()
        data["records"].append(rec)
        self._write(data)
        return {"success": True, "record": rec}

    def _topics(self, k: dict) -> dict:
        recs = self._read()["records"]
        groups: dict = {}
        for r in recs:
            g = groups.setdefault(r["topic"], {"platforms": set(), "records": 0})
            g["platforms"].add(r["platform"])
            g["records"] += 1
        topics = [{"topic": t, "platforms": sorted(v["platforms"]), "records": v["records"]}
                  for t, v in groups.items()]
        return {"success": True, "count": len(topics), "topics": topics}

    @staticmethod
    def _agg(recs: list) -> dict:
        out = {m: sum(r.get(m, 0) for r in recs) for m in METRICS}
        out["engagement"] = out["likes"] + out["comments"] + out["shares"]
        out["cvr"] = round(out["conversions"] / out["views"] * 100, 2) if out["views"] else 0
        out["leads_per_1k_views"] = round(out["leads"] / out["views"] * 1000, 2) if out["views"] else 0
        return out

    def _compare(self, k: dict) -> dict:
        topic = str(k.get("topic") or "").strip()
        if not topic:
            return {"success": False, "error": "topic 必填"}
        recs = [r for r in self._read()["records"] if r["topic"] == topic]
        if not recs:
            return {"success": False, "error": f"选题「{topic}」暂无数据"}
        by_platform: dict = {}
        for r in recs:
            by_platform.setdefault(r["platform"], []).append(r)
        rows = []
        for plat, prs in by_platform.items():
            rows.append({"platform": plat, **self._agg(prs)})
        # 按互动量排序，找最能打的平台
        rows.sort(key=lambda x: x["engagement"], reverse=True)
        best = rows[0] if rows else None
        return {"success": True, "topic": topic, "rows": rows,
                "best_platform": best["platform"] if best else None,
                "insight": f"同源内容在「{best['platform']}」互动最高（{best['engagement']}）"
                           if best else ""}

    def _report(self, k: dict) -> dict:
        try:
            days = int(k.get("days", 7))
        except (TypeError, ValueError):
            days = 7
        cutoff = (datetime.now() - timedelta(days=days)).strftime("%Y-%m-%d")
        recs = [r for r in self._read()["records"] if r["date"] >= cutoff]
        overall = self._agg(recs)
        by_platform: dict = {}
        for r in recs:
            by_platform.setdefault(r["platform"], []).append(r)
        platform_rows = [
            {"platform": p, **self._agg(pr)} for p, pr in by_platform.items()
        ]
        platform_rows.sort(key=lambda x: x["leads"], reverse=True)
        # 线索转化口径：把点赞曝光接到线索（对接私域 lead_hub 的口径）
        lines = [
            f"营销效果周报（近{days}天，{cutoff} 至今）",
            f"覆盖 {len(recs)} 条数据 / {len(by_platform)} 个平台 / {len(set(r['topic'] for r in recs))} 个选题",
            f"曝光 {overall['views']} · 互动 {overall['engagement']} · 转化 {overall['conversions']} · 线索 {overall['leads']}",
            f"转化率 {overall['cvr']}% · 每千次曝光线索 {overall['leads_per_1k_views']}",
            "平台线索贡献：" + ", ".join(f"{p['platform']}={p['leads']}" for p in platform_rows),
        ]
        if platform_rows:
            top = platform_rows[0]
            lines.append(f"建议：线索主要来自「{top['platform']}」，把预算和选题倾斜到该主阵地。")
        return {"success": True, "from_date": cutoff, "days": days,
                "overall": overall, "by_platform": platform_rows,
                "report_text": "\n".join(lines)}

    def _trend(self, k: dict) -> dict:
        topic = str(k.get("topic") or "").strip()
        if not topic:
            return {"success": False, "error": "topic 必填"}
        recs = [r for r in self._read()["records"] if r["topic"] == topic]
        recs.sort(key=lambda x: x["date"])
        series = [{"date": r["date"], "platform": r["platform"],
                   "views": r["views"], "leads": r["leads"]} for r in recs]
        return {"success": True, "topic": topic, "count": len(series), "series": series,
                "note": "按发布后同一天对比（第1/3/7天），别拿1天数据比跑了1周的内容"}

    def _export(self, k: dict) -> dict:
        recs = self._read()["records"]
        path = Path(k.get("csv_path") or os.path.expanduser("~/OOAWorkspace/marketing_review.csv"))
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            fields = ["topic", "platform", "date"] + METRICS
            with open(path, "w", newline="", encoding="utf-8-sig") as f:
                w = csv.DictWriter(f, fieldnames=fields)
                w.writeheader()
                for r in recs:
                    w.writerow({x: r.get(x, "") for x in fields})
            return {"success": True, "csv_path": str(path), "rows": len(recs)}
        except Exception as e:
            return {"success": False, "error": f"导出失败: {e}"}

    def execute(self, page, **kwargs) -> dict:
        action = (kwargs.get("action") or "report").strip()
        handlers = {
            "record": self._record, "topics": self._topics, "compare": self._compare,
            "report": self._report, "trend": self._trend, "export": self._export,
        }
        fn = handlers.get(action)
        if not fn:
            return {"success": False, "error": f"未知 action: {action}"}
        try:
            return fn(kwargs)
        except Exception as e:
            logger.exception("marketing_review 执行失败")
            return {"success": False, "error": f"{type(e).__name__}: {e}"}
