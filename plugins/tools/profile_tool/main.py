"""
用户画像工具插件 - 统一画像聚合（开源组装：pyyaml + sqlite3，均已有依赖）

文档《用户个性化与记忆系统》规划"画像由 preferences_tool + memory_tool 共同支撑，
不新增独立插件"，但实际缺失聚合层——本插件补齐这个缺口，作为只读聚合视图 + 受控回写。

数据源（不重复造轮子，不复制存储）：
- 偏好/画像字段：preferences_tool 的 user_preferences.yaml（user.* / output.* 等）
- 画像事实/角色/习惯：memory_tool 的 memory.db（user.* 键 + persona/preference/habit 分类）

动作：
- get_profile: 聚合完整画像（identity / preferences / habits / facts / confidence / sources / updated_at）
- profile_summary: 生成人读画像摘要文本（供 Agent 系统提示词/开场白使用）
- apply_to_preferences: 受控回写画像字段到 preferences_tool（需 min_confidence）
- learn_explicit: 从用户显式话语学习画像（"我叫X"/"我是X"/"偏好用Markdown" 等 regex，不引入 LLM）
- profile_field: 读取单个画像字段（优先偏好，其次记忆）
- profile_history: 画像字段的变更轨迹（来自记忆 updated_at）

所有画像字段附带 confidence 与来源，低置信字段不自动回写，避免污染偏好。
"""

import os
import re
import sqlite3
from datetime import datetime

from sdk.plugin_base import ToolPlugin

try:
    from loguru import logger
except ImportError:
    import logging

    logging.basicConfig(level=logging.INFO)
    logger = logging.getLogger("openofficeagent")


IDENTITY_KEYS = ("name", "role", "language", "timezone")
PREF_NAMESPACES = ("user", "output", "work", "privacy", "automation")


