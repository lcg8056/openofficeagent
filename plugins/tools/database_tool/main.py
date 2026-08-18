"""
数据库工具插件 - 由 SQLite（内置）+ SQLAlchemy 开源库组装
- sql: 执行任意 SQL（参数: db 数据库名, sql 语句, params 可选）
- query: 查询并返回结果（参数: db, sql）
- tables: 列出所有表（参数: db）
- schema: 查看表结构（参数: db, table）
- connect: 连接任意数据库（参数: conn 连接串，如 mysql+pymysql://...）
SQLite 数据库默认保存在工作目录 db/ 下。
"""

import os
import json

from sdk.plugin_base import ToolPlugin

try:
    from loguru import logger
except ImportError:
    import logging

    logging.basicConfig(level=logging.INFO)
    logger = logging.getLogger("agentbrowser")


class DatabaseTool(ToolPlugin):
    """数据库工具（SQLite + SQLAlchemy 组装）"""

    def __init__(self):
        self.config: dict = {}
        self.db_dir: str = os.path.expanduser("~/AgentBrowserWorkspace/db")

    def get_name(self) -> str:
        return "database_tool"

    def get_version(self) -> str:
        return "1.0.0"

    def configure(self, config: dict):
        super().configure(config)
        self.db_dir = os.path.expanduser(
            self.config.get("db_dir", "~/AgentBrowserWorkspace/db")
        )
        os.makedirs(self.db_dir, exist_ok=True)

    def get_description(self) -> str:
        return f"""
数据库工具（SQLite + SQLAlchemy 开源组装，数据目录: {self.db_dir}）
- sql: 执行任意 SQL（参数: db 数据库文件名, sql 语句, params 可选）
- query: 查询并返回结果（参数: db, sql）
- tables: 列出所有表（参数: db）
- schema: 查看表结构（参数: db, table）
- connect: 用连接串连任意数据库（参数: conn, sql）如 mysql+pymysql://user:pass@host/db
"""

    def get_parameters_schema(self) -> dict:
        return {
            "type": "object",
            "properties": {
                "action": {
                    "type": "string",
                    "description": "操作: sql, query, tables, schema, connect",
                    "enum": ["sql", "query", "tables", "schema", "connect"],
                },
                "db": {"type": "string", "description": "SQLite 数据库文件名（不含 .db）"},
                "sql": {"type": "string", "description": "SQL 语句"},
                "table": {"type": "string", "description": "表名（schema）"},
                "params": {"type": "array", "description": "SQL 参数（可选）"},
                "conn": {"type": "string", "description": "数据库连接串（connect）"},
            },
            "required": ["action"],
        }

    # ---------- 连接 ----------

    def _sqlite_path(self, db: str) -> str:
        if not db.endswith(".db"):
            db += ".db"
        path = db if os.path.isabs(db) else os.path.join(self.db_dir, db)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        return path

    def _connect_sqlite(self, db: str):
        import sqlite3

        return sqlite3.connect(self._sqlite_path(db))

    def _connect_engine(self, conn: str):
        from sqlalchemy import create_engine

        return create_engine(conn)

    # ---------- 执行 ----------

    def execute(self, page, **kwargs) -> dict:
        action = kwargs.get("action", "")
        try:
            if action == "connect":
                return self._connect(kwargs.get("conn", ""), kwargs.get("sql", ""), kwargs.get("params"))
            if action in ("sql", "query"):
                return self._sqlite_exec(
                    kwargs.get("db", "default"),
                    kwargs.get("sql", ""),
                    kwargs.get("params"),
                    fetch=(action == "query"),
                )
            elif action == "tables":
                return self._tables(kwargs.get("db", "default"))
            elif action == "schema":
                return self._schema(kwargs.get("db", "default"), kwargs.get("table", ""))
            return {"success": False, "error": f"未知操作: {action}"}
        except Exception as e:
            return {"success": False, "error": f"数据库操作失败: {e}"}

    def _sqlite_exec(self, db: str, sql: str, params, fetch: bool) -> dict:
        if not sql:
            return {"success": False, "error": "缺少 sql 参数"}
        conn = self._connect_sqlite(db)
        try:
            cur = conn.cursor()
            cur.execute(sql, params or ())
            if fetch or sql.strip().lower().startswith("select"):
                columns = [d[0] for d in cur.description] if cur.description else []
                rows = cur.fetchall()
                return {
                    "success": True,
                    "db": db,
                    "columns": columns,
                    "rows": [list(r) for r in rows],
                    "count": len(rows),
                }
            conn.commit()
            return {
                "success": True,
                "message": f"执行成功，影响 {cur.rowcount} 行",
                "rowcount": cur.rowcount,
            }
        finally:
            conn.close()

    def _tables(self, db: str) -> dict:
        conn = self._connect_sqlite(db)
        try:
            cur = conn.cursor()
            cur.execute("SELECT name FROM sqlite_master WHERE type='table'")
            return {"success": True, "content": [r[0] for r in cur.fetchall()]}
        finally:
            conn.close()

    def _schema(self, db: str, table: str) -> dict:
        if not table:
            return {"success": False, "error": "缺少 table 参数"}
        conn = self._connect_sqlite(db)
        try:
            cur = conn.cursor()
            cur.execute(f'PRAGMA table_info("{table}")')
            columns = [
                {"name": r[1], "type": r[2], "notnull": bool(r[3]), "pk": bool(r[5])}
                for r in cur.fetchall()
            ]
            return {"success": True, "table": table, "columns": columns}
        finally:
            conn.close()

    def _connect(self, conn: str, sql: str, params) -> dict:
        if not conn:
            return {"success": False, "error": "缺少 conn 连接串"}
        if not sql:
            return {"success": False, "error": "缺少 sql 语句"}
        engine = self._connect_engine(conn)
        try:
            from sqlalchemy import text

            with engine.connect() as c:
                result = c.execute(text(sql), params or {})
                if result.returns_rows:
                    rows = [dict(r._mapping) for r in result]
                    return {"success": True, "content": rows, "count": len(rows)}
                c.commit()
                return {"success": True, "message": "执行成功"}
        finally:
            engine.dispose()

    def on_load(self):
        logger.info(f"数据库工具已加载（SQLite + SQLAlchemy 开源组装，目录: {self.db_dir}）")

    def on_unload(self):
        logger.info("数据库工具已卸载")
