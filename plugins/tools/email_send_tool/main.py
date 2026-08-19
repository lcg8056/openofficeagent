"""
发送邮件工具插件 - 由 smtplib（标准库）+ email 组装
补充已有 email_tool（仅读取），支持发送邮件与附件
- send: 发送邮件（参数: to, subject, body, attach 可选附件路径）
- test: 测试 SMTP 连接（参数: 无）

SMTP 配置：可在插件配置中预设 smtp_host/port/user/password，或每次调用传入。
"""

import os
import smtplib
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart
from email.mime.application import MIMEApplication

from sdk.plugin_base import ToolPlugin

try:
    from loguru import logger
except ImportError:
    import logging

    logging.basicConfig(level=logging.INFO)
    logger = logging.getLogger("openofficeagent")


class EmailSendTool(ToolPlugin):
    """发送邮件工具（smtplib 组装）"""

    def __init__(self):
        self.config: dict = {}
        self.smtp_host: str = ""
        self.smtp_port: int = 465
        self.user: str = ""
        self.password: str = ""

    def get_name(self) -> str:
        return "email_send_tool"

    def get_version(self) -> str:
        return "1.0.0"

    def configure(self, config: dict):
        super().configure(config)
        self.smtp_host = self.config.get("smtp_host", "")
        self.smtp_port = int(self.config.get("smtp_port", 465) or 465)
        self.user = self.config.get("user", "")
        self.password = self.config.get("password", "")

    def get_description(self) -> str:
        return """
发送邮件（smtplib 标准库组装）
- send: 发送邮件（参数: to, subject, body, attach 可选, smtp_host 可选, user 可选, password 可选）
- test: 测试 SMTP 连接
场景："任务完成后把报告发到我邮箱"
"""

    def get_parameters_schema(self) -> dict:
        return {
            "type": "object",
            "properties": {
                "action": {
                    "type": "string",
                    "description": "操作: send, test",
                    "enum": ["send", "test"],
                },
                "to": {"type": "string", "description": "收件人邮箱"},
                "subject": {"type": "string", "description": "主题"},
                "body": {"type": "string", "description": "正文"},
                "attach": {"type": "string", "description": "附件路径（可选）"},
                "smtp_host": {"type": "string", "description": "SMTP 服务器（可选，覆盖配置）"},
                "smtp_port": {"type": "integer", "description": "SMTP 端口（可选）"},
                "user": {"type": "string", "description": "账号（可选）"},
                "password": {"type": "string", "description": "密码/授权码（可选）"},
            },
            "required": ["action"],
        }

    def execute(self, page, **kwargs) -> dict:
        action = kwargs.get("action", "")
        host = kwargs.get("smtp_host") or self.smtp_host
        port = int(kwargs.get("smtp_port") or self.smtp_port)
        user = kwargs.get("user") or self.user
        password = kwargs.get("password") or self.password
        if not host or not user or not password:
            return {"success": False, "error": "缺少 SMTP 配置（smtp_host/user/password），请在插件配置或参数中提供"}
        try:
            if action == "test":
                with smtplib.SMTP_SSL(host, port, timeout=20) as server:
                    server.login(user, password)
                return {"success": True, "message": f"SMTP 连接成功: {host}:{port}"}
            if action == "send":
                return self._send(host, port, user, password, kwargs)
            return {"success": False, "error": f"未知操作: {action}"}
        except Exception as e:
            return {"success": False, "error": f"邮件发送失败: {e}"}

    def _send(self, host, port, user, password, kwargs) -> dict:
        to = kwargs.get("to", "")
        subject = kwargs.get("subject", "")
        body = kwargs.get("body", "")
        attach = kwargs.get("attach", "")
        if not to or not subject:
            return {"success": False, "error": "缺少 to/subject 参数"}

        msg = MIMEMultipart()
        msg["From"] = user
        msg["To"] = to
        msg["Subject"] = subject
        msg.attach(MIMEText(body or "", "plain", "utf-8"))

        if attach:
            attach_path = os.path.abspath(os.path.expanduser(attach))
            if not os.path.exists(attach_path):
                return {"success": False, "error": f"附件不存在: {attach_path}"}
            with open(attach_path, "rb") as f:
                part = MIMEApplication(f.read())
            part.add_header("Content-Disposition", "attachment", filename=os.path.basename(attach_path))
            msg.attach(part)

        with smtplib.SMTP_SSL(host, port, timeout=30) as server:
            server.login(user, password)
            server.sendmail(user, [to], msg.as_string())
        return {"success": True, "message": f"邮件已发送至 {to}" + (f"（附件: {os.path.basename(attach)}）" if attach else "")}

    def on_load(self):
        logger.info("发信工具已加载（smtplib 开源组装）")

    def on_unload(self):
        logger.info("发信工具已卸载")
