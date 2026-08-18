"""
网络文件传输工具插件 - 由 ftplib(内置) + paramiko(SFTP) + smbprotocol(SMB) 开源库组装
- ftp_list: 列出 FTP 目录（参数: host, user, password, path 可选, port 可选）
- ftp_download: 从 FTP 下载文件（参数: host, user, password, remote_path, local_path 可选）
- ftp_upload: 上传文件到 FTP（参数: host, user, password, remote_path, local_path）
- sftp_list / sftp_download / sftp_upload: 同 FTP，走 SSH（参数: host, user, password, path 等）
- smb_list / smb_download / smb_upload: 同 FTP，走 SMB（参数: host, share, user, password, path 等）
"""

import os

from sdk.plugin_base import ToolPlugin

try:
    from loguru import logger
except ImportError:
    import logging

    logging.basicConfig(level=logging.INFO)
    logger = logging.getLogger("agentbrowser")


class NetworkTool(ToolPlugin):
    """网络文件传输工具"""

    def __init__(self):
        self.config: dict = {}
        self.save_dir: str = os.path.expanduser("~/AgentBrowserWorkspace/network")

    def get_name(self) -> str:
        return "network_tool"

    def get_version(self) -> str:
        return "1.0.0"

    def configure(self, config: dict):
        super().configure(config)
        self.save_dir = os.path.expanduser(
            self.config.get("save_dir", "~/AgentBrowserWorkspace/network")
        )
        os.makedirs(self.save_dir, exist_ok=True)

    def get_description(self) -> str:
        return f"""
网络文件传输（ftplib + paramiko + smbprotocol 开源组装，默认保存到 {self.save_dir}）
FTP/SFTP/SMB 三协议均支持 list/download/upload
- {{proto}}_list: 列目录（参数: host, user, password, path 可选, port 可选）
- {{proto}}_download: 下载文件（参数: host, user, password, remote_path, local_path 可选）
- {{proto}}_upload: 上传文件（参数: host, user, password, remote_path, local_path）
proto ∈ {{ftp, sftp, smb}}；SMB 额外需要 share 参数
"""

    def get_parameters_schema(self) -> dict:
        return {
            "type": "object",
            "properties": {
                "action": {
                    "type": "string",
                    "description": "操作: ftp_list, ftp_download, ftp_upload, sftp_list, sftp_download, sftp_upload, smb_list, smb_download, smb_upload",
                },
                "host": {"type": "string", "description": "服务器地址"},
                "port": {"type": "integer", "description": "端口（可选）"},
                "user": {"type": "string", "description": "用户名"},
                "password": {"type": "string", "description": "密码"},
                "path": {"type": "string", "description": "远程目录（list）"},
                "remote_path": {"type": "string", "description": "远程文件路径"},
                "local_path": {"type": "string", "description": "本地文件路径"},
                "share": {"type": "string", "description": "SMB 共享名"},
            },
            "required": ["action", "host", "user", "password"],
        }

    def execute(self, page, **kwargs) -> dict:
        action = kwargs.get("action", "")
        host = kwargs.get("host", "")
        user = kwargs.get("user", "")
        password = kwargs.get("password", "")
        port = kwargs.get("port")
        try:
            if action == "ftp_list":
                return self._ftp_list(host, user, password, kwargs.get("path", ""), port)
            if action == "ftp_download":
                return self._ftp_download(host, user, password, kwargs.get("remote_path", ""), kwargs.get("local_path", ""), port)
            if action == "ftp_upload":
                return self._ftp_upload(host, user, password, kwargs.get("remote_path", ""), kwargs.get("local_path", ""), port)
            if action == "sftp_list":
                return self._sftp_list(host, user, password, kwargs.get("path", ""), port)
            if action == "sftp_download":
                return self._sftp_download(host, user, password, kwargs.get("remote_path", ""), kwargs.get("local_path", ""), port)
            if action == "sftp_upload":
                return self._sftp_upload(host, user, password, kwargs.get("remote_path", ""), kwargs.get("local_path", ""), port)
            if action in ("smb_list", "smb_download", "smb_upload"):
                share = kwargs.get("share", "")
                if not share:
                    return {"success": False, "error": "SMB 操作缺少 share 参数"}
                if action == "smb_list":
                    return self._smb_list(host, share, user, password, kwargs.get("path", ""))
                if action == "smb_download":
                    return self._smb_download(host, share, user, password, kwargs.get("remote_path", ""), kwargs.get("local_path", ""))
                return self._smb_upload(host, share, user, password, kwargs.get("remote_path", ""), kwargs.get("local_path", ""))
            return {"success": False, "error": f"未知操作: {action}"}
        except Exception as e:
            return {"success": False, "error": f"网络操作失败: {e}"}

    # ---------- FTP（内置 ftplib） ----------

    def _ftp(self, host, user, password, port):
        from ftplib import FTP

        ftp = FTP()
        ftp.connect(host, port or 21, timeout=20)
        ftp.login(user, password)
        return ftp

    def _ftp_list(self, host, user, password, path, port) -> dict:
        ftp = self._ftp(host, user, password, port)
        try:
            if path:
                ftp.cwd(path)
            items = ftp.nlst()
            return {"success": True, "content": items, "count": len(items)}
        finally:
            ftp.quit()

    def _ftp_download(self, host, user, password, remote_path, local_path, port) -> dict:
        if not remote_path:
            return {"success": False, "error": "缺少 remote_path 参数"}
        if not local_path:
            local_path = os.path.join(self.save_dir, os.path.basename(remote_path))
        ftp = self._ftp(host, user, password, port)
        try:
            with open(local_path, "wb") as f:
                ftp.retrbinary(f"RETR {remote_path}", f.write)
            return {"success": True, "message": f"已下载 -> {local_path}", "path": local_path}
        finally:
            ftp.quit()

    def _ftp_upload(self, host, user, password, remote_path, local_path, port) -> dict:
        if not remote_path or not local_path:
            return {"success": False, "error": "缺少 remote_path 或 local_path 参数"}
        ftp = self._ftp(host, user, password, port)
        try:
            with open(local_path, "rb") as f:
                ftp.storbinary(f"STOR {remote_path}", f)
            return {"success": True, "message": f"已上传 {local_path} -> {remote_path}"}
        finally:
            ftp.quit()

    # ---------- SFTP（paramiko） ----------

    def _sftp(self, host, user, password, port):
        import paramiko

        client = paramiko.SSHClient()
        client.set_missing_host_key_policy(paramiko.AutoAddPolicy())
        client.connect(host, port=port or 22, username=user, password=password, timeout=20)
        return client, client.open_sftp()

    def _sftp_list(self, host, user, password, path, port) -> dict:
        client, sftp = self._sftp(host, user, password, port)
        try:
            items = sftp.listdir(path or ".")
            return {"success": True, "content": items, "count": len(items)}
        finally:
            sftp.close()
            client.close()

    def _sftp_download(self, host, user, password, remote_path, local_path, port) -> dict:
        if not remote_path:
            return {"success": False, "error": "缺少 remote_path 参数"}
        if not local_path:
            local_path = os.path.join(self.save_dir, os.path.basename(remote_path))
        client, sftp = self._sftp(host, user, password, port)
        try:
            sftp.get(remote_path, local_path)
            return {"success": True, "message": f"已下载 -> {local_path}", "path": local_path}
        finally:
            sftp.close()
            client.close()

    def _sftp_upload(self, host, user, password, remote_path, local_path, port) -> dict:
        if not remote_path or not local_path:
            return {"success": False, "error": "缺少 remote_path 或 local_path 参数"}
        client, sftp = self._sftp(host, user, password, port)
        try:
            sftp.put(local_path, remote_path)
            return {"success": True, "message": f"已上传 {local_path} -> {remote_path}"}
        finally:
            sftp.close()
            client.close()

    # ---------- SMB（smbprotocol） ----------

    def _smb(self, host, share, user, password):
        import uuid

        from smbprotocol.connection import Connection
        from smbprotocol.session import Session
        from smbprotocol.tree import TreeConnect

        conn = Connection(uuid.uuid4(), host, 445)
        conn.connect()
        session = Session(conn, user, password)
        session.connect()
        tree = TreeConnect(session, rf"\\{host}\{share}")
        tree.connect()
        return tree

    def _smb_list(self, host, share, user, password, path) -> dict:
        import uuid

        from smbprotocol.connection import Connection
        from smbprotocol.session import Session
        from smbprotocol.tree import TreeConnect
        from smbprotocol.open import Open, FilePipePrinterAccessMask, CreateOptions, ImpersonationLevel, FileAttributes, QueryDirectoryInfo

        tree = self._smb(host, share, user, password)
        try:
            import smbprotocol.open as open_mod

            o = Open(tree, path or "")
            o.create(
                desired_access=open_mod.FilePipePrinterAccessMask.FILE_LIST_DIRECTORY,
                file_attributes=FileAttributes.FILE_ATTRIBUTE_DIRECTORY,
                share_access=open_mod.FilePipePrinterAccessMask.FILE_READ_DATA,
                create_disposition=open_mod.CreateDisposition.FILE_OPEN,
                create_options=CreateOptions.FILE_DIRECTORY_FILE,
            )
            names = []
            for info in o.query_directory(QueryDirectoryInfo.FileBothDirectoryInformation):
                name = info.get("file_name", b"").decode("utf-8", errors="replace")
                if name not in ("", ".", ".."):
                    names.append(name)
            o.close()
            return {"success": True, "content": names, "count": len(names)}
        finally:
            tree.disconnect()

    def _smb_download(self, host, share, user, password, remote_path, local_path) -> dict:
        if not remote_path:
            return {"success": False, "error": "缺少 remote_path 参数"}
        if not local_path:
            local_path = os.path.join(self.save_dir, os.path.basename(remote_path))
        tree = self._smb(host, share, user, password)
        try:
            import smbprotocol.open as open_mod

            o = open_mod.Open(tree, remote_path)
            o.create(
                desired_access=open_mod.FilePipePrinterAccessMask.FILE_READ_DATA,
                file_attributes=open_mod.FileAttributes.FILE_ATTRIBUTE_NORMAL,
                share_access=open_mod.FilePipePrinterAccessMask.FILE_READ_DATA,
                create_disposition=open_mod.CreateDisposition.FILE_OPEN,
            )
            with open(local_path, "wb") as f:
                while True:
                    chunk = o.read(0, 65536)
                    if not chunk:
                        break
                    f.write(chunk)
            o.close()
            return {"success": True, "message": f"已下载 -> {local_path}", "path": local_path}
        finally:
            tree.disconnect()

    def _smb_upload(self, host, share, user, password, remote_path, local_path) -> dict:
        if not remote_path or not local_path:
            return {"success": False, "error": "缺少 remote_path 或 local_path 参数"}
        tree = self._smb(host, share, user, password)
        try:
            import smbprotocol.open as open_mod

            o = open_mod.Open(tree, remote_path)
            o.create(
                desired_access=open_mod.FilePipePrinterAccessMask.FILE_WRITE_DATA,
                file_attributes=open_mod.FileAttributes.FILE_ATTRIBUTE_NORMAL,
                share_access=open_mod.FilePipePrinterAccessMask.FILE_READ_DATA,
                create_disposition=open_mod.CreateDisposition.FILE_OVERWRITE_IF,
            )
            with open(local_path, "rb") as f:
                o.write(f.read())
            o.close()
            return {"success": True, "message": f"已上传 {local_path} -> {remote_path}"}
        finally:
            tree.disconnect()

    def on_load(self):
        logger.info("网络工具已加载（ftplib + paramiko + smbprotocol 开源组装）")

    def on_unload(self):
        logger.info("网络工具已卸载")
