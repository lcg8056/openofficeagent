"""
定时任务工具插件 - 由 schedule 开源库组装
- add: 添加定时任务（参数: name, interval 间隔数, unit 单位 seconds/minutes/hours/days, command 要执行的 Agent 指令）
- list: 列出所有任务
- remove: 删除任务（参数: name）
- run_now: 立即执行一次（参数: name）
- clear: 清空所有任务

后台线程自动调度，任务触发时通过 command_handler 回调执行 Agent 指令
（由主窗口注入；未注入时记录日志）。
"""

import os
import json
import time
import threading
from typing import Optional, Callable

from sdk.plugin_base import ToolPlugin

try:
    from loguru import logger
except ImportError:
    import logging

    logging.basicConfig(level=logging.INFO)
    logger = logging.getLogger("agentbrowser")


class SchedulerTool(ToolPlugin):
    """定时任务工具（schedule 组装）"""

    def __init__(self):
        self.config: dict = {}
        self.persist_file: str = os.path.expanduser("~/AgentBrowserWorkspace/scheduler_tasks.json")
        self.command_handler: Optional[Callable] = None
        self._thread: Optional[threading.Thread] = None
        self._running = False
        #: 任务名 -> schedule.Job
        self._jobs: dict = {}

    def get_name(self) -> str:
        return "scheduler_tool"

    def get_version(self) -> str:
        return "1.0.0"

    def configure(self, config: dict):
        super().configure(config)
        self.persist_file = os.path.expanduser(
            self.config.get("persist_file", "~/AgentBrowserWorkspace/scheduler_tasks.json")
        )
        parent = os.path.dirname(self.persist_file)
        if parent:
            os.makedirs(parent, exist_ok=True)

    def set_command_handler(self, handler: Optional[Callable]):
        """注入指令执行回调 handler(command_text)，由主窗口提供"""
        self.command_handler = handler

    def get_description(self) -> str:
        return """
定时任务工具（schedule 开源库组装）
- add: 添加任务（参数: name, interval 间隔数, unit seconds/minutes/hours/days, command 到点执行的 Agent 指令）
- list: 列出任务
- remove: 删除任务（参数: name）
- run_now: 立即执行（参数: name）
- clear: 清空任务
"""

    def get_parameters_schema(self) -> dict:
        return {
            "type": "object",
            "properties": {
                "action": {
                    "type": "string",
                    "description": "操作: add, list, remove, run_now, clear",
                    "enum": ["add", "list", "remove", "run_now", "clear"],
                },
                "name": {"type": "string", "description": "任务名"},
                "interval": {"type": "integer", "description": "间隔数"},
                "unit": {
                    "type": "string",
                    "description": "单位: seconds/minutes/hours/days",
                    "enum": ["seconds", "minutes", "hours", "days"],
                },
                "command": {"type": "string", "description": "到点执行的 Agent 指令"},
            },
            "required": ["action"],
        }

    # ---------- 调度核心 ----------

    def _job_runner(self, name: str, command: str):
        """任务触发回调"""
        logger.info(f"定时任务触发: {name} -> {command}")
        if self.command_handler is not None:
            try:
                self.command_handler(command)
            except Exception as e:
                logger.error(f"定时任务执行失败 {name}: {e}")

    def _start_thread(self):
        """启动后台调度线程"""
        if self._thread and self._thread.is_alive():
            return
        import schedule

        self._running = True

        def loop():
            while self._running:
                schedule.run_pending()
                time.sleep(1)

        self._thread = threading.Thread(target=loop, daemon=True, name="scheduler")
        self._thread.start()

    def _schedule_job(self, name: str, interval: int, unit: str, command: str):
        """按 interval+unit 注册 schedule 任务并记录引用"""
        import schedule

        if unit not in ("seconds", "minutes", "hours", "days"):
            raise ValueError(f"未知时间单位: {unit}")
        job = getattr(schedule.every(interval), unit).do(self._job_runner, name, command)
        self._jobs[name] = job

    def _persist(self):
        """保存任务到文件"""
        import schedule

        jobs = []
        for j in schedule.get_jobs():
            try:
                jobs.append({
                    "name": getattr(j, "name", ""),
                    "command": getattr(j, "command", ""),
                })
            except Exception:
                continue
        try:
            with open(self.persist_file, "w", encoding="utf-8") as f:
                json.dump(jobs, f, indent=2, ensure_ascii=False)
        except Exception as e:
            logger.warning(f"保存定时任务失败: {e}")

    # ---------- 执行 ----------

    def execute(self, page, **kwargs) -> dict:
        action = kwargs.get("action", "")
        import schedule

        try:
            if action == "add":
                name = kwargs.get("name", "")
                interval = int(kwargs.get("interval", 60) or 60)
                unit = kwargs.get("unit", "seconds")
                command = kwargs.get("command", "")
                if not name or not command:
                    return {"success": False, "error": "缺少 name 或 command 参数"}
                self._schedule_job(name, interval, unit, command)
                self._start_thread()
                self._persist()
                return {
                    "success": True,
                    "message": f"已添加定时任务「{name}」：每 {interval} {unit} 执行「{command[:30]}」",
                }
            elif action == "list":
                jobs = []
                for name, j in self._jobs.items():
                    jobs.append({
                        "name": name,
                        "command": getattr(j, "command", ""),
                        "next": str(j.next_run) if j.next_run else "",
                    })
                return {"success": True, "content": jobs, "count": len(jobs)}
            elif action == "remove":
                name = kwargs.get("name", "")
                job = self._jobs.pop(name, None)
                if job is None:
                    return {"success": False, "error": f"任务不存在: {name}"}
                import schedule

                schedule.cancel_job(job)
                self._persist()
                return {"success": True, "message": f"已删除定时任务「{name}」"}
            elif action == "run_now":
                name = kwargs.get("name", "")
                job = self._jobs.get(name)
                if job is None:
                    return {"success": False, "error": f"任务不存在: {name}"}
                job.run()
                return {"success": True, "message": f"已执行任务「{name}」"}
            elif action == "clear":
                schedule.clear()
                self._persist()
                return {"success": True, "message": "已清空所有定时任务"}
            return {"success": False, "error": f"未知操作: {action}"}
        except Exception as e:
            return {"success": False, "error": f"定时任务操作失败: {e}"}

    def on_load(self):
        # 恢复上次持久化的任务
        try:
            if os.path.exists(self.persist_file):
                with open(self.persist_file, "r", encoding="utf-8") as f:
                    tasks = json.load(f)
                for t in tasks:
                    self._schedule_job(t.get("name", ""), t.get("interval", 3600), t.get("unit", "seconds"), t.get("command", ""))
                if tasks:
                    self._start_thread()
                    logger.info(f"已恢复 {len(tasks)} 个定时任务")
        except Exception as e:
            logger.warning(f"恢复定时任务失败: {e}")
        logger.info("定时任务工具已加载（schedule 开源组装）")

    def on_unload(self):
        self._running = False
        import schedule

        schedule.clear()
        logger.info("定时任务工具已卸载")
