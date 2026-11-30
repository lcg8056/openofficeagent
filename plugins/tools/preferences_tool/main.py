"""
用户偏好/习惯工具插件 - 由 pyyaml 开源库组装
读写 ~/.openofficeagent/preferences/user_preferences.yaml（人类可读 YAML）

基础偏好（v1）：
- get: 读取偏好（key，支持点号路径）
- set: 写入/更新偏好（key, value）
- get_all: 获取全部偏好
- reset: 恢复默认偏好

习惯强化（v2）：
- habit_record: 记录一次习惯事件（key, value, context），累计次数/最近时间
- habit_stats: 习惯统计（按频率排序，含 last_at / 首次时间）
- habit_forget: 清除某条习惯
- recommend: 基于习惯 + 当前上下文推荐偏好设置（如高频 dark 图表 → chart_style）
- merge_profile: 接收画像字段批量写入 user.* 命名空间（画像→偏好闭环）

所有写入原子化（临时文件 + os.replace），避免并发/中断导致 YAML 损坏。
"""

import os
import copy
import threading
from datetime import datetime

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
    # v2 新增：习惯数据区（用户行为自动沉淀）
    "habits": {},
}


class PreferencesTool(ToolPlugin):
    """用户偏好工具（含习惯统计与推荐）"""

    def __init__(self):
        self.config: dict = {}
        self.file_path: str = os.path.expanduser(
            "~/.openofficeagent/preferences/user_preferences.yaml"
        )
        self._lock = threading.RLock()

    def get_name(self) -> str:
        return "preferences_tool"

    def get_version(self) -> str:
        return "2.0.0"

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
        """首次启动自动生成默认偏好模板（已存在则补齐新字段）"""
        with self._lock:
            if not os.path.exists(self.file_path):
                self._save(copy.deepcopy(DEFAULT_PREFERENCES))
                logger.info(f"已生成默认偏好: {self.file_path}")
            else:
                # 增量补齐新字段（如 v2 的 habits），不覆盖既有值
                data = self._load_unlocked()
                merged = copy.deepcopy(DEFAULT_PREFERENCES)
                self._deep_merge(merged, data)
                if merged != data:
                    self._save(merged)

    def _load(self) -> dict:
        with self._lock:
            return self._load_unlocked()

    def _load_unlocked(self) -> dict:
        import yaml

        if not os.path.exists(self.file_path):
            return copy.deepcopy(DEFAULT_PREFERENCES)
        try:
            with open(self.file_path, "r", encoding="utf-8") as f:
                data = yaml.safe_load(f) or {}
            merged = copy.deepcopy(DEFAULT_PREFERENCES)
            self._deep_merge(merged, data)
            return merged
        except Exception as e:
            logger.error(f"加载偏好失败: {e}")
            return copy.deepcopy(DEFAULT_PREFERENCES)

    def _save(self, data: dict):
        """原子写入：临时文件 + os.replace，防中断损坏"""
        import yaml

        parent = os.path.dirname(self.file_path) or "."
        os.makedirs(parent, exist_ok=True)
        tmp = self.file_path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            yaml.safe_dump(data, f, allow_unicode=True, sort_keys=False)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, self.file_path)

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
用户偏好与习惯工具（pyyaml 开源组装）
基础：
- get: 读取偏好（key，如 user.name / output.chart_style）
- set: 写入偏好（key, value，如 set("user.role", "产品经理")）
- get_all: 获取全部偏好
- reset: 恢复默认偏好
习惯强化：
- habit_record: 记录习惯事件（key, value 可选, context 可选）→ 累计次数/最近时间
- habit_stats: 习惯统计（按频率排序，返回 top N）
- habit_forget: 清除某条习惯（key）
- recommend: 基于习惯推荐偏好（可选 context；返回 recommendations 列表与理由）
- merge_profile: 批量写入画像字段（fields: {点号键: 值}，如 {"user.name":"张三"}）
"""

    def get_parameters_schema(self) -> dict:
        return {
            "type": "object",
            "properties": {
                "action": {
                    "type": "string",
                    "description": "操作: get, set, get_all, reset, habit_record, habit_stats, habit_forget, recommend, merge_profile",
                    "enum": ["get", "set", "get_all", "reset", "habit_record", "habit_stats", "habit_forget", "recommend", "merge_profile"],
                },
                "key": {"type": "string", "description": "偏好键（点号路径）/习惯键"},
                "value": {"description": "偏好值 / 习惯值"},
                "context": {"type": "string", "description": "习惯发生上下文（可选）"},
                "limit": {"type": "integer", "description": "habit_stats 返回条数（默认 10）"},
                "fields": {"type": "object", "description": "merge_profile 的批量字段 {点号键: 值}"},
            },
            "required": ["action"],
        }

    def execute(self, page, **kwargs) -> dict:
        action = kwargs.get("action", "")
        with self._lock:
            try:
                if action == "get_all":
                    return {"success": True, "content": self._load_unlocked()}
                if action == "get":
                    key = kwargs.get("key", "")
                    if not key:
                        return {"success": False, "error": "缺少 key 参数"}
                    value = self._get_by_path(self._load_unlocked(), key)
                    return {"success": True, "key": key, "content": value}
                if action == "set":
                    key = kwargs.get("key", "")
                    value = kwargs.get("value")
                    if not key:
                        return {"success": False, "error": "缺少 key 参数"}
                    data = self._load_unlocked()
                    self._set_by_path(data, key, value)
                    self._save(data)
                    logger.info(f"偏好已更新: {key} = {value}")
                    return {"success": True, "message": f"已保存偏好 {key} = {value}"}
                if action == "reset":
                    self._save(copy.deepcopy(DEFAULT_PREFERENCES))
                    return {"success": True, "message": "偏好已恢复默认"}
                if action == "habit_record":
                    return self._habit_record(
                        kwargs.get("key", ""), kwargs.get("value"), kwargs.get("context", "")
                    )
                if action == "habit_stats":
                    return self._habit_stats(int(kwargs.get("limit", 10) or 10))
                if action == "habit_forget":
                    return self._habit_forget(kwargs.get("key", ""))
                if action == "recommend":
                    return self._recommend(kwargs.get("context", ""))
                if action == "merge_profile":
                    return self._merge_profile(kwargs.get("fields", {}))
                return {"success": False, "error": f"未知操作: {action}"}
            except Exception as e:
                return {"success": False, "error": f"偏好操作失败: {e}"}

    # ---------- 习惯强化实现 ----------

    def _habit_record(self, key: str, value, context: str) -> dict:
        if not key:
            return {"success": False, "error": "缺少 key 参数"}
        data = self._load_unlocked()
        habits = data.setdefault("habits", {})
        now = datetime.now().isoformat(timespec="seconds")
        entry = habits.get(key) or {
            "count": 0,
            "first_at": now,
            "last_at": now,
            "values": {},
            "contexts": [],
        }
        entry["count"] = int(entry.get("count", 0)) + 1
        entry["last_at"] = now
        if value is not None:
            # 记录最频繁取值（Top 5）
            vc = entry.setdefault("values", {})
            sval = str(value)
            vc[sval] = int(vc.get(sval, 0)) + 1
            entry["values"] = dict(
                sorted(vc.items(), key=lambda x: -x[1])[:5]
            )
        if context:
            ctxs = entry.setdefault("contexts", [])
            if context not in ctxs:
                ctxs.append(context)
                entry["contexts"] = ctxs[-5:]
        habits[key] = entry
        data["habits"] = habits
        self._save(data)
        return {
            "success": True,
            "message": f"已记录习惯 {key}（第 {entry['count']} 次）",
            "count": entry["count"],
        }

    def _habit_stats(self, limit: int) -> dict:
        habits = self._load_unlocked().get("habits", {})
        items = []
        for k, v in habits.items():
            item = {"key": k, "count": int(v.get("count", 0)),
                    "first_at": v.get("first_at"), "last_at": v.get("last_at")}
            vals = v.get("values", {})
            if vals:
                item["top_value"] = max(vals.items(), key=lambda x: x[1])[0]
            items.append(item)
        items.sort(key=lambda x: -x["count"])
        return {"success": True, "content": items[:max(1, min(limit, 50))], "count": len(items[:max(1, min(limit, 50))])}

    def _habit_forget(self, key: str) -> dict:
        if not key:
            return {"success": False, "error": "缺少 key 参数"}
        data = self._load_unlocked()
        habits = data.get("habits", {})
        if key not in habits:
            return {"success": True, "message": f"习惯 {key} 不存在", "removed": False}
        del habits[key]
        data["habits"] = habits
        self._save(data)
        return {"success": True, "message": f"已清除习惯 {key}", "removed": True}

    def _recommend(self, context: str) -> dict:
        """基于习惯频率与取值，给出偏好推荐（不自动改写偏好，需 Agent/用户确认）"""
        data = self._load_unlocked()
        habits = data.get("habits", {})
        recs = []

        def top_value(key):
            entry = habits.get(key, {})
            vals = entry.get("values", {})
            if not vals:
                return None
            return max(vals.items(), key=lambda x: x[1])[0]

        # 规则：高频 chart_style 取值 → 推荐输出图表风格
        cv = top_value("output.chart_style")
        if cv and cv != self._get_by_path(data, "output.chart_style"):
            recs.append({"key": "output.chart_style", "value": cv,
                         "reason": "习惯中出现频率最高的图表风格"})

        fv = top_value("output.preferred_format")
        if fv and fv != self._get_by_path(data, "output.preferred_format"):
            recs.append({"key": "output.preferred_format", "value": fv,
                         "reason": "习惯中出现频率最高的输出格式"})

        # 高频工具/动作 → 推荐默认浏览器/工作区提示
        tool_entries = [
            (k, v) for k, v in habits.items() if k.startswith("tool.") or k.startswith("action.")
        ]
        tool_entries.sort(key=lambda x: -int(x[1].get("count", 0)))
        if tool_entries:
            k, v = tool_entries[0]
            recs.append({"key": "hint.frequent_tool", "value": k,
                         "reason": f"高频工具/动作（{v.get('count')} 次），可优先推荐"})

        if context:
            recs.append({"key": "hint.context", "value": context,
                         "reason": "本次上下文，供 Agent 决策参考"})

        return {"success": True, "content": recs, "count": len(recs),
                "note": "推荐不自动写入，确认后再用 set 应用"}

    def _merge_profile(self, fields: dict) -> dict:
        """画像→偏好闭环：批量写入 user.* 等画像字段"""
        if not isinstance(fields, dict) or not fields:
            return {"success": False, "error": "fields 必须是非空对象"}
        data = self._load_unlocked()
        applied = {}
        for k, v in fields.items():
            if not isinstance(k, str) or not k:
                continue
            # 仅允许写入画像相关命名空间，防止污染 habits 等内部结构
            if not (k.startswith("user.") or k.startswith("output.")
                    or k.startswith("work.") or k.startswith("privacy.")
                    or k.startswith("automation.")):
                return {"success": False,
                        "error": f"不允许写入非画像命名空间: {k}"}
            self._set_by_path(data, k, v)
            applied[k] = v
        if not applied:
            return {"success": False, "error": "没有可写入的字段"}
        self._save(data)
        logger.info(f"画像字段合并: {list(applied.keys())}")
        return {"success": True, "message": f"已合并 {len(applied)} 个画像字段", "applied": applied}

    def on_load(self):
        logger.info(f"偏好工具已加载（v2 含习惯统计，文件: {self.file_path}）")

    def on_unload(self):
        logger.info("偏好工具已卸载")
