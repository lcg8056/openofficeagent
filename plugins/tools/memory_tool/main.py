"""
永久记忆工具插件 - SQLite（标准库）+ chromadb（已有）开源组装

v1 基础动作：
- remember: 记住一条信息（key, value）
- recall: 回忆一条信息（key）
- remember_conversation: 记住一次任务（goal, result, steps）
- search_memory: 语义搜索（query, top_k）
- get_history: 历史任务（limit）
- forget: 忘记一条信息（key）

v2 强化动作：
- remember_v2: 分类记忆（category, importance, tags, ttl_days）
- recall_v2: 带访问计数/重要度的回忆（含衰减后的有效权重）
- list_memory: 按分类/标签/最低重要度列出记忆（含衰减排序）
- similar: 关联检索（按 key 找相似记忆）
- consolidate: 冲突处理（同 key 多来源时保留最高置信/最新）
- decay_report: 记忆衰减报告（按半衰期计算有效权重）
- streak: 习惯型记忆连续性（如连续打卡天数）
- batch: 批量remember（items 列表）
- profile_link: 与画像联动（读取 user.* 记忆供画像聚合）

存储：~/.openofficeagent/memory/memory.db（结构化）+ chromadb（语义索引）
字段兼容：旧库自动迁移（ALTER TABLE 补列），不丢历史数据。
"""

import os
import json
import math
import sqlite3
import datetime

from sdk.plugin_base import ToolPlugin

try:
    from loguru import logger
except ImportError:
    import logging

    logging.basicConfig(level=logging.INFO)
    logger = logging.getLogger("openofficeagent")


VALID_CATEGORIES = {"fact", "preference", "skill", "context", "task", "habit", "persona", "other"}
DEFAULT_HALF_LIFE = 30.0  # 天：重要度半衰期


