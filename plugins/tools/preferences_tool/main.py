"""
用户偏好工具插件 - 由 pyyaml 开源库组装
读写 ~/.openofficeagent/preferences/user_preferences.yaml（人类可读 YAML）
- get: 读取偏好（参数: key，支持点号路径如 user.name）
- set: 写入/更新偏好（参数: key, value）
- get_all: 获取全部偏好
- reset: 恢复默认偏好
首次启动自动生成默认偏好模板（用户画像/工作区/输出格式/隐私/自动化）。
"""

import os
import copy

from sdk.plugin_base import ToolPlugin

try:
    from loguru import logger
except ImportError:
    import logging

    logging.basicConfig(level=logging.INFO)
    logger = logging.getLogger("openofficeagent")


#: 默认偏好模板（文档规格）
DEFAULT_PREFERENCES = {
    "user": {
        "name": "",
        "role": "",
        "language": "zh-CN",
        "timezone": "Asia/Shanghai",
    },
    "work": {
        "default_workspace": "~/OOAWorkspace",
        "default_browser": "pyqt",  # pyqt | playwright
    },
    "output": {
        "preferred_format": "markdown",   # markdown | pdf | excel
        "chart_style": "light",           # light | dark
        "summarization_length": "medium", # short | medium | long
    },
    "privacy": {
        "auto_save_sessions": True,
        "clear_history_on_exit": False,
    },
    "automation": {
        "max_steps": 30,
        "default_timeout": 60,
        "confirm_dangerous_actions": True,
    },
}


class PreferencesTool(ToolPlugin):
    """用户偏好工具"""

    def __init__(self):
        self.config: dict = {}
        self.file_path: str = os.path.expanduser(
            "~/.openofficeagent/preferences/user_preferences.yaml"
        )

    def get_name(self) -> str:
        return "preferences_tool"

    def get_version(self) -> str:
        return "1.0.0"

    def configure(self, config: dict):
        super().configure(config)
        self.file_path = os.path.expanduser(
            self.config.get("file", "~/.openofficeagent/preferences/user_preferences.yaml")
        )
        parent = os.path.dirname(self.file_path)
        if parent:
            os.makedirs(parent, exist_ok=True)
        self._ensure_defaults()

    # ---------- 持久化 ----------

    def _ensure_defaults(self):
        """首次启动自动生成默认偏好模板"""
        if not os.path.exists(self.file_path):
            self._save(copy.deepcopy(DEFAULT_PREFERENCES))
            logger.info(f"已生成默认偏好: {self.file_path}")

    def _load(self) -> dict:
        import yaml

        if not os.path.exists(self.file_path):
            return copy.deepcopy(DEFAULT_PREFERENCES)
        try:
            with open(self.file_path, "r", encoding="utf-8") as f:
                data = yaml.safe_load(f) or {}
            # 合并默认值（新字段自动补齐）
            merged = copy.deepcopy(DEFAULT_PREFERENCES)
            self._deep_merge(merged, data)
            return merged
        except Exception as e:
            logger.error(f"加载偏好失败: {e}")
            return copy.deepcopy(DEFAULT_PREFERENCES)

    def _save(self, data: dict):
        import yaml

        with open(self.file_path, "w", encoding="utf-8") as f:
            yaml.safe_dump(data, f, allow_unicode=True, sort_keys=False)

    @staticmethod
    def _deep_merge(base: dict, override: dict):
        for k, v in override.items():
            if k in base and isinstance(base[k], dict) and isinstance(v, dict):
                PreferencesTool._deep_merge(base[k], v)
            else:
                base[k] = v

    @staticmethod
    def _get_by_path(data: dict, key: str):
        """按点号路径读取，如 user.name"""
        cur = data
        for part in key.split("."):
            if isinstance(cur, dict) and part in cur:
                cur = cur[part]
            else:
                return None
        return cur

    @staticmethod
    def _set_by_path(data: dict, key: str, value):
        """按点号路径写入，自动创建中间字典"""
        parts = key.split(".")
        cur = data
        for part in parts[:-1]:
            if part not in cur or not isinstance(cur[part], dict):
                cur[part] = {}
            cur = cur[part]
        cur[parts[-1]] = value

    # ---------- 执行 ----------

    def get_description(self) -> str:
        return """
用户偏好工具（pyyaml 开源组装）
- get: 读取偏好（参数: key，如 user.name / output.chart_style）
- set: 写入偏好（参数: key, value，如 set("user.role", "产品经理")）
- get_all: 获取全部偏好
- reset: 恢复默认偏好
"""

    def get_parameters_schema(self) -> dict:
        return {
            "type": "object",
            "properties": {
                "action": {
                    "type": "string",
                    "description": "操作: get, set, get_all, reset",
                    "enum": ["get", "set", "get_all", "reset"],
                },
                "key": {"type": "string", "description": "偏好键（点号路径，如 user.name）"},
                "value": {"description": "偏好值"},
            },
            "required": ["action"],
        }

    def execute(self, page, **kwargs) -> dict:
        action = kwargs.get("action", "")
        try:
            if action == "get_all":
                return {"success": True, "content": self._load()}
            if action == "get":
                key = kwargs.get("key", "")
                if not key:
                    return {"success": False, "error": "缺少 key 参数"}
                value = self._get_by_path(self._load(), key)
                return {"success": True, "key": key, "content": value}
            if action == "set":
                key = kwargs.get("key", "")
                value = kwargs.get("value")
                if not key:
                    return {"success": False, "error": "缺少 key 参数"}
                data = self._load()
                self._set_by_path(data, key, value)
                self._save(data)
                logger.info(f"偏好已更新: {key} = {value}")
                return {"success": True, "message": f"已保存偏好 {key} = {value}"}
            if action == "reset":
                self._save(copy.deepcopy(DEFAULT_PREFERENCES))
                return {"success": True, "message": "偏好已恢复默认"}
            return {"success": False, "error": f"未知操作: {action}"}
        except Exception as e:
            return {"success": False, "error": f"偏好操作失败: {e}"}

    def on_load(self):
        logger.info(f"偏好工具已加载（pyyaml 开源组装，文件: {self.file_path}）")

    def on_unload(self):
        logger.info("偏好工具已卸载")
