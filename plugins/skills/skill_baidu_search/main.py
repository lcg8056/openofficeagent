"""
技能包 - 百度搜索并保存结果
"""

import os
import datetime

from sdk.plugin_base import SkillPlugin

try:
    from loguru import logger
except ImportError:
    import logging

    logging.basicConfig(level=logging.INFO)
    logger = logging.getLogger("openofficeagent")


class BaiduSearchSkill(SkillPlugin):
    """百度搜索技能"""

    def get_name(self) -> str:
        return "skill_baidu_search"

    def get_version(self) -> str:
        return "1.0.0"

    def get_description(self) -> str:
        keyword = self.config.get("keyword", "Open Office Agent")
        return f"在百度搜索「{keyword}」并把结果保存到本地文件"

    def get_steps(self) -> list:
        keyword = self.config.get("keyword", "Open Office Agent")
        return [
            {"action": "navigate", "params": {"url": "https://www.baidu.com"}},
            {"action": "wait", "params": {"ms": 1500}},
            {"action": "fill", "params": {"selector": "#kw", "value": keyword}},
            {"action": "click", "params": {"selector": "#su"}},
            {"action": "wait", "params": {"ms": 2500}},
        ]

    def execute(self, page, agent_engine) -> dict:
        """执行技能：搜索并保存结果"""
        keyword = self.config.get("keyword", "Open Office Agent")
        for step in self.get_steps():
            result = agent_engine.execute_step(page, step)
            if not result.get("success"):
                return {
                    "success": False,
                    "error": f"步骤失败: {step.get('action')} - {result.get('error')}",
                }

        # 读取结果并保存
        text = page.get_page_text(2000) or "（无内容）"
        save_dir = os.path.expanduser(self.config.get("save_dir", "~/OOAWorkspace"))
        os.makedirs(save_dir, exist_ok=True)
        filename = f"baidu_{keyword[:10]}_{datetime.datetime.now():%Y%m%d_%H%M%S}.txt"
        filepath = os.path.join(save_dir, filename)
        with open(filepath, "w", encoding="utf-8") as f:
            f.write(f"百度搜索结果 - 关键词: {keyword}\n{'=' * 40}\n\n{text}")

        logger.success(f"百度搜索完成，结果已保存: {filepath}")
        return {
            "success": True,
            "message": f"百度搜索「{keyword}」完成，结果已保存到 {filepath}",
        }

    def on_load(self):
        logger.info(f"技能已加载: {self.get_name()}")

    def on_unload(self):
        logger.info(f"技能已卸载: {self.get_name()}")
