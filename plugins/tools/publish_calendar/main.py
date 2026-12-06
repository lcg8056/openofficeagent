# -*- coding: utf-8 -*-
"""发布日历排期插件（publish_calendar）

痛点：多平台运营最易乱的是"这条到底发没发""那个定时有没有设成功"。
本插件把要发的平台和发布时间编排成一张日历，跟踪每条的状态：
  planned(待发) → published(已发) / failed(失败) / canceled(取消)
纯本地 JSON 持久化，零依赖，公开层自包含。

动作：
- add: 新增一条排期 {platform, title, body, publish_at, content_ref?}
- list: 列出（可按 date/status 过滤）
- calendar: 按日期分组的日历视图
- due: 列出到期该发的（供 content_distributor 消费）
- mark: 更新状态 {id, status, note?, receipt?}
- remove: 删除一条
- stats: 汇总（待发/已发/失败/按平台）
"""
from __future__ import annotations

import json
import os
import uuid
from datetime import datetime, timedelta
from pathlib import Path

from sdk.plugin_base import ToolPlugin

try:
    from loguru import logger
except ImportError:
    import logging
    logging.basicConfig(level=logging.INFO)
    logger = logging.getLogger("publish_calendar")

VALID_STATUS = {"planned", "published", "failed", "canceled"}