class ProfileTool(ToolPlugin):
    """统一用户画像聚合工具"""

    def __init__(self):
        self.config: dict = {}
        self.preferences_file: str = os.path.expanduser(
            "~/.openofficeagent/preferences/user_preferences.yaml"
        )
        self.memory_dir: str = os.path.expanduser("~/.openofficeagent/memory")
        self.profile_dir: str = os.path.expanduser("~/.openofficeagent/profile")

    def get_name(self) -> str:
        return "profile_tool"

    def get_version(self) -> str:
        return "1.0.0"

    def configure(self, config: dict):
        super().configure(config)
        self.preferences_file = os.path.expanduser(
            self.config.get("preferences_file", self.preferences_file)
        )
        self.memory_dir = os.path.expanduser(
            self.config.get("memory_dir", self.memory_dir)
        )
        self.profile_dir = os.path.expanduser(
            self.config.get("profile_dir", self.profile_dir)
        )
        os.makedirs(self.profile_dir, exist_ok=True)

    # ---------- 数据源读取 ----------

    def _load_preferences(self) -> dict:
        import yaml

        if not os.path.exists(self.preferences_file):
            return {}
        try:
            with open(self.preferences_file, "r", encoding="utf-8") as f:
                return yaml.safe_load(f) or {}
        except Exception as e:
            logger.debug(f"读取画像偏好源失败: {e}")
            return {}

    def _load_facts(self):
        db = os.path.join(self.memory_dir, "memory.db")
        if not os.path.exists(db):
            return []
        try:
            conn = sqlite3.connect(db)
            conn.row_factory = sqlite3.Row
            try:
                rows = conn.execute(
                    """SELECT key, value, category, importance, tags, updated_at FROM facts
                       WHERE key LIKE 'user.%' OR category IN ('persona','preference','habit')"""
                ).fetchall()
                return [dict(r) for r in rows]
            finally:
                conn.close()
        except Exception as e:
            logger.debug(f"读取画像记忆源失败: {e}")
            return []

    # ---------- 执行 ----------

    def get_description(self) -> str:
        return f"""
用户画像工具（统一聚合视图，只读偏好/记忆 + 受控回写）
- get_profile: 获取完整画像（identity/偏好/习惯/事实/置信度/来源/更新时间）
- profile_summary: 生成画像摘要文本（适合放进 Agent 上下文）
- profile_field: 读取单个画像字段（key 如 user.name）
- apply_to_preferences: 受控回写画像字段到 preferences_tool（fields + min_confidence，默认0.7）
- learn_explicit: 从显式话语学习画像（text，如"我叫张三，我是产品经理，偏好用Markdown"）
- profile_history: 画像字段变更轨迹
画像数据来自 preferences_tool（偏好）与 memory_tool（记忆），不重复存储。
"""

    def get_parameters_schema(self) -> dict:
        return {
            "type": "object",
            "properties": {
                "action": {"type": "string",
                           "description": "操作: get_profile, profile_summary, profile_field, apply_to_preferences, learn_explicit, profile_history",
                           "enum": ["get_profile", "profile_summary", "profile_field", "apply_to_preferences", "learn_explicit", "profile_history"]},
                "key": {"type": "string"},
                "text": {"type": "string"},
                "fields": {"type": "object"},
                "min_confidence": {"type": "number"},
            },
            "required": ["action"],
        }

    def execute(self, page, **kwargs) -> dict:
        action = kwargs.get("action", "")
        try:
            if action == "get_profile":
                return {"success": True, "content": self._build_profile()}
            if action == "profile_summary":
                return {"success": True, "content": self._summary(self._build_profile())}
            if action == "profile_field":
                return self._field(kwargs.get("key", ""))
            if action == "apply_to_preferences":
                return self._apply(kwargs.get("fields", {}),
                                   float(kwargs.get("min_confidence", 0.7) or 0.7))
            if action == "learn_explicit":
                return self._learn(kwargs.get("text", ""))
            if action == "profile_history":
                return self._history(kwargs.get("key"))
            return {"success": False, "error": f"未知操作: {action}"}
        except Exception as e:
            return {"success": False, "error": f"画像操作失败: {e}"}

    # ---------- 实现 ----------

    def _build_profile(self) -> dict:
        prefs = self._load_preferences()
        facts = self._load_facts()

        # 身份：偏好优先，记忆兜底
        identity = {}
        sources = {}
        for k in IDENTITY_KEYS:
            pv = (prefs.get("user") or {}).get(k, "")
            mv = next((f for f in facts if f["key"] == f"user.{k}"), None)
            if pv not in (None, ""):
                identity[k] = pv
                sources[f"user.{k}"] = "preferences"
            elif mv:
                identity[k] = mv["value"]
                sources[f"user.{k}"] = f"memory:{mv.get('category')}"

        # 偏好命名空间（去掉 habits 内部区）
        preferences = {}
        for ns in PREF_NAMESPACES:
            if ns in prefs and isinstance(prefs[ns], dict):
                preferences[ns] = dict(prefs[ns])

        # 习惯：来自 preferences_tool 的 habits 区
        habits_raw = prefs.get("habits") or {}
        habits = []
        for hk, hv in habits_raw.items():
            item = {"key": hk}
            if isinstance(hv, dict):
                item.update({
                    "count": int(hv.get("count", 0)),
                    "first_at": hv.get("first_at"),
                    "last_at": hv.get("last_at"),
                    "top_value": max(hv["values"].items(), key=lambda x: x[1])[0]
                    if isinstance(hv.get("values"), dict) and hv["values"] else None,
                })
            else:
                item["value"] = hv
            habits.append(item)
        habits.sort(key=lambda x: -x.get("count", 0))

        # 记忆事实（画像相关）
        fact_items = []
        for f in facts:
            val = f["value"]
            try:
                import json
                val = json.loads(val)
            except Exception:
                pass
            imp = float(f.get("importance") or 0.5)
            fact_items.append({
                "key": f["key"], "value": val, "category": f.get("category"),
                "importance": imp, "confidence": imp,
                "tags": f.get("tags"), "updated_at": f.get("updated_at"),
            })
        fact_items.sort(key=lambda x: -x["confidence"])

        # 整体置信度 = 身份已填字段比例 与 事实最高置信 的折中
        filled = sum(1 for v in identity.values() if v not in (None, ""))
        identity_ratio = filled / max(1, len(IDENTITY_KEYS))
        fact_conf = max([f["confidence"] for f in fact_items], default=0.0)
        confidence = round(0.6 * identity_ratio + 0.4 * fact_conf, 3)

        updated = max(
            [f.get("updated_at") or "" for f in fact_items]
            + [v.get("last_at") or "" for v in habits_raw.values() if isinstance(v, dict)]
            + [""],
        )

        return {
            "identity": identity,
            "preferences": preferences,
            "habits": habits,
            "facts": fact_items,
            "confidence": confidence,
            "sources": sources,
            "updated_at": updated or datetime.now().isoformat(timespec="seconds"),
            "counts": {
                "identity_fields": filled,
                "habit_keys": len(habits),
                "fact_keys": len(fact_items),
            },
        }

    @staticmethod
    def _summary(profile: dict) -> str:
        ident = profile.get("identity", {})
        lines = ["【用户画像摘要】"]
        name = ident.get("name") or "（未知姓名）"
        role = ident.get("role") or "（未知角色）"
        lines.append(f"- 身份：{name}，{role}，语言 {ident.get('language','-')}，时区 {ident.get('timezone','-')}")
        out = (profile.get("preferences") or {}).get("output", {})
        if out:
            lines.append(f"- 输出偏好：格式 {out.get('preferred_format','-')}，图表 {out.get('chart_style','-')}，摘要 {out.get('summarization_length','-')}")
        habits = profile.get("habits") or []
        if habits:
            top = habits[0]
            lines.append(f"- 最高频习惯：{top.get('key')}（{top.get('count')} 次）")
        facts = profile.get("facts") or []
        if facts:
            lines.append(f"- 画像事实 {len(facts)} 条，最高置信 {facts[0].get('confidence')}")
        lines.append(f"- 画像置信度：{profile.get('confidence')}")
        return "\n".join(lines)

    def _field(self, key: str) -> dict:
        if not key:
            return {"success": False, "error": "缺少 key 参数"}
        prefs = self._load_preferences()
        facts = self._load_facts()
        # 先看偏好点号路径
        cur = prefs
        for part in key.split("."):
            if isinstance(cur, dict) and part in cur:
                cur = cur[part]
            else:
                cur = None
                break
        if cur not in (None, ""):
            return {"success": True, "key": key, "content": cur, "source": "preferences"}
        mv = next((f for f in facts if f["key"] == key), None)
        if mv:
            return {"success": True, "key": key, "content": mv["value"],
                    "source": "memory", "confidence": float(mv.get("importance") or 0.5)}
        return {"success": True, "key": key, "content": None, "found": False}

    def _apply(self, fields: dict, min_confidence: float) -> dict:
        """受控回写：只把高置信画像字段写入 preferences_tool 文件"""
        if not isinstance(fields, dict) or not fields:
            return {"success": False, "error": "fields 必须是非空对象"}
        profile = self._build_profile()
        # 置信度映射：身份来自偏好=1.0；来自记忆用 importance；缺省用整体置信
        conf_map = {}
        for k in IDENTITY_KEYS:
            src = profile["sources"].get(f"user.{k}", "")
            conf_map[f"user.{k}"] = 1.0 if src == "preferences" else (
                next((f["confidence"] for f in profile["facts"] if f["key"] == f"user.{k}"), 0.5)
            )
        applied, rejected = [], []
        import yaml

        data = self._load_preferences()
        for k, v in fields.items():
            if not (isinstance(k, str)
                    and (k.startswith("user.") or k.startswith("output."))):
                rejected.append({"key": k, "reason": "非画像命名空间（仅 user.* / output.*）"})
                continue
            # 置信度来源：偏好已有=1.0 / 记忆证据=importance / 无证据=0.0
            # 无证据字段一律拒绝，绝不凭空猜填（与 form_engine 低置信拒填范式一致）
            if k not in conf_map:
                cur = data
                for part in k.split("."):
                    if isinstance(cur, dict) and part in cur:
                        cur = cur[part]
                    else:
                        cur = None
                        break
                conf_map[k] = 1.0 if cur not in (None, "") else 0.0
            conf = conf_map[k]
            if conf < min_confidence:
                rejected.append({"key": k, "reason": f"置信度 {conf} < {min_confidence}（无证据或证据不足）"})
                continue
            parts = k.split(".")
            cur = data
            for p in parts[:-1]:
                cur = cur.setdefault(p, {})
            cur[parts[-1]] = v
            applied.append({"key": k, "value": v, "confidence": conf})
        if applied:
            os.makedirs(os.path.dirname(self.preferences_file) or ".", exist_ok=True)
            tmp = self.preferences_file + ".tmp"
            with open(tmp, "w", encoding="utf-8") as f:
                yaml.safe_dump(data, f, allow_unicode=True, sort_keys=False)
            os.replace(tmp, self.preferences_file)
        return {"success": True, "applied": len(applied), "rejected": len(rejected),
                "content": {"applied": applied, "rejected": rejected}}

    def _learn(self, text: str) -> dict:
        """显式话语学习：regex 抽取，不引入 LLM"""
        if not text:
            return {"success": False, "error": "缺少 text 参数"}
        learned = {}
        m = re.search(r"我(?:叫|是)\s*([\u4e00-\u9fa5A-Za-z]{2,10})(?=[，,。！!\s]|$)", text)
        if m and "叫" in text:
            learned["user.name"] = m.group(1)
        m2 = re.search(r"我是\s*([\u4e00-\u9fa5A-Za-z]{2,15})(?:[，,。！!\s]|$)", text)
        if m2:
            learned["user.role"] = m2.group(1).rstrip("，,。！!")
        if re.search(r"(?:偏好|喜欢|用)\s*Markdown", text, re.I) or "markdown" in text.lower():
            learned["output.preferred_format"] = "markdown"
        if "暗色" in text or re.search(r"dark\s*主题|dark\s*chart", text, re.I):
            learned["output.chart_style"] = "dark"
        if "简体中文" in text or "中文" in text:
            learned["user.language"] = "zh-CN"
        if not learned:
            return {"success": True, "learned": 0, "content": {},
                    "note": "未识别到显式画像信息"}
        # 写入偏好文件（显式声明 → 置信 1.0）
        import yaml

        data = self._load_preferences()
        for k, v in learned.items():
            parts = k.split(".")
            cur = data
            for p in parts[:-1]:
                cur = cur.setdefault(p, {})
            cur[parts[-1]] = v
        os.makedirs(os.path.dirname(self.preferences_file) or ".", exist_ok=True)
        tmp = self.preferences_file + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            yaml.safe_dump(data, f, allow_unicode=True, sort_keys=False)
        os.replace(tmp, self.preferences_file)
        # 同步留痕到记忆（persona 分类，高重要度）
        db = os.path.join(self.memory_dir, "memory.db")
        if os.path.exists(db):
            try:
                conn = sqlite3.connect(db)
                now = datetime.now().isoformat(timespec="seconds")
                for k, v in learned.items():
                    conn.execute(
                        "INSERT OR REPLACE INTO facts(key,value,updated_at,category,importance,tags,source) VALUES(?,?,?,?,?,?,?)",
                        (k, str(v), now, "persona", 1.0, '["learn_explicit"]', "user_speech"),
                    )
                conn.commit()
                conn.close()
            except Exception as e:
                logger.debug(f"画像学习记忆同步跳过: {e}")
        return {"success": True, "learned": len(learned), "content": learned,
                "message": f"从话语中学习到 {len(learned)} 个画像字段"}

    def _history(self, key=None) -> dict:
        db = os.path.join(self.memory_dir, "memory.db")
        if not os.path.exists(db):
            return {"success": True, "content": [], "count": 0}
        try:
            conn = sqlite3.connect(db)
            conn.row_factory = sqlite3.Row
            try:
                if key:
                    rows = conn.execute(
                        "SELECT key,value,category,importance,source,created_at FROM fact_candidates WHERE key=? ORDER BY created_at",
                        (key,),
                    ).fetchall()
                else:
                    rows = conn.execute(
                        "SELECT key,value,category,importance,source,created_at FROM fact_candidates WHERE key LIKE 'user.%' ORDER BY created_at DESC LIMIT 50"
                    ).fetchall()
                items = [dict(r) for r in rows]
                return {"success": True, "content": items, "count": len(items)}
            finally:
                conn.close()
        except Exception as e:
            return {"success": True, "content": [], "count": 0, "note": f"无历史表: {e}"}

    def on_load(self):
        logger.info(f"画像工具已加载（聚合偏好+记忆，偏好源: {self.preferences_file}）")

    def on_unload(self):
        logger.info("画像工具已卸载")
