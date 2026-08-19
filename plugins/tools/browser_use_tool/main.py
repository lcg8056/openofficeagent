"""
AI 浏览器 Agent 工具 - 由 browser-use 开源框架组装
browser-use (https://github.com/browser-use/browser-use) 是目前最流行的
开源 AI 浏览器 Agent 框架，让 LLM 自主规划并操作浏览器完成网页任务。

本插件把 browser-use 与项目的 LLM 配置打通：
- OpenAI / DeepSeek / Ollama(OpenAI 兼容) 直接可用
- 首次使用需安装浏览器: python -m playwright install chromium
"""

import os
import asyncio

from sdk.plugin_base import ToolPlugin

try:
    from loguru import logger
except ImportError:
    import logging

    logging.basicConfig(level=logging.INFO)
    logger = logging.getLogger("openofficeagent")


class BrowserUseTool(ToolPlugin):
    """browser-use AI Agent 工具"""

    def __init__(self):
        self.config: dict = {}
        self.headless: bool = True
        self.max_steps: int = 10

    def get_name(self) -> str:
        return "browser_use_tool"

    def get_version(self) -> str:
        return "1.0.0"

    def configure(self, config: dict):
        super().configure(config)
        self.headless = bool(self.config.get("headless", True))
        self.max_steps = int(self.config.get("max_steps", 10) or 10)

    def get_description(self) -> str:
        return """
AI 浏览器 Agent（browser-use 开源框架组装）
用 LLM 自主完成复杂的网页任务（登录、填表、搜索、抓取、下单等）
参数: task (任务描述, 如"打开百度搜索 Python 并返回第一条结果标题"),
url (起始网址, 可选), max_steps (最大步骤, 可选)
"""

    def get_parameters_schema(self) -> dict:
        return {
            "type": "object",
            "properties": {
                "task": {"type": "string", "description": "自然语言任务描述"},
                "url": {"type": "string", "description": "起始网址（可选）"},
                "max_steps": {"type": "integer", "description": "最大执行步骤（默认 10）"},
            },
            "required": ["task"],
        }

    # ---------- 执行 ----------

    def execute(self, page, **kwargs) -> dict:
        task = kwargs.get("task", "").strip()
        if not task:
            return {"success": False, "error": "缺少 task 参数"}
        url = kwargs.get("url", "")
        if url:
            task = f"先打开 {url}，然后: {task}"
        max_steps = int(kwargs.get("max_steps", self.max_steps) or self.max_steps)

        try:
            # 懒加载 browser-use（导入较重，且需要浏览器二进制）
            return asyncio.run(self._run_browser_use(task, max_steps))
        except Exception as e:
            logger.error(f"browser-use 执行失败: {e}")
            msg = str(e)
            if "playwright install" in msg or "Executable doesn't exist" in msg or "executable" in msg.lower():
                return {
                    "success": False,
                    "error": "browser-use 需要浏览器二进制，请先运行: python -m playwright install chromium",
                }
            if "api_key" in msg.lower() or "401" in msg or "authentication" in msg.lower():
                return {
                    "success": False,
                    "error": "LLM 调用失败：请检查 API Key 配置（设置 → LLM 配置）",
                }
            return {"success": False, "error": f"browser-use 执行失败: {msg[:300]}"}

    # ---------- browser-use 封装 ----------

    def _build_llm(self):
        """根据项目 LLM 配置构造 browser-use 可用的 ChatOpenAI"""
        from langchain_openai import ChatOpenAI

        llm_cfg = self.config.get("llm", {})
        providers = llm_cfg.get("providers", {})
        provider = llm_cfg.get("provider") or llm_cfg.get("default", "ollama")

        if provider in ("openai", "deepseek"):
            cfg = providers.get(provider, {})
            llm = ChatOpenAI(
                model=cfg.get("model", "gpt-4o-mini"),
                api_key=cfg.get("api_key", ""),
                base_url=cfg.get("base_url", ""),
                temperature=0.3,
            )
        elif provider == "ollama":
            cfg = providers.get("ollama", {})
            base_url = cfg.get("base_url", "http://localhost:11434").rstrip("/")
            llm = ChatOpenAI(
                model=cfg.get("model", "qwen2.5:1.5b"),
                api_key="ollama",  # Ollama OpenAI 兼容端点
                base_url=f"{base_url}/v1",
                temperature=0.3,
            )
        else:
            raise RuntimeError(
                f"browser-use 暂不支持 Provider: {provider}（支持 ollama/openai/deepseek）"
            )

        # browser-use 0.13.x 需要 llm.provider / llm.model 属性，
        # ChatOpenAI 是 pydantic 模型（不允许额外字段），用 object.__setattr__ 绕过校验
        object.__setattr__(llm, "provider", provider)
        if not hasattr(llm, "model"):
            model_name = getattr(llm, "model_name", "") or cfg.get("model", "")
            object.__setattr__(llm, "model", model_name)
        return llm

    async def _run_browser_use(self, task: str, max_steps: int) -> dict:
        # browser-use 0.13.x: Browser 直接接受 headless 参数（无需 BrowserConfig）
        from browser_use import Agent, Browser

        llm = self._build_llm()
        browser = Browser(headless=self.headless)
        agent = Agent(task=task, llm=llm, browser=browser, max_steps=max_steps)

        result = await agent.run()
        await browser.close()

        final = getattr(result, "final_result", lambda: None)()
        history = getattr(result, "history", [])
        steps = []
        for h in list(history)[-10:]:
            try:
                steps.append(str(h)[:200])
            except Exception:
                pass
        return {
            "success": bool(final),
            "engine": "browser-use",
            "content": final or "",
            "steps": steps,
        }

    # ---------- 生命周期 ----------

    def on_load(self):
        logger.info("browser-use AI Agent 工具已加载（开源组装）")

    def on_unload(self):
        logger.info("browser-use AI Agent 工具已卸载")
