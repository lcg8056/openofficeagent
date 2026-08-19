"""
邮件工具插件 - 由 imap-tools 开源库组装
- list: 读取收件箱邮件列表（主题/发件人/时间）
- read: 读取邮件详情（正文）
- search: 按关键字搜索邮件主题
IMAP 连接信息通过参数传入（server/user/password），或配置在插件 config 中。
"""

from sdk.plugin_base import ToolPlugin

try:
    from loguru import logger
except ImportError:
    import logging

    logging.basicConfig(level=logging.INFO)
    logger = logging.getLogger("openofficeagent")


class EmailTool(ToolPlugin):
    """邮件工具（imap-tools 组装）"""

    def get_name(self) -> str:
        return "email_tool"

    def get_version(self) -> str:
        return "1.0.0"

    def get_description(self) -> str:
        return """
邮件工具（imap-tools 开源库组装）
- list: 读取收件箱邮件列表（参数: server, user, password, limit 可选, mailbox 可选）
- read: 读取邮件详情（参数: server, user, password, uid）
- search: 按关键字搜索（参数: server, user, password, keyword, limit 可选）
IMAP 服务如 QQ 邮箱需开启 IMAP 并使用授权码。
"""

    def get_parameters_schema(self) -> dict:
        return {
            "type": "object",
            "properties": {
                "action": {
                    "type": "string",
                    "description": "操作: list, read, search",
                    "enum": ["list", "read", "search"],
                },
                "server": {"type": "string", "description": "IMAP 服务器地址"},
                "user": {"type": "string", "description": "邮箱账号"},
                "password": {"type": "string", "description": "密码/授权码"},
                "uid": {"type": "string", "description": "邮件 UID（read）"},
                "keyword": {"type": "string", "description": "搜索关键字（search）"},
                "limit": {"type": "integer", "description": "最多返回邮件数"},
                "mailbox": {"type": "string", "description": "邮箱目录，默认 INBOX"},
            },
            "required": ["action", "server", "user", "password"],
        }

    def execute(self, page, **kwargs) -> dict:
        action = kwargs.get("action", "")
        server = kwargs.get("server", "")
        user = kwargs.get("user", "")
        password = kwargs.get("password", "")
        limit = int(kwargs.get("limit", 20) or 20)
        mailbox = kwargs.get("mailbox", "INBOX")
        try:
            if action == "list":
                return self._list(server, user, password, limit, mailbox)
            elif action == "read":
                return self._read(server, user, password, kwargs.get("uid", ""), mailbox)
            elif action == "search":
                return self._search(server, user, password, kwargs.get("keyword", ""), limit, mailbox)
            return {"success": False, "error": f"未知操作: {action}"}
        except Exception as e:
            return {"success": False, "error": f"邮件操作失败: {e}"}

    def _connect(self, server: str, user: str, password: str, mailbox: str):
        from imap_tools import MailBox

        mailbox_obj = MailBox(server).login(user, password, initial_folder=mailbox)
        return mailbox_obj

    def _list(self, server, user, password, limit, mailbox) -> dict:
        box = self._connect(server, user, password, mailbox)
        try:
            emails = []
            for msg in box.fetch(limit=limit, reverse=True):
                emails.append({
                    "uid": str(msg.uid),
                    "subject": msg.subject,
                    "from": msg.from_,
                    "date": msg.date.strftime("%Y-%m-%d %H:%M:%S") if msg.date else "",
                    "has_attachments": bool(msg.attachments),
                })
            return {"success": True, "content": emails, "count": len(emails)}
        finally:
            box.logout()

    def _read(self, server, user, password, uid, mailbox) -> dict:
        if not uid:
            return {"success": False, "error": "缺少 uid 参数"}
        box = self._connect(server, user, password, mailbox)
        try:
            for msg in box.fetch(uid=[uid]):
                body = msg.text or msg.html or ""
                return {
                    "success": True,
                    "content": {
                        "uid": str(msg.uid),
                        "subject": msg.subject,
                        "from": msg.from_,
                        "to": msg.to,
                        "date": msg.date.strftime("%Y-%m-%d %H:%M:%S") if msg.date else "",
                        "body": body[:5000],
                        "attachments": [a.filename for a in msg.attachments],
                    },
                }
            return {"success": False, "error": f"未找到邮件: {uid}"}
        finally:
            box.logout()

    def _search(self, server, user, password, keyword, limit, mailbox) -> dict:
        from imap_tools import A

        if not keyword:
            return {"success": False, "error": "缺少 keyword 参数"}
        box = self._connect(server, user, password, mailbox)
        try:
            emails = []
            for msg in box.fetch(A(subject=keyword), limit=limit, reverse=True):
                emails.append({
                    "uid": str(msg.uid),
                    "subject": msg.subject,
                    "from": msg.from_,
                    "date": msg.date.strftime("%Y-%m-%d %H:%M:%S") if msg.date else "",
                })
            return {"success": True, "content": emails, "count": len(emails)}
        finally:
            box.logout()

    def on_load(self):
        logger.info("邮件工具已加载（imap-tools 开源组装）")

    def on_unload(self):
        logger.info("邮件工具已卸载")
