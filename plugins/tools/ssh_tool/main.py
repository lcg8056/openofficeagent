"""
SSH 远程连接工具插件 - 由 paramiko 开源库组装
- exec: 在远程服务器执行命令（参数: host, user, password, command, port 可选）
- upload: 上传文件（参数: host, user, password, local_path, remote_path, port 可选）
- download: 下载文件（参数: host, user, password, remote_path, local_path 可选, port 可选）
- test: 测试连接（参数: host, user, password, port 可选）
场景："通过 SSH 把文件上传到服务器" / "在服务器上运行部署脚本"
"""

import os

from sdk.plugin_base import ToolPlugin

try:
    from loguru import logger
except ImportError:
    import logging

    logging.basicConfig(level=logging.INFO)
    logger = logging.getLogger("agentbrowser")


class SshTool(ToolPlugin):
    """SSH 远程工具（paramiko 组装）"""

    def get_name(self) -> str:
        return "ssh_tool"

    def get_version(self) -> str:
        return "1.0.0"

    def get_description(self) -> str:
        return """
SSH 远程连接（paramiko 开源库组装）
- exec: 执行远程命令（参数: host, user, password, command, port 可选）
- upload: 上传文件（参数: host, user, password, local_path, remote_path）
- download: 下载文件（参数: host, user, password, remote_path, local_path 可选）
- test: 测试连接（参数: host, user, password）
"""

    def get_parameters_schema(self) -> dict:
        return {
            "type": "object",
            "properties": {
                "action": {
                    "type": "string",
                    "description": "操作: exec, upload, download, test",
                    "enum": ["exec", "upload", "download", "test"],
                },
                "host": {"type": "string", "description": "服务器地址"},
                "port": {"type": "integer", "description": "SSH 端口（默认 22）"},
                "user": {"type": "string", "description": "用户名"},
                "password": {"type": "string", "description": "密码"},
                "command": {"type": "string", "description": "远程命令（exec）"},
                "local_path": {"type": "string", "description": "本地路径"},
                "remote_path": {"type": "string", "description": "远程路径"},
            },
            "required": ["action", "host", "user", "password"],
        }

    def _connect(self, host, user, password, port):
        import paramiko

        client = paramiko.SSHClient()
        client.set_missing_host_key_policy(paramiko.AutoAddPolicy())
        client.connect(host, port=port or 22, username=user, password=password, timeout=20)
        return client

    def execute(self, page, **kwargs) -> dict:
        action = kwargs.get("action", "")
        host = kwargs.get("host", "")
        user = kwargs.get("user", "")
        password = kwargs.get("password", "")
        port = kwargs.get("port")
        try:
            if action == "test":
                client = self._connect(host, user, password, port)
                client.close()
                return {"success": True, "message": f"SSH 连接成功: {host}"}
            if action == "exec":
                command = kwargs.get("command", "")
                if not command:
                    return {"success": False, "error": "缺少 command 参数"}
                client = self._connect(host, user, password, port)
                try:
                    stdin, stdout, stderr = client.exec_command(command, timeout=60)
                    out = stdout.read().decode("utf-8", errors="replace")
                    err = stderr.read().decode("utf-8", errors="replace")
                    exit_code = stdout.channel.recv_exit_status()
                    return {
                        "success": exit_code == 0,
                        "content": out[:5000],
                        "stderr": err[:2000],
                        "exit_code": exit_code,
                    }
                finally:
                    client.close()
            if action == "upload":
                if not kwargs.get("local_path") or not kwargs.get("remote_path"):
                    return {"success": False, "error": "缺少 local_path/remote_path 参数"}
                client = self._connect(host, user, password, port)
                try:
                    sftp = client.open_sftp()
                    try:
                        sftp.put(kwargs["local_path"], kwargs["remote_path"])
                    finally:
                        sftp.close()
                    return {"success": True, "message": f"已上传 {kwargs['local_path']} -> {kwargs['remote_path']}"}
                finally:
                    client.close()
            if action == "download":
                if not kwargs.get("remote_path"):
                    return {"success": False, "error": "缺少 remote_path 参数"}
                local = kwargs.get("local_path") or os.path.join(
                    os.path.expanduser("~/AgentBrowserWorkspace/ssh"),
                    os.path.basename(kwargs["remote_path"]),
                )
                client = self._connect(host, user, password, port)
                try:
                    sftp = client.open_sftp()
                    try:
                        os.makedirs(os.path.dirname(local), exist_ok=True)
                        sftp.get(kwargs["remote_path"], local)
                    finally:
                        sftp.close()
                    return {"success": True, "message": f"已下载 -> {local}", "path": local}
                finally:
                    client.close()
            return {"success": False, "error": f"未知操作: {action}"}
        except Exception as e:
            return {"success": False, "error": f"SSH 操作失败: {e}"}

    def on_load(self):
        logger.info("SSH 工具已加载（paramiko 开源组装）")

    def on_unload(self):
        logger.info("SSH 工具已卸载")
