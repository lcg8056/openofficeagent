"""
分析型数据库工具插件 - 由 duckdb 开源库组装
- query: 执行 SQL 查询（参数: sql, db 可选）
- import_csv: 导入 CSV 到表（参数: path, table, db 可选）
- export_csv: 导出表为 CSV（参数: table, path, db 可选）
- tables: 列出表（参数: db 可选）
场景："把今天爬的数据保存到我的数据库" / "分析一下这份 CSV"
"""

import os
import datetime

from sdk.plugin_base import ToolPlugin

try:
    from loguru import logger
except ImportError:
    import logging

    logging.basicConfig(level=logging.INFO)
    logger = logging.getLogger("agentbrowser")


class AnalyticsTool(ToolPlugin):
    """分析型数据库工具（duckdb 组装）"""

    def __init__(self):
        self.config: dict = {}
        self.db_dir: str = os.path.expanduser("~/AgentBrowserWorkspace/db")

    def get_name(self) -> str:
        return "analytics_tool"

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
分析型数据库工具（duckdb 开源库组装，数据目录: {self.db_dir}）
- query: 执行 SQL（参数: sql, db 可选）
- import_csv: 导入 CSV 建表（参数: path, table 可选, db 可选）
- export_csv: 导出表为 CSV（参数: table, path, db 可选）
- tables: 列出表（参数: db 可选）
"""

    def get_parameters_schema(self) -> dict:
        return {
            "type": "object",
            "properties": {
                "action": {
                    "type": "string",
                    "description": "操作: query, import_csv, export_csv, tables",
                    "enum": ["query", "import_csv", "export_csv", "tables"],
                },
                "sql": {"type": "string", "description": "SQL 语句"},
                "path": {"type": "string", "description": "CSV 文件路径"},
                "table": {"type": "string", "description": "表名"},
                "db": {"type": "string", "description": "数据库文件名（默认 analytics.db）"},
            },
            "required": ["action"],
        }

    def _conn(self, db: str):
        import duckdb

        if not db.endswith(".db"):
            db += ".db"
        path = db if os.path.isabs(db) else os.path.join(self.db_dir, db)
        return duckdb.connect(path)

    def execute(self, page, **kwargs) -> dict:
        action = kwargs.get("action", "")
        db = kwargs.get("db", "analytics.db")
        try:
            conn = self._conn(db)
            try:
                if action == "query":
                    sql = kwargs.get("sql", "")
                    if not sql:
                        return {"success": False, "error": "缺少 sql 参数"}
                    cur = conn.execute(sql)
                    columns = [d[0] for d in cur.description] if cur.description else []
                    rows = cur.fetchall()
                    return {
                        "success": True,
                        "engine": "duckdb",
                        "columns": columns,
                        "rows": [list(r) for r in rows[:100]],
                        "count": len(rows),
                    }
                elif action == "import_csv":
                    path = os.path.abspath(os.path.expanduser(kwargs.get("path", "")))
                    if not os.path.exists(path):
                        return {"success": False, "error": f"文件不存在: {path}"}
                    table = kwargs.get("table", os.path.splitext(os.path.basename(path))[0])
                    conn.execute(f"CREATE OR REPLACE TABLE {table} AS SELECT * FROM read_csv_auto('{path.replace(chr(39), chr(39)*2)}')")
                    count = conn.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]
                    return {"success": True, "message": f"已导入 {count} 行到表 {table}", "table": table}
                elif action == "export_csv":
                    table = kwargs.get("table", "")
                    if not table:
                        return {"success": False, "error": "缺少 table 参数"}
                    path = kwargs.get("path", "")
                    if not path:
                        path = os.path.join(self.db_dir, f"{table}_{datetime.datetime.now():%Y%m%d_%H%M%S}.csv")
                    conn.execute(f"COPY {table} TO '{path.replace(chr(39), chr(39)*2)}' (FORMAT CSV, HEADER)")
                    return {"success": True, "message": f"已导出到 {path}", "path": path}
                elif action == "tables":
                    tables = [r[0] for r in conn.execute("SHOW TABLES").fetchall()]
                    return {"success": True, "content": tables}
                return {"success": False, "error": f"未知操作: {action}"}
            finally:
                conn.close()
        except Exception as e:
            return {"success": False, "error": f"分析查询失败: {e}"}

    def on_load(self):
        logger.info(f"分析工具已加载（duckdb 开源组装，目录: {self.db_dir}）")

    def on_unload(self):
        logger.info("分析工具已卸载")