class MemoryTool(ToolPlugin):
    """永久记忆工具（SQLite + chromadb 组装，v2 分类/衰减/冲突处理）"""

    def __init__(self):
        self.config: dict = {}
        self.memory_dir: str = os.path.expanduser("~/.openofficeagent/memory")
        self._client = None
        self._collection = None

    def get_name(self) -> str:
        return "memory_tool"

    def get_version(self) -> str:
        return "2.0.0"

    def configure(self, config: dict):
        super().configure(config)
        self.memory_dir = os.path.expanduser(
            self.config.get("memory_dir", "~/.openofficeagent/memory")
        )
        os.makedirs(self.memory_dir, exist_ok=True)
        self._init_db()

    # ---------- SQLite 结构化记忆 ----------

    def _db_path(self) -> str:
        return os.path.join(self.memory_dir, "memory.db")

    def _init_db(self):
        conn = sqlite3.connect(self._db_path())
        try:
            conn.execute(
                """CREATE TABLE IF NOT EXISTS facts (
                    key TEXT PRIMARY KEY,
                    value TEXT,
                    updated_at TEXT
                )"""
            )
            conn.execute(
                """CREATE TABLE IF NOT EXISTS conversations (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    goal TEXT,
                    result TEXT,
                    steps TEXT,
                    created_at TEXT
                )"""
            )
            # v2 增强列：幂等迁移（ALTER TABLE 重复会报错，先探测）
            cols = {r[1] for r in conn.execute("PRAGMA table_info(facts)").fetchall()}
            for col, ddl in [
                ("category", "TEXT DEFAULT 'fact'"),
                ("importance", "REAL DEFAULT 0.5"),
                ("tags", "TEXT DEFAULT '[]'"),
                ("access_count", "INTEGER DEFAULT 0"),
                ("created_at", "TEXT"),
                ("source", "TEXT DEFAULT ''"),
            ]:
                if col not in cols:
                    conn.execute(f"ALTER TABLE facts ADD COLUMN {col} {ddl}")
            # 扩展表：同一逻辑 key 的多来源候选（冲突处理）
            conn.execute(
                """CREATE TABLE IF NOT EXISTS fact_candidates (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    key TEXT,
                    value TEXT,
                    category TEXT DEFAULT 'fact',
                    importance REAL DEFAULT 0.5,
                    source TEXT DEFAULT '',
                    tags TEXT DEFAULT '[]',
                    created_at TEXT,
                    UNIQUE (key, source, created_at)
                )"""
            )
            conn.commit()
        finally:
            conn.close()

    def _conn(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self._db_path())
        conn.row_factory = sqlite3.Row
        return conn

    # ---------- chromadb 语义记忆 ----------

    def _get_collection(self):
        import chromadb

        if self._client is None:
            self._client = chromadb.PersistentClient(
                path=os.path.join(self.memory_dir, "chromadb")
            )
            self._collection = self._client.get_or_create_collection("memory")
        return self._collection

    # ---------- 执行 ----------

    def get_description(self) -> str:
        return f"""
永久记忆工具（SQLite + chromadb 开源组装，v2 分类/衰减/冲突处理，目录: {self.memory_dir}）
基础：
- remember: 记住信息（key, value，如 key="user.role" value="产品经理"）
- recall: 回忆信息（key）
- remember_conversation: 记住任务（goal, result, steps 可选）
- search_memory: 语义搜索（query, top_k 可选）
- get_history: 历史任务（limit 可选）
- forget: 忘记信息（key）
强化：
- remember_v2: 分类记忆（key, value, category=fact|preference|skill|context|task|habit|persona|other, importance=0..1, tags=[], ttl_days 可选）
- recall_v2: 带访问计数的回忆（key；返回 importance/effective_weight/access_count）
- list_memory: 列出记忆（category 可选, tags 可选, min_importance 可选, limit；按有效权重排序）
- similar: 相似记忆检索（key, top_k）
- consolidate: 冲突处理（key；保留最高 importance 的候选）
- decay_report: 衰减报告（half_life_days 默认30）
- streak: 习惯连续性（key 前缀，返回连续天数）
- batch: 批量记忆（items: [{{key,value,category,importance,tags}}]）
- profile_link: 画像联动（读取 user.* / persona 类记忆，供画像聚合）
"""

    def get_parameters_schema(self) -> dict:
        return {
            "type": "object",
            "properties": {
                "action": {"type": "string",
                           "description": "操作: remember, recall, remember_conversation, search_memory, get_history, forget, remember_v2, recall_v2, list_memory, similar, consolidate, decay_report, streak, batch, profile_link",
                           "enum": ["remember", "recall", "remember_conversation", "search_memory", "get_history", "forget", "remember_v2", "recall_v2", "list_memory", "similar", "consolidate", "decay_report", "streak", "batch", "profile_link"]},
                "key": {"type": "string"},
                "value": {},
                "goal": {"type": "string"},
                "result": {"type": "string"},
                "steps": {"type": "array"},
                "query": {"type": "string"},
                "limit": {"type": "integer"},
                "top_k": {"type": "integer"},
                "category": {"type": "string"},
                "importance": {"type": "number"},
                "tags": {"type": "array"},
                "ttl_days": {"type": "integer"},
                "min_importance": {"type": "number"},
                "half_life_days": {"type": "number"},
                "items": {"type": "array"},
            },
            "required": ["action"],
        }

    def execute(self, page, **kwargs) -> dict:
        action = kwargs.get("action", "")
        try:
            if action == "remember":
                return self._remember(kwargs.get("key", ""), kwargs.get("value"))
            if action == "recall":
                return self._recall(kwargs.get("key", ""))
            if action == "remember_conversation":
                return self._remember_conversation(
                    kwargs.get("goal", ""), kwargs.get("result", ""), kwargs.get("steps")
                )
            if action == "search_memory":
                return self._search_memory(kwargs.get("query", ""), int(kwargs.get("top_k", 5) or 5))
            if action == "get_history":
                return self._get_history(int(kwargs.get("limit", 20) or 20))
            if action == "forget":
                return self._forget(kwargs.get("key", ""))
            if action == "remember_v2":
                return self._remember_v2(kwargs)
            if action == "recall_v2":
                return self._recall_v2(kwargs.get("key", ""))
            if action == "list_memory":
                return self._list_memory(kwargs)
            if action == "similar":
                return self._similar(kwargs.get("key", ""), int(kwargs.get("top_k", 5) or 5))
            if action == "consolidate":
                return self._consolidate(kwargs.get("key", ""))
            if action == "decay_report":
                return self._decay_report(float(kwargs.get("half_life_days", DEFAULT_HALF_LIFE) or DEFAULT_HALF_LIFE), int(kwargs.get("limit", 20) or 20))
            if action == "streak":
                return self._streak(kwargs.get("key", ""))
            if action == "batch":
                return self._batch(kwargs.get("items", []))
            if action == "profile_link":
                return self._profile_link()
            return {"success": False, "error": f"未知操作: {action}"}
        except Exception as e:
            return {"success": False, "error": f"记忆操作失败: {e}"}

    # ---------- v1 实现（保留兼容） ----------

    def _remember(self, key: str, value) -> dict:
        if not key:
            return {"success": False, "error": "缺少 key 参数"}
        if isinstance(value, (dict, list)):
            value = json.dumps(value, ensure_ascii=False)
        now = datetime.datetime.now().isoformat(timespec="seconds")
        conn = self._conn()
        try:
            conn.execute(
                "INSERT OR REPLACE INTO facts(key, value, updated_at, created_at) VALUES (?, ?, ?, ?)",
                (key, str(value), now, now),
            )
            conn.commit()
        finally:
            conn.close()
        try:
            self._get_collection().upsert(
                documents=[str(value)],
                ids=[f"fact_{key}"],
                metadatas=[{"type": "fact", "key": key, "time": now}],
            )
        except Exception as e:
            logger.debug(f"语义记忆同步跳过: {e}")
        return {"success": True, "message": f"已记住 {key} = {value}"}

    def _recall(self, key: str) -> dict:
        if not key:
            return {"success": False, "error": "缺少 key 参数"}
        conn = self._conn()
        try:
            row = conn.execute("SELECT value FROM facts WHERE key = ?", (key,)).fetchone()
        finally:
            conn.close()
        if row is None:
            return {"success": True, "content": None, "found": False}
        value = row["value"]
        try:
            value = json.loads(value)
        except Exception:
            pass
        return {"success": True, "content": value, "found": True}

    def _remember_conversation(self, goal: str, result: str, steps) -> dict:
        if not goal:
            return {"success": False, "error": "缺少 goal 参数"}
        now = datetime.datetime.now().isoformat(timespec="seconds")
        conn = self._conn()
        try:
            conn.execute(
                "INSERT INTO conversations(goal, result, steps, created_at) VALUES (?, ?, ?, ?)",
                (goal, result, json.dumps(steps or [], ensure_ascii=False), now),
            )
            conn.commit()
        finally:
            conn.close()
        try:
            self._get_collection().add(
                documents=[f"{goal}: {result}"],
                ids=[f"conv_{now}"],
                metadatas=[{"type": "conversation", "goal": goal, "time": now}],
            )
        except Exception as e:
            logger.debug(f"语义记忆同步跳过: {e}")
        return {"success": True, "message": f"已记录任务: {goal}"}

    def _search_memory(self, query: str, top_k: int) -> dict:
        if not query:
            return {"success": False, "error": "缺少 query 参数"}
        try:
            coll = self._get_collection()
            results = coll.query(query_texts=[query], n_results=min(top_k, 10))
            docs = (results.get("documents") or [[]])[0]
            metas = (results.get("metadatas") or [[]])[0]
            items = [
                {"content": d[:300], "source": (m or {}).get("type", ""), "time": (m or {}).get("time", "")}
                for d, m in zip(docs, metas)
            ]
            return {"success": True, "engine": "semantic", "content": items, "count": len(items)}
        except Exception as e:
            logger.debug(f"语义检索失败，回退 SQLite: {e}")
        conn = self._conn()
        try:
            rows = conn.execute(
                "SELECT key, value FROM facts WHERE value LIKE ? LIMIT ?",
                (f"%{query}%", top_k),
            ).fetchall()
            items = [{"content": r["value"][:300], "key": r["key"], "source": "fact"} for r in rows]
            return {"success": True, "engine": "sqlite", "content": items, "count": len(items)}
        finally:
            conn.close()

    def _get_history(self, limit: int) -> dict:
        conn = self._conn()
        try:
            rows = conn.execute(
                "SELECT id, goal, result, created_at FROM conversations ORDER BY id DESC LIMIT ?",
                (limit,),
            ).fetchall()
            items = [{"id": r["id"], "goal": r["goal"], "result": r["result"], "time": r["created_at"]} for r in rows]
            return {"success": True, "content": items, "count": len(items)}
        finally:
            conn.close()

    def _forget(self, key: str) -> dict:
        if not key:
            return {"success": False, "error": "缺少 key 参数"}
        conn = self._conn()
        try:
            conn.execute("DELETE FROM facts WHERE key = ?", (key,))
            conn.execute("DELETE FROM fact_candidates WHERE key = ?", (key,))
            conn.commit()
        finally:
            conn.close()
        try:
            self._get_collection().delete(ids=[f"fact_{key}"])
        except Exception:
            pass
        return {"success": True, "message": f"已忘记 {key}"}

    # ---------- v2 实现 ----------

    @staticmethod
    def _effective_weight(importance: float, updated_at: str, half_life: float) -> float:
        """时间衰减后的有效权重：importance * 2^(-age_days/half_life)"""
        try:
            t = datetime.datetime.fromisoformat(updated_at)
            age_days = max(0.0, (datetime.datetime.now() - t).total_seconds() / 86400.0)
        except Exception:
            age_days = 0.0
        return round(float(importance) * math.pow(2, -age_days / max(0.1, half_life)), 4)

    @staticmethod
    def _norm_category(cat) -> str:
        c = str(cat or "fact").lower()
        return c if c in VALID_CATEGORIES else "other"

    def _upsert_fact(self, key, value, category, importance, tags, source, ttl_days=None) -> dict:
        now = datetime.datetime.now().isoformat(timespec="seconds")
        if isinstance(value, (dict, list)):
            value = json.dumps(value, ensure_ascii=False)
        value = str(value)
        importance = max(0.0, min(1.0, float(importance)))
        tags_json = json.dumps(tags or [], ensure_ascii=False)
        conn = self._conn()
        try:
            conn.execute(
                """INSERT OR REPLACE INTO facts
                   (key, value, updated_at, category, importance, tags, access_count, created_at, source)
                   VALUES (?, ?, ?, ?, ?, ?, COALESCE((SELECT access_count FROM facts WHERE key=?),0),
                           COALESCE((SELECT created_at FROM facts WHERE key=?), ?), ?)""",
                (key, value, now, category, importance, tags_json, key, key, now, source or ""),
            )
            conn.execute(
                """INSERT OR REPLACE INTO fact_candidates
                   (key, value, category, importance, source, tags, created_at)
                   VALUES (?, ?, ?, ?, ?, ?, ?)""",
                (key, value, category, importance, source or "default", tags_json, now),
            )
            conn.commit()
        finally:
            conn.close()
        try:
            self._get_collection().upsert(
                documents=[value],
                ids=[f"fact_{key}"],
                metadatas=[{"type": "fact", "key": key, "category": category,
                            "importance": importance, "time": now}],
            )
        except Exception as e:
            logger.debug(f"语义记忆同步跳过: {e}")
        result = {"success": True, "key": key, "category": category, "importance": importance,
                  "message": f"已记住 {key}（{category}, 重要度 {importance}）"}
        if ttl_days:
            try:
                from datetime import timedelta
                expire = (datetime.datetime.now() + timedelta(days=int(ttl_days))).isoformat(timespec="seconds")
                conn = self._conn()
                try:
                    conn.execute("INSERT OR REPLACE INTO facts(key,value,updated_at,category,importance,tags,source) VALUES(?,?,?,?,?,?,?)",
                                 (key + "__ttl", expire, now, "context", 0.0, "[]", "ttl"))
                    conn.commit()
                finally:
                    conn.close()
                result["ttl_expire_at"] = expire
            except Exception:
                pass
        return result

    def _remember_v2(self, kwargs) -> dict:
        key = kwargs.get("key", "")
        if not key:
            return {"success": False, "error": "缺少 key 参数"}
        if kwargs.get("value") is None:
            return {"success": False, "error": "缺少 value 参数"}
        return self._upsert_fact(
            key, kwargs.get("value"),
            self._norm_category(kwargs.get("category")),
            kwargs.get("importance", 0.5),
            kwargs.get("tags", []),
            kwargs.get("source", ""),
            kwargs.get("ttl_days"),
        )

    def _recall_v2(self, key: str) -> dict:
        if not key:
            return {"success": False, "error": "缺少 key 参数"}
        conn = self._conn()
        try:
            row = conn.execute(
                "SELECT value, category, importance, tags, updated_at, access_count, source FROM facts WHERE key = ?",
                (key,),
            ).fetchone()
            if row is None:
                return {"success": True, "content": None, "found": False}
            conn.execute("UPDATE facts SET access_count = access_count + 1 WHERE key = ?", (key,))
            conn.commit()
        finally:
            conn.close()
        value = row["value"]
        try:
            value = json.loads(value)
        except Exception:
            pass
        imp = float(row["importance"] or 0.5)
        return {
            "success": True, "found": True, "content": value,
            "key": key, "category": row["category"], "source": row["source"],
            "importance": imp,
            "effective_weight": self._effective_weight(imp, row["updated_at"], DEFAULT_HALF_LIFE),
            "access_count": int(row["access_count"] or 0) + 1,
            "tags": json.loads(row["tags"] or "[]"),
            "updated_at": row["updated_at"],
        }

    def _list_memory(self, kwargs) -> dict:
        category = kwargs.get("category")
        tags = kwargs.get("tags") or []
        min_imp = float(kwargs.get("min_importance", 0) or 0)
        limit = max(1, min(int(kwargs.get("limit", 20) or 20), 100))
        half_life = float(kwargs.get("half_life_days", DEFAULT_HALF_LIFE) or DEFAULT_HALF_LIFE)
        sql = "SELECT key, value, category, importance, tags, updated_at, access_count, source FROM facts WHERE 1=1"
        params = []
        if category:
            sql += " AND category = ?"
            params.append(self._norm_category(category))
        if min_imp > 0:
            sql += " AND importance >= ?"
            params.append(min_imp)
        conn = self._conn()
        try:
            rows = conn.execute(sql, params).fetchall()
        finally:
            conn.close()
        items = []
        for r in rows:
            rtags = json.loads(r["tags"] or "[]")
            if tags and not any(t in rtags for t in tags):
                continue
            imp = float(r["importance"] or 0.5)
            items.append({
                "key": r["key"], "value": (r["value"] or "")[:300],
                "category": r["category"], "importance": imp,
                "effective_weight": self._effective_weight(imp, r["updated_at"], half_life),
                "tags": rtags, "access_count": int(r["access_count"] or 0),
                "source": r["source"], "updated_at": r["updated_at"],
            })
        items.sort(key=lambda x: -x["effective_weight"])
        return {"success": True, "content": items[:limit], "count": len(items[:limit]), "total": len(items)}

    def _similar(self, key: str, top_k: int) -> dict:
        if not key:
            return {"success": False, "error": "缺少 key 参数"}
        conn = self._conn()
        try:
            row = conn.execute("SELECT value FROM facts WHERE key = ?", (key,)).fetchone()
        finally:
            conn.close()
        if row is None:
            return {"success": True, "content": [], "count": 0, "note": "key 不存在"}
        return self._search_memory(row["value"], top_k)

    def _consolidate(self, key: str) -> dict:
        """冲突处理：同 key 多候选时，选 importance 最高者作为权威值，其余保留为候选"""
        if not key:
            return {"success": False, "error": "缺少 key 参数"}
        conn = self._conn()
        try:
            cands = conn.execute(
                "SELECT value, category, importance, source, tags, created_at FROM fact_candidates WHERE key = ? ORDER BY importance DESC, created_at DESC",
                (key,),
            ).fetchall()
            if not cands:
                return {"success": True, "content": None, "found": False, "note": "无候选记录"}
            winner = cands[0]
            self._upsert_fact(key, winner["value"], winner["category"], winner["importance"],
                              json.loads(winner["tags"] or "[]"), winner["source"])
        finally:
            conn.close()
        return {"success": True, "key": key, "winner_source": winner["source"],
                "winner_importance": float(winner["importance"]),
                "candidates": len(cands),
                "message": f"已从 {len(cands)} 个候选中合并出权威值"}

    def _decay_report(self, half_life: float, limit: int) -> dict:
        conn = self._conn()
        try:
            rows = conn.execute(
                "SELECT key, importance, updated_at, category, access_count FROM facts"
            ).fetchall()
        finally:
            conn.close()
        items = []
        for r in rows:
            imp = float(r["importance"] or 0.5)
            ew = self._effective_weight(imp, r["updated_at"], half_life)
            items.append({"key": r["key"], "category": r["category"], "importance": imp,
                          "effective_weight": ew, "access_count": int(r["access_count"] or 0),
                          "stale": ew < 0.1})
        items.sort(key=lambda x: x["effective_weight"])
        return {"success": True, "half_life_days": half_life, "content": items[:limit],
                "count": len(items), "stale_count": sum(1 for i in items if i["stale"])}

    def _streak(self, key: str) -> dict:
        """习惯连续性：按 key 前缀找 habit 类记忆的日期标签，算截至今日的连续天数"""
        if not key:
            return {"success": False, "error": "缺少 key 参数"}
        conn = self._conn()
        try:
            rows = conn.execute(
                "SELECT value, updated_at FROM facts WHERE (key LIKE ? OR key = ?) AND category = 'habit'",
                (key + "%", key),
            ).fetchall()
        finally:
            conn.close()
        days = set()
        for r in rows:
            for s in [r["updated_at"], str(r["value"])]:
                try:
                    d = datetime.datetime.fromisoformat(s[:19]).date()
                    days.add(d)
                except Exception:
                    pass
        if not days:
            return {"success": True, "key": key, "streak": 0, "days_count": 0, "content": []}
        today = datetime.date.today()
        streak = 0
        cur = today
        while cur in days:
            streak += 1
            cur -= datetime.timedelta(days=1)
        return {"success": True, "key": key, "streak": streak, "days_count": len(days),
                "content": sorted(d.isoformat() for d in days)}

    def _batch(self, items) -> dict:
        if not isinstance(items, list) or not items:
            return {"success": False, "error": "items 必须是非空数组"}
        ok, failed = [], []
        for it in items:
            if not isinstance(it, dict) or not it.get("key"):
                failed.append({"item": it, "error": "缺少 key"})
                continue
            r = self._remember_v2(it)
            (ok if r.get("success") else failed).append(
                {"key": it.get("key"), "error": r.get("error")} if not r.get("success") else {"key": it.get("key")}
            )
        return {"success": True, "succeeded": len(ok), "failed": len(failed),
                "content": {"ok": ok, "failed": failed}}

    def _profile_link(self) -> dict:
        """供画像聚合读取：user.* 键 + persona/preference 类记忆"""
        conn = self._conn()
        try:
            rows = conn.execute(
                """SELECT key, value, category, importance, tags, updated_at FROM facts
                   WHERE key LIKE 'user.%' OR category IN ('persona','preference','habit')"""
            ).fetchall()
        finally:
            conn.close()
        items = []
        for r in rows:
            val = r["value"]
            try:
                val = json.loads(val)
            except Exception:
                pass
            items.append({"key": r["key"], "value": val, "category": r["category"],
                          "importance": float(r["importance"] or 0.5),
                          "tags": json.loads(r["tags"] or "[]"), "updated_at": r["updated_at"]})
        return {"success": True, "content": items, "count": len(items),
                "note": "画像只读视图：来自 memory_tool 的 user.*/persona/preference/habit 记忆"}

    def on_load(self):
        logger.info(f"记忆工具已加载（v2 分类/衰减，目录: {self.memory_dir}）")

    def on_unload(self):
        self._client = None
        self._collection = None
        logger.info("记忆工具已卸载")
