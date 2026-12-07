"""
无头浏览器工具插件 - 由 Microsoft Playwright 开源库组装
独立于 GUI 浏览器的自动化能力：
- open: 打开 URL 并返回标题/正文摘要
- screenshot: 无头截图保存
- html: 获取页面 HTML
- js: 在页面执行 JS
- text: 获取页面文本

首次使用需安装浏览器：python -m playwright install chromium
"""

import os
import asyncio
import datetime
from pathlib import Path

from sdk.plugin_base import ToolPlugin

try:
    from loguru import logger
except ImportError:
    import logging

    logging.basicConfig(level=logging.INFO)
    logger = logging.getLogger("openofficeagent")


class PlaywrightTool(ToolPlugin):
    """Playwright 无头浏览器工具"""

    def __init__(self):
        self.config: dict = {}
        self.save_dir: str = os.path.expanduser("~/OOAWorkspace/playwright")
        self.headless: bool = True

    def get_name(self) -> str:
        return "playwright_tool"

    def get_version(self) -> str:
        return "1.0.0"

    def configure(self, config: dict):
        super().configure(config)
        self.save_dir = os.path.expanduser(
            self.config.get("save_dir", "~/OOAWorkspace/playwright")
        )
        self.headless = bool(self.config.get("headless", True))
        os.makedirs(self.save_dir, exist_ok=True)

    def get_description(self) -> str:
        return f"""
无头浏览器工具（Playwright 开源库组装）
- open: 打开 URL 并返回标题+正文（参数: url, max_len 可选）
- screenshot: 无头截图保存到 {self.save_dir}（参数: url, filename 可选）
- html: 获取页面 HTML（参数: url）
- text: 获取页面文本（参数: url, max_len 可选）
- js: 在页面执行 JS（参数: url, code）
"""

    def get_parameters_schema(self) -> dict:
        return {
            "type": "object",
            "properties": {
                "action": {
                    "type": "string",
                    "description": "操作: open, screenshot, html, text, js",
                    "enum": ["open", "screenshot", "html", "text", "js"],
                },
                "url": {"type": "string", "description": "目标 URL"},
                "filename": {"type": "string", "description": "截图文件名（可选）"},
                "max_len": {"type": "integer", "description": "文本最大长度"},
                "code": {"type": "string", "description": "要执行的 JS 代码"},
            },
            "required": ["action"],
        }

    # ---------- 执行 ----------

    def execute(self, page, **kwargs) -> dict:
        """注意：本工具不依赖 GUI 的 page，使用独立的 Playwright 浏览器"""
        action = kwargs.get("action", "")
        url = kwargs.get("url", "")
        if not url:
            return {"success": False, "error": "缺少 url 参数（Playwright 工具需要独立访问 URL）"}

        try:
            if action == "open":
                return asyncio.run(self._open(url, int(kwargs.get("max_len", 3000) or 3000)))
            elif action == "screenshot":
                return asyncio.run(self._screenshot(url, kwargs.get("filename", "")))
            elif action == "html":
                return asyncio.run(self._html(url))
            elif action == "text":
                return asyncio.run(self._text(url, int(kwargs.get("max_len", 5000) or 5000)))
            elif action == "js":
                return asyncio.run(self._js(url, kwargs.get("code", "")))
            return {"success": False, "error": f"未知操作: {action}"}
        except Exception as e:
            logger.error(f"Playwright 执行失败: {e}")
            msg = str(e)
            if "Executable doesn't exist" in msg or "playwright install" in msg:
                return {
                    "success": False,
                    "error": "Playwright 浏览器未安装，请运行: python -m playwright install chromium",
                }
            return {"success": False, "error": f"Playwright 执行失败: {msg[:200]}"}

    # ---------- 路径安全 ----------

    def _safe_screenshot_path(self, filename: str) -> tuple[str | None, str]:
        """截图只能落在配置的 save_dir 内；拒绝绝对路径越界与 .. 穿越。"""
        root = Path(os.path.abspath(os.path.expanduser(self.save_dir))).resolve()
        name = str(filename or "")
        if not name:
            name = f"pw_{datetime.datetime.now():%Y%m%d_%H%M%S}.png"
        candidate = Path(os.path.expanduser(name))
        candidate = candidate if candidate.is_absolute() else root / candidate
        try:
            resolved = candidate.resolve()
            if os.path.commonpath([str(root), str(resolved)]) != str(root):
                return None, "截图路径越界：只能写入插件 save_dir"
            if resolved == root or not resolved.name or resolved.name in (".", ".."):
                return None, "截图路径不合法"
        except (OSError, ValueError) as exc:
            return None, f"截图路径不合法: {type(exc).__name__}"
        return str(resolved), ""

    # ---------- Playwright 封装 ----------

    @staticmethod
    async def _browser():
        from playwright.async_api import async_playwright

        p = await async_playwright().start()
        browser = await p.chromium.launch(headless=True)
        return p, browser

    async def _open(self, url: str, max_len: int) -> dict:
        p, browser = await self._browser()
        try:
            page = await browser.new_page()
            await page.goto(url, timeout=30000, wait_until="domcontentloaded")
            title = await page.title()
            content = await page.evaluate(
                "() => (document.body ? document.body.innerText.slice(0, 6000) : '')"
            )
            return {
                "success": True,
                "engine": "playwright",
                "title": title,
                "url": url,
                "content": (content or "")[:max_len],
            }
        finally:
            await browser.close()
            await p.stop()

    async def _screenshot(self, url: str, filename: str) -> dict:
        path, err = self._safe_screenshot_path(filename)
        if err:
            return {"success": False, "error": err}
        p, browser = await self._browser()
        try:
            page = await browser.new_page(viewport={"width": 1280, "height": 800})
            await page.goto(url, timeout=30000, wait_until="domcontentloaded")
            await page.wait_for_timeout(1500)
            os.makedirs(os.path.dirname(path), exist_ok=True)
            await page.screenshot(path=path, full_page=True)
            return {"success": True, "message": f"截图已保存 -> {path}", "path": path}
        finally:
            await browser.close()
            await p.stop()

    async def _html(self, url: str) -> dict:
        p, browser = await self._browser()
        try:
            page = await browser.new_page()
            await page.goto(url, timeout=30000, wait_until="domcontentloaded")
            html = await page.content()
            return {"success": True, "content": html[:50000], "length": len(html)}
        finally:
            await browser.close()
            await p.stop()

    async def _text(self, url: str, max_len: int) -> dict:
        p, browser = await self._browser()
        try:
            page = await browser.new_page()
            await page.goto(url, timeout=30000, wait_until="domcontentloaded")
            text = await page.evaluate(
                "() => (document.body ? document.body.innerText : '')"
            )
            return {"success": True, "content": (text or "")[:max_len]}
        finally:
            await browser.close()
            await p.stop()

    async def _js(self, url: str, code: str) -> dict:
        if not code:
            return {"success": False, "error": "缺少 code 参数"}
        p, browser = await self._browser()
        try:
            page = await browser.new_page()
            await page.goto(url, timeout=30000, wait_until="domcontentloaded")
            result = await page.evaluate(code)
            return {"success": True, "content": result}
        finally:
            await browser.close()
            await p.stop()

    def on_load(self):
        logger.info("Playwright 工具已加载（浏览器未下载时首次使用会提示安装）")

    def on_unload(self):
        logger.info("Playwright 工具已卸载")
