"""
永久记忆工具插件 - 由 SQLite（标准库）+ chromadb（已有）开源库组装
- remember: 记住一条信息（参数: key, value）
- recall: 回忆一条信息（参数: key）
- remember_conversation: 记住一次任务（参数: goal, result, steps 可选）
- search_memory: 语义搜索记忆（参数: query, top_k 可选）
- get_history: 获取历史任务（参数: limit 可选）
- forget: 忘记一条信息（参数: key）

存储：~/.openofficeagent/memory/memory.db（结构化）+ chromadb（语义索引）
"""

import os
import json
import sqlite3
import datetime

from sdk.plugin_base import ToolPlugin

try:
    from loguru import logger
except ImportError:
    import logging

    logging.basicConfig(level=logging.INFO)
    logger = logging.getLogger("openofficeagent")


class MemoryTool(ToolPlugin):
    """永久记忆工具（SQLite + chromadb 组装）"""

    def __init__(self):
        self.config: dict = {}
        self.memory_dir: str = os.path.expanduser("~/.openofficeagent/memory")
        self._client = None
        self._collection = None

    def get_name(self) -> str:
        return "memory_tool"

    def get_version(self) -> str:
        return "1.0.0"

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
            conn.commit()
        finally:
            conn.close()

    def _conn(self) -> sqlite3.Connection:
        return sqlite3.connect(self._db_path())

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
永久记忆工具（SQLite + chromadb 开源组装，目录: {self.memory_dir}）
- remember: 记住信息（参数: key, value，如 key="user.role" value="产品经理"）
- recall: 回忆信息（参数: key）
- remember_conversation: 记住任务（参数: goal, result, steps 可选）
- search_memory: 语义搜索（参数: query, top_k 可选）
- get_history: 历史任务（参数: limit 可选）
- forget: 忘记信息（参数: key）
"""

    def get_parameters_schema(self) -> dict:
        return {
            "type": "object",
            "properties": {
                "action": {
                    "type": "string",
                    "description": "操作: remember, recall, remember_conversation, search_memory, get_history, forget",
                    "enum": ["remember", "recall", "remember_conversation", "search_memory", "get_history", "forget"],
                },
                "key": {"type": "string", "description": "记忆键"},
                "value": {"description": "记忆值"},
                "goal": {"type": "string", "description": "任务目标（remember_conversation）"},
                "result": {"type": "string", "description": "任务结果"},
                "steps": {"type": "array", "description": "任务步骤（可选）"},
                "query": {"type": "string", "description": "语义搜索问题"},
                "limit": {"type": "integer", "description": "返回数量"},
                "top_k": {"type": "integer", "description": "语义搜索结果数"},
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
            return {"success": False, "error": f"未知操作: {action}"}
        except Exception as e:
            return {"success": False, "error": f"记忆操作失败: {e}"}

    # ---------- 实现 ----------

    def _remember(self, key: str, value) -> dict:
        if not key:
            return {"success": False, "error": "缺少 key 参数"}
        if isinstance(value, (dict, list)):
            value = json.dumps(value, ensure_ascii=False)
        now = datetime.datetime.now().isoformat(timespec="seconds")
        conn = self._conn()
        try:
            conn.execute(
                "INSERT OR REPLACE INTO facts(key, value, updated_at) VALUES (?, ?, ?)",
                (key, str(value), now),
            )
            conn.commit()
        finally:
            conn.close()
        # 同步到语义记忆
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
        value = row[0]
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
        # 同步语义记忆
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
        # 优先语义检索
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
        # 回退：SQLite 模糊搜索
        conn = self._conn()
        try:
            rows = conn.execute(
                "SELECT key, value FROM facts WHERE value LIKE ? LIMIT ?",
                (f"%{query}%", top_k),
            ).fetchall()
            items = [{"content": v[:300], "key": k, "source": "fact"} for k, v in rows]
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
            items = [
                {"id": r[0], "goal": r[1], "result": r[2], "time": r[3]}
                for r in rows
            ]
            return {"success": True, "content": items, "count": len(items)}
        finally:
            conn.close()

    def _forget(self, key: str) -> dict:
        if not key:
            return {"success": False, "error": "缺少 key 参数"}
        conn = self._conn()
        try:
            conn.execute("DELETE FROM facts WHERE key = ?", (key,))
            conn.commit()
        finally:
            conn.close()
        try:
            self._get_collection().delete(ids=[f"fact_{key}"])
        except Exception:
            pass
        return {"success": True, "message": f"已忘记 {key}"}

    def on_load(self):
        logger.info(f"记忆工具已加载（SQLite + chromadb 开源组装，目录: {self.memory_dir}）")

    def on_unload(self):
        self._client = None
        self._collection = None
        logger.info("记忆工具已卸载")
