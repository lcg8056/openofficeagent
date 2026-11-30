"""
高级定时调度工具插件 - 由 apscheduler 开源库组装
- add_cron: 按 cron 表达式添加任务（参数: name, cron 如 "0 8 * * *", command Agent 指令）
- add_interval: 按间隔添加（参数: name, seconds 可选, minutes 可选, command）
- list: 列出任务
- remove: 删除任务（参数: name）
- run_now: 立即执行（参数: name）
场景："每天早上 8 点爬取新闻" → add_cron(name="早报", cron="0 8 * * *", command="爬取新闻并生成摘要")
"""

import json
import os
import threading
import time
from typing import Optional, Callable

from sdk.plugin_base import ToolPlugin

try:
    from loguru import logger
except ImportError:
    import logging

    logging.basicConfig(level=logging.INFO)
    logger = logging.getLogger("openofficeagent")


class CronTool(ToolPlugin):
    """高级定时调度工具（apscheduler 组装）"""

    def __init__(self):
        self.config: dict = {}
        self.command_handler: Optional[Callable] = None
        self._scheduler = None
        self._jobs: dict = {}

    def get_name(self) -> str:
        return "cron_tool"

    def get_version(self) -> str:
        return "1.0.0"

    def set_command_handler(self, handler: Optional[Callable]):
        """注入指令执行回调 handler(command_text)"""
        self.command_handler = handler

    def get_description(self) -> str:
        return """
高级定时调度工具（apscheduler 开源库组装，支持 cron 表达式）
- add_cron: 按 cron 添加任务（参数: name, cron 如 "0 8 * * *" 每天8点, command）
- add_interval: 按间隔添加（参数: name, minutes/seconds, command）
- list: 列出任务
- remove: 删除任务（参数: name）
- run_now: 立即执行（参数: name）
"""

    def get_parameters_schema(self) -> dict:
        return {
            "type": "object",
            "properties": {
                "action": {
                    "type": "string",
                    "description": "操作: add_cron, add_interval, list, remove, run_now",
                    "enum": ["add_cron", "add_interval", "list", "remove", "run_now"],
                },
                "name": {"type": "string", "description": "任务名"},
                "cron": {"type": "string", "description": "cron 表达式（5 段：分 时 日 月 周）"},
                "command": {"type": "string", "description": "到点执行的 Agent 指令"},
                "minutes": {"type": "integer", "description": "间隔分钟（add_interval）"},
                "seconds": {"type": "integer", "description": "间隔秒（add_interval）"},
            },
            "required": ["action"],
        }

    def _get_scheduler(self):
        from apscheduler.schedulers.background import BackgroundScheduler

        if self._scheduler is None:
            self._scheduler = BackgroundScheduler()
            self._scheduler.start()
        return self._scheduler

    def _job_runner(self, name: str, command: str):
        logger.info(f"cron 任务触发: {name} -> {command}")
        if self.command_handler is not None:
            try:
                self.command_handler(command)
            except Exception as e:
                logger.error(f"cron 任务执行失败 {name}: {e}")

    def execute(self, page, **kwargs) -> dict:
        action = kwargs.get("action", "")
        try:
            sched = self._get_scheduler()
            if action == "add_cron":
                name = kwargs.get("name", "")
                cron = kwargs.get("cron", "")
                command = kwargs.get("command", "")
                if not name or not cron or not command:
                    return {"success": False, "error": "缺少 name/cron/command 参数"}
                parts = cron.split()
                if len(parts) != 5:
                    return {"success": False, "error": "cron 需 5 段：分 时 日 月 周"}
                job = sched.add_job(
                    self._job_runner, "cron",
                    minute=parts[0], hour=parts[1], day=parts[2],
                    month=parts[3], day_of_week=parts[4],
                    args=[name, command], id=name, replace_existing=True,
                )
                self._jobs[name] = job
                return {"success": True, "message": f"已添加 cron 任务「{name}」: {cron}"}
            elif action == "add_interval":
                name = kwargs.get("name", "")
                command = kwargs.get("command", "")
                minutes = int(kwargs.get("minutes", 0) or 0)
                seconds = int(kwargs.get("seconds", 0) or 0)
                if not name or not command or (minutes <= 0 and seconds <= 0):
                    return {"success": False, "error": "缺少 name/command 或间隔参数"}
                trigger_args = {}
                if minutes > 0:
                    trigger_args["minutes"] = minutes
                if seconds > 0:
                    trigger_args["seconds"] = seconds
                job = sched.add_job(
                    self._job_runner, "interval",
                    args=[name, command], id=name, replace_existing=True,
                    **trigger_args,
                )
                self._jobs[name] = job
                return {"success": True, "message": f"已添加间隔任务「{name}」"}
            elif action == "list":
                jobs = [
                    {"name": n, "next": str(j.next_run_time) if j.next_run_time else ""}
                    for n, j in self._jobs.items()
                ]
                return {"success": True, "content": jobs, "count": len(jobs)}
            elif action == "remove":
                name = kwargs.get("name", "")
                job = self._jobs.pop(name, None)
                if job is None:
                    return {"success": False, "error": f"任务不存在: {name}"}
                sched.remove_job(name)
                return {"success": True, "message": f"已删除任务「{name}」"}
            elif action == "run_now":
                name = kwargs.get("name", "")
                job = self._jobs.get(name)
                if job is None:
                    return {"success": False, "error": f"任务不存在: {name}"}
                self._job_runner(name, getattr(job, "args", ["", ""])[1] if len(getattr(job, "args", [])) > 1 else "")
                return {"success": True, "message": f"已执行任务「{name}」"}
            return {"success": False, "error": f"未知操作: {action}"}
        except Exception as e:
            return {"success": False, "error": f"cron 操作失败: {e}"}

    def on_load(self):
        logger.info("cron 工具已加载（apscheduler 开源组装）")

    def on_unload(self):
        if self._scheduler is not None:
            self._scheduler.shutdown(wait=False)
            self._scheduler = None
        logger.info("cron 工具已卸载")
