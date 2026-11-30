"""
Excel 工具插件 - 由 openpyxl 开源库组装
- read: 读取工作表（参数: path, sheet 可选, max_rows 可选）
- write: 写入新 Excel（参数: path, data 行列表, sheet 可选, headers 可选）
- append: 追加行到已有文件（参数: path, data 行列表, sheet 可选）
- list_sheets: 列出工作表名
"""

import os

from sdk.plugin_base import ToolPlugin

try:
    from loguru import logger
except ImportError:
    import logging

    logging.basicConfig(level=logging.INFO)
    logger = logging.getLogger("openofficeagent")


class ExcelTool(ToolPlugin):
    """Excel 读写工具"""

    def get_name(self) -> str:
        return "excel_tool"

    def get_version(self) -> str:
        return "1.0.0"

    def get_description(self) -> str:
        return """
Excel 工具（openpyxl 开源库组装）
- read: 读取工作表（参数: path, sheet 可选, max_rows 可选）
- write: 写入新 Excel（参数: path, data 为行列表 [[...],[...]], sheet 可选, headers 可选）
- append: 追加行（参数: path, data 行列表, sheet 可选）
- list_sheets: 列出工作表名（参数: path）
"""

    def get_parameters_schema(self) -> dict:
        return {
            "type": "object",
            "properties": {
                "action": {
                    "type": "string",
                    "description": "操作: read, write, append, list_sheets",
                    "enum": ["read", "write", "append", "list_sheets"],
                },
                "path": {"type": "string", "description": "Excel 文件路径"},
                "sheet": {"type": "string", "description": "工作表名（可选）"},
                "data": {"type": "array", "description": "行数据（write/append）"},
                "headers": {"type": "array", "description": "表头（write，可选）"},
                "max_rows": {"type": "integer", "description": "最多读取行数"},
            },
            "required": ["action", "path"],
        }

    def execute(self, page, **kwargs) -> dict:
        action = kwargs.get("action", "")
        path = os.path.abspath(os.path.expanduser(kwargs.get("path", "")))
        try:
            if action == "list_sheets":
                return self._list_sheets(path)
            if action == "read":
                return self._read(path, kwargs.get("sheet"), kwargs.get("max_rows"))
            if action == "write":
                return self._write(path, kwargs.get("sheet"), kwargs.get("headers"), kwargs.get("data"))
            if action == "append":
                return self._append(path, kwargs.get("sheet"), kwargs.get("data"))
            return {"success": False, "error": f"未知操作: {action}"}
        except Exception as e:
            return {"success": False, "error": f"Excel 操作失败: {e}"}

    def _open(self, path: str):
        from openpyxl import load_workbook

        return load_workbook(path)

    def _list_sheets(self, path: str) -> dict:
        if not os.path.exists(path):
            return {"success": False, "error": f"文件不存在: {path}"}
        wb = self._open(path)
        try:
            return {"success": True, "content": wb.sheetnames}
        finally:
            wb.close()

    def _read(self, path: str, sheet=None, max_rows=None) -> dict:
        if not os.path.exists(path):
            return {"success": False, "error": f"文件不存在: {path}"}
        wb = self._open(path)
        try:
            ws = wb[sheet] if sheet else wb.active
            rows = []
            for i, row in enumerate(ws.iter_rows(values_only=True), 1):
                if max_rows and i > int(max_rows):
                    break
                rows.append(list(row))
            return {"success": True, "content": rows, "rows": len(rows), "sheet": ws.title}
        finally:
            wb.close()

    def _write(self, path: str, sheet=None, headers=None, data=None) -> dict:
        from openpyxl import Workbook

        data = data or []
        os.makedirs(os.path.dirname(path), exist_ok=True) if os.path.dirname(path) else None
        wb = Workbook()
        ws = wb.active
        ws.title = sheet or "Sheet1"
        if headers:
            ws.append(list(headers))
        for row in data:
            ws.append(list(row))
        wb.save(path)
        wb.close()
        return {"success": True, "message": f"已写入 {len(data)} 行 -> {path}", "path": path}

    def _append(self, path: str, sheet=None, data=None) -> dict:
        if not os.path.exists(path):
            return {"success": False, "error": f"文件不存在（请先用 write 创建）: {path}"}
        data = data or []
        wb = self._open(path)
        try:
            ws = wb[sheet] if sheet else wb.active
            for row in data:
                ws.append(list(row))
            wb.save(path)
            return {"success": True, "message": f"已追加 {len(data)} 行 -> {path}"}
        finally:
            wb.close()

    def on_load(self):
        logger.info("Excel 工具已加载（openpyxl 开源组装）")

    def on_unload(self):
        logger.info("Excel 工具已卸载")
