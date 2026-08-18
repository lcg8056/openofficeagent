"""
技能包 - 下载当前页面所有图片
"""

import os

import requests

from sdk.plugin_base import SkillPlugin

try:
    from loguru import logger
except ImportError:
    import logging

    logging.basicConfig(level=logging.INFO)
    logger = logging.getLogger("agentbrowser")


class DownloadImagesSkill(SkillPlugin):
    """下载页面图片技能"""

    def get_name(self) -> str:
        return "skill_download_images"

    def get_version(self) -> str:
        return "1.0.0"

    def get_description(self) -> str:
        return "下载当前页面上的所有图片到本地目录"

    def get_steps(self) -> list:
        # 本技能不走固定步骤，execute 自定义实现
        return []

    def _collect_image_urls(self, page) -> list:
        """通过 JS 收集页面所有图片 URL"""
        js_code = """
        (function() {
            const urls = [];
            document.querySelectorAll('img').forEach(img => {
                const src = img.currentSrc || img.src;
                if (src && src.startsWith('http')) urls.push(src);
            });
            return urls;
        })();
        """
        return page.execute_js(js_code) or []

    def execute(self, page, agent_engine) -> dict:
        """下载当前页面所有图片"""
        max_images = int(self.config.get("max_images", 50))
        urls = self._collect_image_urls(page)[:max_images]
        if not urls:
            return {"success": False, "error": "当前页面没有找到图片"}

        save_dir = os.path.expanduser(
            self.config.get("save_dir", "~/AgentBrowserWorkspace/images")
        )
        os.makedirs(save_dir, exist_ok=True)

        saved = 0
        failed = 0
        for i, url in enumerate(urls):
            try:
                resp = requests.get(url, timeout=15)
                if resp.status_code != 200:
                    failed += 1
                    continue
                ext = os.path.splitext(url.split("?")[0])[1] or ".jpg"
                if ext.lower() not in (".jpg", ".jpeg", ".png", ".gif", ".webp", ".svg"):
                    ext = ".jpg"
                filename = f"img_{datetime_now()}_{i}{ext}"
                with open(os.path.join(save_dir, filename), "wb") as f:
                    f.write(resp.content)
                saved += 1
            except Exception as e:
                logger.debug(f"下载图片失败 {url}: {e}")
                failed += 1

        logger.success(f"图片下载完成: {saved} 成功 / {failed} 失败 -> {save_dir}")
        return {
            "success": True,
            "message": f"下载完成: {saved}/{len(urls)} 张图片已保存到 {save_dir}",
        }

    def on_load(self):
        logger.info(f"技能已加载: {self.get_name()}")

    def on_unload(self):
        logger.info(f"技能已卸载: {self.get_name()}")


def datetime_now() -> str:
    import datetime

    return datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
