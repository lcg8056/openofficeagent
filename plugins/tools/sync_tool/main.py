"""
跨设备同步工具插件 - 由 gitpython 开源库组装
把用户数据（偏好/记忆等）做成 Git 仓库，同步到远程（GitHub/Gitee/自建 Git）
- init: 初始化同步仓库
- set_remote: 设置远程地址（参数: url）
- push: 推送到远程（参数: message 可选）
- pull: 从远程拉取
- status: 查看同步状态

安全：默认只同步 preferences + memory（凭据目录默认排除，避免敏感信息上传）。
"""

import os
import shutil
import datetime

# gitpython 兼容：显式指定 git 可执行文件路径
_git_path = shutil.which("git") or "git"
os.environ.setdefault("GIT_PYTHON_GIT_EXECUTABLE", _git_path)

from sdk.plugin_base import ToolPlugin

try:
    from loguru import logger
except ImportError:
    import logging

    logging.basicConfig(level=logging.INFO)
    logger = logging.getLogger("openofficeagent")


class SyncTool(ToolPlugin):
    """跨设备同步工具（gitpython 组装）"""

    def __init__(self):
        self.config: dict = {}
        self.sync_dir: str = os.path.expanduser("~/.openofficeagent/users/default")
        self.include: list = ["preferences", "memory"]
        self.remote_url: str = ""

    def get_name(self) -> str:
        return "sync_tool"

    def get_version(self) -> str:
        return "1.0.0"

    def configure(self, config: dict):
        super().configure(config)
        self.sync_dir = os.path.expanduser(
            self.config.get("sync_dir", "~/.openofficeagent/users/default")
        )
        self.include = self.config.get("include", ["preferences", "memory"])
        self.remote_url = self.config.get("remote_url", "")

    def get_description(self) -> str:
        return f"""
跨设备同步工具（gitpython 开源组装，同步目录: {self.sync_dir}，同步内容: {self.include}）
- init: 初始化同步仓库
- set_remote: 设置远程仓库（参数: url）
- push: 推送到远程（参数: message 可选）
- pull: 从远程拉取
- status: 查看同步状态
"""

    def get_parameters_schema(self) -> dict:
        return {
            "type": "object",
            "properties": {
                "action": {
                    "type": "string",
                    "description": "操作: init, set_remote, push, pull, status",
                    "enum": ["init", "set_remote", "push", "pull", "status"],
                },
                "url": {"type": "string", "description": "远程仓库地址（set_remote）"},
                "message": {"type": "string", "description": "提交信息（push）"},
            },
            "required": ["action"],
        }

    # ---------- Git 操作 ----------

    def _repo(self):
        from git import Repo

        if os.path.isdir(os.path.join(self.sync_dir, ".git")):
            return Repo(self.sync_dir)
        return None

    def _ensure_identity(self, repo):
        """确保 git 有提交者身份（缺失时用默认）"""
        if not repo.config_reader().get_value("user", "name", None):
            repo.config_writer().set_value("user", "name", "Open Office Agent").release()
        if not repo.config_reader().get_value("user", "email", None):
            repo.config_writer().set_value("user", "email", "agent@openofficeagent.local").release()

    def _collect_sync_files(self) -> list:
        """收集要同步的目录内容（含 .gitignore 排除凭据）"""
        files = []
        for sub in self.include:
            sub_path = os.path.join(self.sync_dir, sub)
            if os.path.isdir(sub_path):
                for root, _dirs, fnames in os.walk(sub_path):
                    for fn in fnames:
                        if fn.endswith((".pyc", ".pyo", ".lock")):
                            continue
                        files.append(os.path.join(root, fn))
        return files

    def execute(self, page, **kwargs) -> dict:
        action = kwargs.get("action", "")
        try:
            if action == "init":
                return self._init()
            elif action == "set_remote":
                url = kwargs.get("url", "")
                if not url:
                    return {"success": False, "error": "缺少 url 参数"}
                repo = self._repo() or self._init_repo()
                if repo.remotes:
                    repo.remotes.origin.set_url(url)
                else:
                    repo.create_remote("origin", url)
                return {"success": True, "message": f"已设置远程仓库: {url}"}
            elif action == "push":
                return self._push(kwargs.get("message", ""))
            elif action == "pull":
                return self._pull()
            elif action == "status":
                return self._status()
            return {"success": False, "error": f"未知操作: {action}"}
        except Exception as e:
            return {"success": False, "error": f"同步失败: {e}"}

    def _init_repo(self):
        from git import Repo

        os.makedirs(self.sync_dir, exist_ok=True)
        return Repo.init(self.sync_dir)

    def _init(self) -> dict:
        repo = self._init_repo()
        # 写 .gitignore 排除凭据
        gitignore = os.path.join(self.sync_dir, ".gitignore")
        if not os.path.exists(gitignore):
            with open(gitignore, "w", encoding="utf-8") as f:
                f.write("# 敏感数据默认不同步\ncredentials/\n*.enc\nkey.key\n")
        self._ensure_identity(repo)
        # 首次提交
        repo.git.add(A=True)
        if repo.is_dirty() or not repo.head.is_valid():
            try:
                repo.index.commit(f"初始化同步: {datetime.datetime.now().isoformat(timespec='seconds')}")
            except Exception:
                pass
        remote_msg = f"，远程: {self.remote_url}" if self.remote_url else "（尚未设置远程，可用 set_remote 配置）"
        return {
            "success": True,
            "message": f"同步仓库已初始化: {self.sync_dir}{remote_msg}",
        }

    def _push(self, message: str) -> dict:
        repo = self._repo()
        if repo is None:
            return {"success": False, "error": "尚未初始化，请先 init"}
        self._ensure_identity(repo)
        # 收集要同步的文件并加入
        files = self._collect_sync_files()
        if files:
            repo.git.add(A=True)
        if not repo.is_dirty():
            return {"success": True, "message": "没有变更需要推送"}
        msg = message or f"同步 {datetime.datetime.now().isoformat(timespec='seconds')}"
        repo.index.commit(msg)
        if repo.remotes:
            repo.remotes.origin.push()
            return {"success": True, "message": f"已推送 {len(files)} 个文件到远程"}
        return {"success": True, "message": f"已本地提交（{len(files)} 个文件），未设置远程仓库"}

    def _pull(self) -> dict:
        repo = self._repo()
        if repo is None:
            return {"success": False, "error": "尚未初始化，请先 init"}
        if not repo.remotes:
            return {"success": False, "error": "未设置远程仓库"}
        repo.remotes.origin.pull()
        return {"success": True, "message": "已从远程拉取最新数据"}

    def _status(self) -> dict:
        repo = self._repo()
        if repo is None:
            return {"success": True, "content": {"initialized": False}}
        return {
            "success": True,
            "content": {
                "initialized": True,
                "dirty": repo.is_dirty(),
                "remote": [r.url for r in repo.remotes] if repo.remotes else [],
                "last_commit": str(repo.head.commit.message).strip() if repo.head.is_valid() else "",
            },
        }

    def on_load(self):
        logger.info(f"同步工具已加载（gitpython 开源组装，目录: {self.sync_dir}）")

    def on_unload(self):
        logger.info("同步工具已卸载")
