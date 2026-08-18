"""
Google 集成工具插件 - 由 google-api-python-client 开源库组装
- gmail_list: 读取 Gmail 邮件列表（参数: max_results 可选）
- gmail_send: 发送邮件（参数: to, subject, body）
- calendar_list: 读取日历事件（参数: days 可选）
- calendar_add: 添加日历事件（参数: summary, start 如 "2026-08-20T09:00:00", end 可选）
- drive_list: 列出 Drive 文件（参数: page_size 可选）
- drive_upload: 上传文件到 Drive（参数: path, name 可选）

使用说明：
1. 在 Google Cloud Console 创建 OAuth 凭据，下载 credentials.json
2. 配置插件 credentials_file 路径
3. 首次使用浏览器授权生成 token.json
"""

import os
import datetime

from sdk.plugin_base import ToolPlugin

try:
    from loguru import logger
except ImportError:
    import logging

    logging.basicConfig(level=logging.INFO)
    logger = logging.getLogger("agentbrowser")


class GoogleTool(ToolPlugin):
    """Google 集成工具（google-api-python-client 组装）"""

    def __init__(self):
        self.config: dict = {}
        self.credentials_file: str = os.path.expanduser(
            "~/AgentBrowserWorkspace/google/credentials.json"
        )
        self.token_file: str = os.path.expanduser("~/AgentBrowserWorkspace/google/token.json")

    def get_name(self) -> str:
        return "google_tool"

    def get_version(self) -> str:
        return "1.0.0"

    def configure(self, config: dict):
        super().configure(config)
        self.credentials_file = os.path.expanduser(
            self.config.get("credentials_file", "~/AgentBrowserWorkspace/google/credentials.json")
        )
        self.token_file = os.path.expanduser(
            self.config.get("token_file", "~/AgentBrowserWorkspace/google/token.json")
        )

    def get_description(self) -> str:
        return f"""
Google 集成（google-api-python-client 开源组装，凭据: {self.credentials_file}）
- gmail_list: 读 Gmail 邮件列表（参数: max_results 可选）
- gmail_send: 发邮件（参数: to, subject, body）
- calendar_list: 读日历事件（参数: days 可选）
- calendar_add: 添加日历事件（参数: summary, start, end 可选）
- drive_list: 列出 Drive 文件（参数: page_size 可选）
- drive_upload: 上传文件（参数: path, name 可选）
"""

    def get_parameters_schema(self) -> dict:
        return {
            "type": "object",
            "properties": {
                "action": {
                    "type": "string",
                    "description": "操作: gmail_list, gmail_send, calendar_list, calendar_add, drive_list, drive_upload",
                },
                "max_results": {"type": "integer", "description": "最大数量"},
                "to": {"type": "string", "description": "收件人"},
                "subject": {"type": "string", "description": "主题"},
                "body": {"type": "string", "description": "正文"},
                "summary": {"type": "string", "description": "日历事件标题"},
                "start": {"type": "string", "description": "开始时间 ISO 格式"},
                "end": {"type": "string", "description": "结束时间 ISO 格式"},
                "days": {"type": "integer", "description": "查询天数"},
                "path": {"type": "string", "description": "上传文件路径"},
                "page_size": {"type": "integer", "description": "Drive 分页大小"},
                "name": {"type": "string", "description": "Drive 文件名"},
            },
            "required": ["action"],
        }

    # ---------- OAuth ----------

    def _get_service(self, api: str, version: str):
        """构建 Google API service（OAuth 授权）"""
        from google.oauth2.credentials import Credentials
        from google_auth_oauthlib.flow import InstalledAppFlow
        from google.auth.transport.requests import Request
        from googleapiclient.discovery import build

        SCOPES = [
            "https://www.googleapis.com/auth/gmail.send",
            "https://www.googleapis.com/auth/gmail.readonly",
            "https://www.googleapis.com/auth/calendar",
            "https://www.googleapis.com/auth/drive.file",
        ]
        creds = None
        if os.path.exists(self.token_file):
            creds = Credentials.from_authorized_user_file(self.token_file, SCOPES)
        if not creds or not creds.valid:
            if creds and creds.expired and creds.refresh_token:
                creds.refresh(Request())
            else:
                if not os.path.exists(self.credentials_file):
                    raise RuntimeError(
                        f"缺少 Google OAuth 凭据: {self.credentials_file}\n"
                        "请在 Google Cloud Console 创建凭据并下载"
                    )
                flow = InstalledAppFlow.from_client_secrets_file(self.credentials_file, SCOPES)
                creds = flow.run_local_server(port=0)
            with open(self.token_file, "w") as f:
                f.write(creds.to_json())
        return build(api, version, credentials=creds)

    def execute(self, page, **kwargs) -> dict:
        action = kwargs.get("action", "")
        try:
            if action == "gmail_list":
                return self._gmail_list(int(kwargs.get("max_results", 10) or 10))
            if action == "gmail_send":
                return self._gmail_send(kwargs.get("to", ""), kwargs.get("subject", ""), kwargs.get("body", ""))
            if action == "calendar_list":
                return self._calendar_list(int(kwargs.get("days", 7) or 7))
            if action == "calendar_add":
                return self._calendar_add(kwargs.get("summary", ""), kwargs.get("start", ""), kwargs.get("end", ""))
            if action == "drive_list":
                return self._drive_list(int(kwargs.get("page_size", 10) or 10))
            if action == "drive_upload":
                return self._drive_upload(kwargs.get("path", ""), kwargs.get("name", ""))
            return {"success": False, "error": f"未知操作: {action}"}
        except Exception as e:
            msg = str(e)
            if "credentials" in msg.lower() or "缺少 Google" in msg:
                return {"success": False, "error": msg}
            return {"success": False, "error": f"Google 操作失败: {msg[:200]}"}

    def _gmail_list(self, max_results: int) -> dict:
        import base64

        service = self._get_service("gmail", "v1")
        results = service.users().messages().list(userId="me", maxResults=max_results).execute()
        messages = results.get("messages", [])
        items = []
        for m in messages:
            msg = service.users().messages().get(userId="me", id=m["id"], format="metadata",
                                                 metadataHeaders=["Subject", "From"]).execute()
            headers = {h["name"]: h["value"] for h in msg.get("payload", {}).get("headers", [])}
            items.append({"id": m["id"], "subject": headers.get("Subject", ""), "from": headers.get("From", "")})
        return {"success": True, "content": items, "count": len(items)}

    def _gmail_send(self, to: str, subject: str, body: str) -> dict:
        import base64

        if not to or not subject:
            return {"success": False, "error": "缺少 to/subject 参数"}
        from email.mime.text import MIMEText

        message = MIMEText(body or "", "plain", "utf-8")
        message["to"] = to
        message["subject"] = subject
        raw = base64.urlsafe_b64encode(message.as_bytes()).decode()
        service = self._get_service("gmail", "v1")
        service.users().messages().send(userId="me", body={"raw": raw}).execute()
        return {"success": True, "message": f"邮件已发送至 {to}"}

    def _calendar_list(self, days: int) -> dict:
        service = self._get_service("calendar", "v3")
        now = datetime.datetime.utcnow().isoformat() + "Z"
        end = (datetime.datetime.utcnow() + datetime.timedelta(days=days)).isoformat() + "Z"
        events = service.events().list(calendarId="primary", timeMin=now, timeMax=end,
                                       maxResults=20, singleEvents=True, orderBy="startTime").execute()
        items = [
            {"summary": e.get("summary", ""), "start": e.get("start", {}).get("dateTime", e.get("start", {}).get("date", ""))}
            for e in events.get("items", [])
        ]
        return {"success": True, "content": items, "count": len(items)}

    def _calendar_add(self, summary: str, start: str, end: str) -> dict:
        if not summary or not start:
            return {"success": False, "error": "缺少 summary/start 参数"}
        service = self._get_service("calendar", "v3")
        event = {
            "summary": summary,
            "start": {"dateTime": start, "timeZone": "Asia/Shanghai"},
            "end": {"dateTime": end or start, "timeZone": "Asia/Shanghai"},
        }
        created = service.events().insert(calendarId="primary", body=event).execute()
        return {"success": True, "message": f"已添加日历事件: {summary}", "id": created.get("id", "")}

    def _drive_list(self, page_size: int) -> dict:
        service = self._get_service("drive", "v3")
        results = service.files().list(pageSize=page_size, fields="files(id,name,mimeType)").execute()
        return {"success": True, "content": results.get("files", []), "count": len(results.get("files", []))}

    def _drive_upload(self, path: str, name: str) -> dict:
        from googleapiclient.http import MediaFileUpload

        if not os.path.exists(path):
            return {"success": False, "error": f"文件不存在: {path}"}
        service = self._get_service("drive", "v3")
        media = MediaFileUpload(path)
        file_meta = {"name": name or os.path.basename(path)}
        uploaded = service.files().create(body=file_meta, media_body=media, fields="id,name").execute()
        return {"success": True, "message": f"已上传到 Drive: {uploaded.get('name')}", "id": uploaded.get("id", "")}

    def on_load(self):
        logger.info("Google 工具已加载（google-api-python-client 开源组装）")

    def on_unload(self):
        logger.info("Google 工具已卸载")
