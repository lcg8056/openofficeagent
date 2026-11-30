"""
技能包 - 自动登录微博
账号密码在插件配置中设置（config/skill_weibo_login.json），
或用户手动登录一次后，由会话 Profile 自动复用登录态。
"""

from sdk.plugin_base import SkillPlugin

try:
    from loguru import logger
except ImportError:
    import logging

    logging.basicConfig(level=logging.INFO)
    logger = logging.getLogger("openofficeagent")


class WeiboLoginSkill(SkillPlugin):
    """微博登录技能"""

    def get_name(self) -> str:
        return "skill_weibo_login"

    def get_version(self) -> str:
        return "1.0.0"

    def get_description(self) -> str:
        return "自动登录微博（如已登录则跳过）"

    def get_steps(self) -> list:
        login_url = self.config.get("login_url", "https://weibo.com")
        username = self.config.get("username", "")
        password = self.config.get("password", "")
        steps = [
            {"action": "navigate", "params": {"url": login_url}},
            {"action": "wait", "params": {"ms": 2000}},
        ]
        if username and password:
            steps += [
                # 打开登录弹窗（右上角"登录"按钮）
                {"action": "click", "params": {"selector": ".woo-pop-ctrl .woo-button-primary, a[href*='passport.weibo.com'], .login"}},
                {"action": "wait", "params": {"ms": 1000}},
                {"action": "fill", "params": {"selector": "#loginname, input[name='username'], input[type='text']", "value": username}},
                {"action": "fill", "params": {"selector": "input[name='password'], input[type='password']", "value": password}},
                {"action": "click", "params": {"selector": "a[action-type='btn_submit'], .btn_login"}},
                {"action": "wait", "params": {"ms": 3000}},
            ]
        return steps

    def execute(self, page, agent_engine) -> dict:
        """执行登录流程"""
        username = self.config.get("username", "")
        password = self.config.get("password", "")
        if not username or not password:
            return {
                "success": False,
                "error": "未配置微博账号密码。请在 config/skill_weibo_login.json 中设置 username/password",
            }

        for step in self.get_steps():
            result = agent_engine.execute_step(page, step)
            if not result.get("success"):
                logger.warning(f"步骤未成功（可忽略）: {step.get('action')} - {result.get('error')}")

        page.wait_for_load(15000)
        url = page.get_current_url()
        logged_in = "passport" not in url and "login" not in url.lower()
        return {
            "success": True,
            "message": "微博登录流程执行完成" + ("，检测到已登录" if logged_in else "，请检查页面确认登录状态"),
        }

    def on_load(self):
        logger.info(f"技能已加载: {self.get_name()}")

    def on_unload(self):
        logger.info(f"技能已卸载: {self.get_name()}")
