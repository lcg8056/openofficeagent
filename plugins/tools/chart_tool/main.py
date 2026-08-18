"""
数据可视化工具插件 - 由 matplotlib 开源库组装
- line: 折线图（参数: filename, labels 列表, series 数值列表, title 可选）
- bar: 柱状图（参数: filename, labels 列表, values 数值列表, title 可选）
- pie: 饼图（参数: filename, labels 列表, values 数值列表, title 可选）
"""

import os

from sdk.plugin_base import ToolPlugin

try:
    from loguru import logger
except ImportError:
    import logging

    logging.basicConfig(level=logging.INFO)
    logger = logging.getLogger("agentbrowser")


class ChartTool(ToolPlugin):
    """数据可视化工具（matplotlib 组装）"""

    def __init__(self):
        self.config: dict = {}
        self.save_dir: str = os.path.expanduser("~/AgentBrowserWorkspace/charts")

    def get_name(self) -> str:
        return "chart_tool"

    def get_version(self) -> str:
        return "1.0.0"

    def configure(self, config: dict):
        super().configure(config)
        self.save_dir = os.path.expanduser(
            self.config.get("save_dir", "~/AgentBrowserWorkspace/charts")
        )
        os.makedirs(self.save_dir, exist_ok=True)

    def get_description(self) -> str:
        return f"""
数据可视化（matplotlib 开源库组装，保存目录: {self.save_dir}）
- line: 折线图（参数: filename, labels, series, title 可选）
- bar: 柱状图（参数: filename, labels, values, title 可选）
- pie: 饼图（参数: filename, labels, values, title 可选）
"""

    def get_parameters_schema(self) -> dict:
        return {
            "type": "object",
            "properties": {
                "action": {
                    "type": "string",
                    "description": "操作: line, bar, pie",
                    "enum": ["line", "bar", "pie"],
                },
                "filename": {"type": "string", "description": "输出图片文件名"},
                "labels": {"type": "array", "description": "标签列表"},
                "series": {"type": "array", "description": "数值序列（line，可多维）"},
                "values": {"type": "array", "description": "数值列表（bar/pie）"},
                "title": {"type": "string", "description": "图表标题（可选）"},
            },
            "required": ["action", "filename", "labels"],
        }

    def _out_path(self, filename: str) -> str:
        if not filename.endswith(".png"):
            filename += ".png"
        return filename if os.path.isabs(filename) else os.path.join(self.save_dir, filename)

    def execute(self, page, **kwargs) -> dict:
        import matplotlib

        matplotlib.use("Agg")  # 无显示环境
        import matplotlib.pyplot as plt

        action = kwargs.get("action", "")
        filename = kwargs.get("filename", "chart")
        labels = kwargs.get("labels") or []
        title = kwargs.get("title", "")
        path = self._out_path(filename)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        try:
            fig, ax = plt.subplots(figsize=(8, 5))
            if action == "line":
                series = kwargs.get("series") or []
                # 支持多条线：series 为 [[...],[...]] 或 [...]
                if series and isinstance(series[0], (list, tuple)):
                    for i, s in enumerate(series):
                        ax.plot(range(len(s)), s, label=f"序列{i + 1}")
                    ax.legend()
                else:
                    ax.plot(range(len(series)), series)
                ax.set_xticks(range(len(labels)))
                ax.set_xticklabels(labels, rotation=30)
            elif action == "bar":
                values = kwargs.get("values") or []
                ax.bar(labels, values)
                ax.set_xticklabels(labels, rotation=30)
            elif action == "pie":
                values = kwargs.get("values") or []
                ax.pie(values, labels=labels, autopct="%1.1f%%")
            else:
                return {"success": False, "error": f"未知操作: {action}"}
            if title:
                ax.set_title(title)
            fig.tight_layout()
            fig.savefig(path)
            plt.close(fig)
            return {"success": True, "message": f"图表已生成 -> {path}", "path": path}
        except Exception as e:
            plt.close("all")
            return {"success": False, "error": f"图表生成失败: {e}"}

    def on_load(self):
        logger.info(f"图表工具已加载（matplotlib 开源组装，保存目录: {self.save_dir}）")

    def on_unload(self):
        logger.info("图表工具已卸载")
