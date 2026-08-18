"""
下载工具插件 - 下载 URL / 保存当前页面文本 / HTML / 截图
"""

import os
import datetime

import requests

from sdk.plugin_base import ToolPlugin

try:
    from loguru import logger
except ImportError:
    import logging

    logging.basicConfig(level=logging.INFO)
    logger = logging.getLogger("agentbrowser")


class DownloadTool(ToolPlugin):
    """下载工具"""

    def __init__(self):
        self.config: dict = {}
        self.save_dir: str = os.path.expanduser("~/AgentBrowserWorkspace/downloads")

    def get_name(self) -> str:
        return "download_tool"

    def get_version(self) -> str:
        return "1.0.0"

    def configure(self, config: dict):
        super().configure(config)
        self.save_dir = os.path.expanduser(
            self.config.get("save_dir", "~/AgentBrowserWorkspace/downloads")
        )
        os.makedirs(self.save_dir, exist_ok=True)

    def get_description(self) -> str:
        return f"""
下载工具（保存目录: {self.save_dir}）
- download: 下载 URL 到本地（参数: url, filename 可选）
- save_text: 保存当前页面文本（参数: filename 可选）
- save_html: 保存当前页面 HTML（参数: filename 可选）
- save_screenshot: 保存当前页面截图（参数: filename 可选）
"""

    def get_parameters_schema(self) -> dict:
        return {
            "type": "object",
            "properties": {
                "action": {
                    "type": "string",
                    "description": "操作: download, save_text, save_html, save_screenshot",
                    "enum": ["download", "save_text", "save_html", "save_screenshot"],
                },
                "url": {"type": "string", "description": "要下载的 URL"},
                "filename": {"type": "string", "description": "保存的文件名"},
            },
            "required": ["action"],
        }

    def _ts(self) -> str:
        return datetime.datetime.now().strftime("%Y%m%d_%H%M%S")

    def _new_path(self, filename: str, fallback_ext: str) -> str:
        if not filename:
            filename = f"{self._ts()}{fallback_ext}"
        if not os.path.isabs(filename):
            filename = os.path.join(self.save_dir, filename)
        os.makedirs(os.path.dirname(filename), exist_ok=True)
        return filename

    def _download_url(self, url: str, filename: str = "") -> dict:
        if not url:
            return {"success": False, "error": "缺少 url 参数"}
        try:
            resp = requests.get(url, timeout=60)
            resp.raise_for_status()
            ext = os.path.splitext(url.split("?")[0])[1] or ".bin"
            path = self._new_path(filename, ext)
            with open(path, "wb") as f:
                f.write(resp.content)
            return {
                "success": True,
                "message": f"已下载 {len(resp.content)} 字节 -> {path}",
                "path": path,
            }
        except Exception as e:
            return {"success": False, "error": f"下载失败: {e}"}

    def _save_text(self, page, filename: str = "") -> dict:
        text = page.get_page_text(200000)
        path = self._new_path(filename, ".txt")
        with open(path, "w", encoding="utf-8") as f:
            f.write(f"# {page.get_page_title()}\n# {page.get_current_url()}\n\n{text}")
        return {"success": True, "message": f"页面文本已保存 -> {path}", "path": path}

    def _save_html(self, page, filename: str = "") -> dict:
        html = page.execute_js("document.documentElement.outerHTML") or ""
        path = self._new_path(filename, ".html")
        with open(path, "w", encoding="utf-8") as f:
            f.write(html)
        return {"success": True, "message": f"页面 HTML 已保存 -> {path}", "path": path}

    def _save_screenshot(self, page, filename: str = "") -> dict:
        path = self._new_path(filename, ".png")
        data = page.screenshot(path)
        return {
            "success": True,
            "message": f"截图已保存 -> {path}",
            "path": path,
            "bytes": len(data),
        }

    def execute(self, page, **kwargs) -> dict:
        action = kwargs.get("action", "")
        if action == "download":
            return self._download_url(kwargs.get("url", ""), kwargs.get("filename", ""))
        elif action == "save_text":
            return self._save_text(page, kwargs.get("filename", ""))
        elif action == "save_html":
            return self._save_html(page, kwargs.get("filename", ""))
        elif action == "save_screenshot":
            return self._save_screenshot(page, kwargs.get("filename", ""))
        return {"success": False, "error": f"未知操作: {action}"}

    def on_load(self):
        logger.info(f"下载工具已加载，保存目录: {self.save_dir}")

    def on_unload(self):
        logger.info("下载工具已卸载")
