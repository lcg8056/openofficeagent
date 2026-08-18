"""
文件系统工具插件 - Agent 读写本地磁盘文件
参考架构文档"文件系统能力"章节设计

安全模型：
- 默认沙箱：只能访问工作目录（默认 ~/AgentBrowserWorkspace）
- 默认拒绝：沙箱外的路径需要用户授权（permission_handler 弹窗确认）
- 路径校验：normpath 规范化，防目录穿越
- 操作日志：所有文件操作记录日志
"""

import os
import json
import csv
import shutil
from typing import Dict, List, Any, Optional, Callable
from datetime import datetime

from sdk.plugin_base import ToolPlugin

try:
    from loguru import logger
except ImportError:
    import logging

    logging.basicConfig(level=logging.INFO)
    logger = logging.getLogger("agentbrowser")


class FileSystemTool(ToolPlugin):
    """文件系统操作工具"""

    def __init__(self):
        self.config: dict = {}
        self.workspace: str = os.path.expanduser("~/AgentBrowserWorkspace")
        self.allowed_paths: List[str] = []
        self.permission_handler: Optional[Callable] = None

    def get_name(self) -> str:
        return "file_system"

    def get_version(self) -> str:
        return "1.0.0"

    def configure(self, config: dict):
        super().configure(config)
        workspace = self.config.get("workspace", "~/AgentBrowserWorkspace")
        self.workspace = os.path.abspath(os.path.expanduser(workspace))
        os.makedirs(self.workspace, exist_ok=True)
        self.allowed_paths = [self.workspace]
        self.allowed_paths.extend(self._load_permissions())

    def set_permission_handler(self, handler: Optional[Callable]):
        """注入权限确认回调 handler(path, action) -> bool（由 UI 层提供）"""
        self.permission_handler = handler

    def get_type(self) -> str:
        return "tool"

    def get_description(self) -> str:
        return f"""
文件系统工具 - 读写本地磁盘文件（沙箱目录: {self.workspace}）
支持的操作:
- read: 读取文件内容 (txt, json, csv, md, log, py...)
- write: 写入文件
- list: 列出目录内容
- mkdir: 创建目录
- delete: 删除文件/目录
- exists: 检查是否存在
- move: 移动/重命名
- get_info: 获取文件信息
"""

    def get_parameters_schema(self) -> dict:
        return {
            "type": "object",
            "properties": {
                "action": {
                    "type": "string",
                    "description": "操作类型: read, write, list, mkdir, delete, exists, move, get_info",
                    "enum": ["read", "write", "list", "mkdir", "delete", "exists", "move", "get_info"],
                },
                "path": {"type": "string", "description": "文件或目录路径（相对工作目录或绝对路径）"},
                "content": {"type": "string", "description": "写入的内容（仅 write 操作）"},
                "new_path": {"type": "string", "description": "目标路径（仅 move 操作）"},
            },
            "required": ["action", "path"],
        }

    # ---------- 执行 ----------

    def execute(self, page, **kwargs) -> dict:
        action = kwargs.get("action", "")
        path = kwargs.get("path", "")

        # 空路径默认指向工作目录（list/mkdir 等目录操作）
        if not path and action in ("list", "mkdir"):
            path = self.workspace

        full_path = self._safe_path(path)
        if full_path is None:
            # 不在授权范围：请求用户授权
            if self._request_permission(path, action):
                full_path = self._resolve_path(path)
                if full_path is None:
                    return {"success": False, "error": f"路径无效: {path}"}
            else:
                return {
                    "success": False,
                    "error": f"用户拒绝了文件访问: {path}",
                    "allowed_paths": self.allowed_paths,
                }

        try:
            if action == "read":
                return self._read_file(full_path)
            elif action == "write":
                content = kwargs.get("content", "")
                return self._write_file(full_path, content)
            elif action == "list":
                return self._list_directory(full_path)
            elif action == "mkdir":
                return self._create_directory(full_path)
            elif action == "delete":
                return self._delete(full_path)
            elif action == "exists":
                return self._check_exists(full_path)
            elif action == "move":
                new_path = kwargs.get("new_path", "")
                new_full = self._safe_path(new_path)
                if new_full is None and self._request_permission(new_path, "move"):
                    new_full = self._resolve_path(new_path)
                return self._move(full_path, new_full)
            elif action == "get_info":
                return self._get_file_info(full_path)
            else:
                return {"success": False, "error": f"未知操作: {action}"}
        except Exception as e:
            logger.exception(f"文件操作失败: {action} {path}")
            return {"success": False, "error": str(e)}

    # ---------- 路径与权限 ----------

    def _resolve_path(self, path: str) -> Optional[str]:
        """把用户给的路径解析为绝对路径（不校验授权）"""
        if not path:
            return None
        if not os.path.isabs(path):
            path = os.path.join(self.workspace, path)
        return os.path.abspath(os.path.normpath(path))

    def _safe_path(self, path: str) -> Optional[str]:
        """安全检查：解析并校验路径在授权范围内（防目录穿越）"""
        full = self._resolve_path(path)
        if full is None:
            return None
        for allowed in self.allowed_paths:
            allowed_norm = os.path.normpath(os.path.abspath(allowed))
            if full == allowed_norm or full.startswith(allowed_norm + os.sep):
                return full
        return None

    def _request_permission(self, path: str, action: str) -> bool:
        """请求用户授权访问路径；无 handler 时默认拒绝（安全默认）"""
        if self.permission_handler is not None:
            allowed = self.permission_handler(path, action)
            if allowed:
                parent = os.path.dirname(self._resolve_path(path) or self.workspace)
                if parent not in self.allowed_paths:
                    self.allowed_paths.append(parent)
                    self._save_permissions()
            return bool(allowed)
        logger.warning(f"文件访问被拒绝（无授权回调）: {path}")
        return False

    def add_allowed_path(self, path: str):
        """手动添加授权目录"""
        path = os.path.abspath(os.path.normpath(path))
        if path not in self.allowed_paths:
            self.allowed_paths.append(path)
            self._save_permissions()

    def _load_permissions(self) -> List[str]:
        """加载持久化授权目录"""
        perm_file = os.path.join(os.path.dirname(__file__), "permissions.json")
        try:
            if os.path.exists(perm_file):
                with open(perm_file, "r", encoding="utf-8") as f:
                    return json.load(f).get("allowed_paths", [])
        except Exception as e:
            logger.error(f"加载权限配置失败: {e}")
        return []

    def _save_permissions(self):
        """保存授权目录到 permissions.json"""
        perm_file = os.path.join(os.path.dirname(__file__), "permissions.json")
        try:
            with open(perm_file, "w", encoding="utf-8") as f:
                json.dump(
                    {"allowed_paths": [p for p in self.allowed_paths if p != self.workspace]},
                    f,
                    indent=2,
                    ensure_ascii=False,
                )
        except Exception as e:
            logger.error(f"保存权限配置失败: {e}")

    # ---------- 文件操作 ----------

    def _read_file(self, path: str) -> dict:
        if not os.path.exists(path):
            return {"success": False, "error": f"文件不存在: {path}"}
        ext = os.path.splitext(path)[1].lower()
        try:
            if ext == ".json":
                with open(path, "r", encoding="utf-8") as f:
                    content = json.load(f)
                return {"success": True, "content": content, "type": "json", "path": path}
            elif ext == ".csv":
                with open(path, "r", encoding="utf-8") as f:
                    reader = csv.DictReader(f)
                    content = list(reader)
                return {"success": True, "content": content, "type": "csv", "path": path}
            else:
                with open(path, "r", encoding="utf-8", errors="replace") as f:
                    content = f.read()
                return {"success": True, "content": content, "type": "text", "path": path}
        except Exception as e:
            return {"success": False, "error": f"读取文件失败: {e}"}

    def _write_file(self, path: str, content: Any) -> dict:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        try:
            if isinstance(content, (dict, list)):
                with open(path, "w", encoding="utf-8") as f:
                    json.dump(content, f, indent=2, ensure_ascii=False)
            else:
                with open(path, "w", encoding="utf-8") as f:
                    f.write(str(content))
            logger.info(f"文件已写入: {path}")
            return {
                "success": True,
                "message": f"文件已保存: {path}",
                "path": path,
                "size": os.path.getsize(path),
            }
        except Exception as e:
            return {"success": False, "error": f"写入文件失败: {e}"}

    def _list_directory(self, path: str) -> dict:
        if not os.path.exists(path):
            return {"success": False, "error": f"目录不存在: {path}"}
        if not os.path.isdir(path):
            return {"success": False, "error": f"不是目录: {path}"}
        items = []
        for item in sorted(os.listdir(path)):
            full = os.path.join(path, item)
            try:
                items.append({
                    "name": item,
                    "is_dir": os.path.isdir(full),
                    "size": os.path.getsize(full) if os.path.isfile(full) else None,
                    "modified": datetime.fromtimestamp(os.path.getmtime(full)).isoformat(timespec="seconds"),
                })
            except OSError:
                continue
        return {"success": True, "path": path, "items": items, "count": len(items)}

    def _create_directory(self, path: str) -> dict:
        os.makedirs(path, exist_ok=True)
        return {"success": True, "message": f"目录已创建: {path}"}

    def _delete(self, path: str) -> dict:
        if not os.path.exists(path):
            return {"success": False, "error": f"不存在: {path}"}
        if os.path.isdir(path):
            shutil.rmtree(path)
        else:
            os.remove(path)
        logger.warning(f"文件已删除: {path}")
        return {"success": True, "message": f"已删除: {path}"}

    def _check_exists(self, path: str) -> dict:
        exists = os.path.exists(path)
        return {
            "success": True,
            "exists": exists,
            "is_dir": os.path.isdir(path) if exists else False,
            "path": path,
        }

    def _move(self, src: str, dst: Optional[str]) -> dict:
        if dst is None:
            return {"success": False, "error": "目标路径不在授权范围内或未获授权"}
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        os.rename(src, dst)
        return {"success": True, "message": f"已移动: {src} -> {dst}", "new_path": dst}

    def _get_file_info(self, path: str) -> dict:
        if not os.path.exists(path):
            return {"success": False, "error": f"不存在: {path}"}
        stat = os.stat(path)
        return {
            "success": True,
            "path": path,
            "name": os.path.basename(path),
            "is_dir": os.path.isdir(path),
            "size": stat.st_size,
            "created": datetime.fromtimestamp(stat.st_ctime).isoformat(timespec="seconds"),
            "modified": datetime.fromtimestamp(stat.st_mtime).isoformat(timespec="seconds"),
        }

    # ---------- 生命周期 ----------

    def on_load(self):
        logger.info(f"文件系统工具已加载，工作目录: {self.workspace}")

    def on_unload(self):
        logger.info("文件系统工具已卸载")