class PublishCalendarTool(ToolPlugin):
    def __init__(self):
        self.config: dict = {}
        self.db_path = Path(os.path.expanduser("~/OOAWorkspace/publish_calendar.json"))

    def get_name(self) -> str:
        return "publish_calendar"

    def get_version(self) -> str:
        return "1.0.0"

    def configure(self, config: dict):
        super().configure(config)
        self.config = config or {}
        self.db_path = Path(os.path.expanduser(
            self.config.get("db_path", "~/OOAWorkspace/publish_calendar.json")))
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        if not self.db_path.exists():
            self._write({"version": 1, "items": []})

    def get_description(self) -> str:
        return f"""
发布日历排期（解决"这条发没发/定时成没成"，存储: {self.db_path}）
- add: 新增排期 (platform,title,body,publish_at)
- list: 列出 (date/status 可选过滤)
- calendar: 按日期分组视图
- due: 到期该发的清单（喂给 content_distributor）
- mark: 更新状态 (id,status,note?)
- remove: 删除 (id)
- stats: 汇总统计
"""

    def get_parameters_schema(self) -> dict:
        return {
            "type": "object",
            "properties": {
                "action": {"type": "string",
                           "enum": ["add", "list", "calendar", "due", "mark", "remove", "stats"]},
                "platform": {"type": "string"},
                "title": {"type": "string"},
                "body": {"type": "string"},
                "publish_at": {"type": "string", "description": "发布时间 YYYY-MM-DD HH:MM"},
                "date": {"type": "string", "description": "过滤日期 YYYY-MM-DD"},
                "status": {"type": "string"},
                "id": {"type": "string"},
                "note": {"type": "string"},
                "receipt": {"type": "string"},
                "within_hours": {"type": "number", "description": "due 的提前窗口，默认0"},
            },
            "required": ["action"],
        }

    # ---------- 存储 ----------
    def _read(self) -> dict:
        try:
            data = json.loads(self.db_path.read_text(encoding="utf-8"))
            if not isinstance(data, dict) or "items" not in data:
                raise ValueError("bad shape")
            return data
        except Exception:
            return {"version": 1, "items": []}

    def _write(self, data: dict) -> None:
        # 直接写目标：Windows 下 os.replace 遇到刚读过的目标会 WinError 5。
        self.db_path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")

    @staticmethod
    def _parse_dt(text: str) -> datetime | None:
        for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M", "%Y-%m-%d"):
            try:
                return datetime.strptime(text, fmt)
            except (ValueError, TypeError):
                continue
        return None

    # ---------- 动作 ----------
    def _add(self, k: dict) -> dict:
        platform = str(k.get("platform") or "").strip()
        title = str(k.get("title") or "").strip()
        body = str(k.get("body") or "")
        pub = str(k.get("publish_at") or "").strip()
        if not platform or not title or not pub:
            return {"success": False, "error": "platform/title/publish_at 必填"}
        dt = self._parse_dt(pub)
        if not dt:
            return {"success": False, "error": "publish_at 格式应为 YYYY-MM-DD HH:MM"}
        item = {
            "id": uuid.uuid4().hex[:10],
            "platform": platform,
            "title": title,
            "body": body,
            "publish_at": dt.strftime("%Y-%m-%d %H:%M"),
            "status": "planned",
            "created_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "history": [],
        }
        data = self._read()
        data["items"].append(item)
        self._write(data)
        return {"success": True, "item": item}

    def _list(self, k: dict) -> dict:
        items = self._read()["items"]
        date = str(k.get("date") or "").strip()
        status = str(k.get("status") or "").strip()
        if date:
            items = [x for x in items if x["publish_at"].startswith(date)]
        if status:
            items = [x for x in items if x["status"] == status]
        items = sorted(items, key=lambda x: x["publish_at"])
        return {"success": True, "count": len(items), "items": items}

    def _calendar(self, k: dict) -> dict:
        items = sorted(self._read()["items"], key=lambda x: x["publish_at"])
        by_date: dict = {}
        for x in items:
            by_date.setdefault(x["publish_at"][:10], []).append({
                "id": x["id"], "platform": x["platform"], "title": x["title"],
                "publish_at": x["publish_at"], "status": x["status"],
            })
        return {"success": True, "days": len(by_date), "calendar": by_date}

    def _due(self, k: dict) -> dict:
        try:
            hours = float(k.get("within_hours", 0))
        except (TypeError, ValueError):
            hours = 0
        deadline = datetime.now() + timedelta(hours=hours)
        due = []
        for x in self._read()["items"]:
            if x["status"] != "planned":
                continue
            dt = self._parse_dt(x["publish_at"])
            if dt and dt <= deadline:
                due.append({
                    "id": x["id"], "platform": x["platform"], "title": x["title"],
                    "body": x["body"], "publish_at": x["publish_at"],
                })
        due.sort(key=lambda x: x["publish_at"])
        return {"success": True, "count": len(due), "due": due,
                "hint": "把 due 交给 content_distributor 执行，成功后用 mark 标记 published"}

    def _mark(self, k: dict) -> dict:
        iid = str(k.get("id") or "").strip()
        status = str(k.get("status") or "").strip()
        if status not in VALID_STATUS:
            return {"success": False, "error": f"status 应为 {', '.join(VALID_STATUS)}"}
        data = self._read()
        for x in data["items"]:
            if x["id"] == iid:
                x["status"] = status
                x.setdefault("history", []).append({
                    "at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                    "status": status,
                    "note": str(k.get("note") or ""),
                    "receipt": str(k.get("receipt") or ""),
                })
                self._write(data)
                return {"success": True, "item": x}
        return {"success": False, "error": f"未找到 id={iid}"}

    def _remove(self, k: dict) -> dict:
        iid = str(k.get("id") or "").strip()
        data = self._read()
        before = len(data["items"])
        data["items"] = [x for x in data["items"] if x["id"] != iid]
        if len(data["items"]) == before:
            return {"success": False, "error": f"未找到 id={iid}"}
        self._write(data)
        return {"success": True, "removed": iid}

    def _stats(self, k: dict) -> dict:
        items = self._read()["items"]
        by_status: dict = {}
        by_platform: dict = {}
        for x in items:
            by_status[x["status"]] = by_status.get(x["status"], 0) + 1
            by_platform[x["platform"]] = by_platform.get(x["platform"], 0) + 1
        return {"success": True, "total": len(items),
                "by_status": by_status, "by_platform": by_platform}

    def execute(self, page, **kwargs) -> dict:
        action = (kwargs.get("action") or "list").strip()
        handlers = {
            "add": self._add, "list": self._list, "calendar": self._calendar,
            "due": self._due, "mark": self._mark, "remove": self._remove,
            "stats": self._stats,
        }
        fn = handlers.get(action)
        if not fn:
            return {"success": False, "error": f"未知 action: {action}"}
        try:
            return fn(kwargs)
        except Exception as e:
            logger.exception("publish_calendar 执行失败")
            return {"success": False, "error": f"{type(e).__name__}: {e}"}
