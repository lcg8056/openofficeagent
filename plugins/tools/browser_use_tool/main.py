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
        # 默认走已验证的本地直驱闭环；browser-use 0.13.x 依赖常驻 daemon，
        # daemon 起不来会 30s 超时，不能作为默认引擎（违反"装了就能用"）。
        self.engine: str = "playwright"

    def get_name(self) -> str:
        return "browser_use_tool"

    def get_version(self) -> str:
        return "1.1.0"

    def configure(self, config: dict):
        super().configure(config)
        self.headless = bool(self.config.get("headless", True))
        self.max_steps = int(self.config.get("max_steps", 10) or 10)
        engine = str(self.config.get("engine", "playwright")).lower()
        self.engine = engine if engine in ("playwright", "browser-use") else "playwright"

    def get_description(self) -> str:
        return """
AI 浏览器 Agent：用 LLM 自主完成网页任务（登录、填表、搜索、抓取、发布等）
默认引擎=本地直驱 Playwright（零 daemon、已真实闭环验证）；
可选 engine=browser-use（需其 daemon 常驻，环境不支持时会超时）。
参数: task (任务描述), url (起始网址, 可选), max_steps (最大步骤, 可选)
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

        # 默认引擎：复用 run_headless 的真实闭环，不依赖 browser-use daemon
        if self.engine == "playwright":
            return self._run_local_loop(
                task, max_steps,
                tenant_id=kwargs.get("tenant_id") or self.config.get("tenant_id"),
                session_id=kwargs.get("session_id") or self.config.get("session_id"),
                persist_login=kwargs.get("persist_login",
                                        self.config.get("persist_login", False)),
                # 🔴 allow_high_risk 只能由宿主配置注入，绝不允许 LLM 在参数里自证放行。
                allow_high_risk=bool(self.config.get("allow_high_risk", False)),
            )

        try:
            # 可选引擎：懒加载 browser-use（导入较重，且需要 daemon + 浏览器二进制）
            return asyncio.run(self._run_browser_use(task, max_steps))
        except Exception as e:
            logger.error(f"browser-use 执行失败: {e}")
            msg = str(e)
            if "BrowserStartEvent" in msg or "watchdog" in msg.lower() or "timed out" in msg.lower():
                return {
                    "success": False,
                    "error": ("browser-use daemon 未就绪（BrowserStartEvent 超时）。"
                              "这是环境依赖问题，不是任务失败；请把 engine 改回 playwright "
                              "使用已验证的本地直驱闭环。"),
                }
            if "playwright install" in msg or "Executable doesn't exist" in msg or "executable" in msg.lower():
                return {
                    "success": False,
                    "error": "浏览器内核缺失，请运行: python -m playwright install chromium",
                }
            if "api_key" in msg.lower() or "401" in msg or "authentication" in msg.lower():
                return {
                    "success": False,
                    "error": "LLM 调用失败：请检查 API Key 配置（设置 → LLM 配置）",
                }
            return {"success": False, "error": f"browser-use 执行失败: {msg[:300]}"}

    # ---------- 默认引擎：已验证的本地直驱闭环 ----------

    def _run_local_loop(self, task: str, max_steps: int, tenant_id=None,
                        session_id=None, persist_login=False,
                        allow_high_risk: bool = False) -> dict:
        """复用 run_headless.run_task：同一套 LLM 配置、动作历史、失败拦截逻辑。"""
        try:
            import sys
            from pathlib import Path

            root = Path(__file__).resolve().parents[3]
            if str(root) not in sys.path:
                sys.path.insert(0, str(root))
            from run_headless import load_config, run_task

            cfg = load_config()
            cfg = dict(cfg)
            cfg["browser"] = dict(cfg.get("browser", {}))
            cfg["browser"]["max_steps"] = max_steps
            answer = run_task(
                task, cfg,
                backend_override=self.config.get("browser_backend"),
                tenant_id=tenant_id, session_id=session_id,
                persist_login=persist_login, allow_high_risk=allow_high_risk,
            )
            if not answer:
                return {"success": False, "engine": "playwright-direct",
                        "content": "", "error": "达到最大步骤仍未完成任务"}
            return {"success": True, "engine": "playwright-direct",
                    "content": answer, "steps": []}
        except Exception as e:
            logger.error(f"本地浏览器闭环执行失败: {e}")
            return {"success": False, "engine": "playwright-direct",
                    "error": f"{type(e).__name__}: {str(e)[:300]}"}

    # ---------- browser-use 封装 ----------

    def _build_llm(self):
        """根据项目 LLM 配置构造 browser-use 可用的 ChatOpenAI。

        🔴 2026-12-06：这是独立的云端 LLM 旁路，必须和主网关同判据：
        强制本地运行时拒绝；用户端不读配置里的明文 Key，云端需服务端代理契约。
        """
        from langchain_openai import ChatOpenAI
        from core.privacy_filter import policy_from_config
        policy = policy_from_config()
        if policy.get("local_only"):
            raise RuntimeError(
                "已开启『强制本地运行』：browser-use 云端引擎属云端出站，未发起请求")

        llm_cfg = self.config.get("llm", {})
        providers = llm_cfg.get("providers", {})
        provider = llm_cfg.get("provider") or llm_cfg.get("default", "ollama")

        if provider in ("openai", "deepseek"):
            if os.environ.get("OOA_DEV_LOCAL_LLM_KEY") != "1":
                raise RuntimeError(
                    "用户端不持有明文 API Key；browser-use 云端引擎需服务端代理"
                    "（当前未定义），本次未发起请求")
            env_key = (os.environ.get("OPENAI_API_KEY", "") if provider == "openai"
                       else os.environ.get("DEEPSEEK_API_KEY", ""))
            if not env_key:
                raise RuntimeError(
                    f"开发直连需进程环境变量提供 {provider} Key，未读取配置明文；本次未发起请求")
            cfg = providers.get(provider, {})
            llm = ChatOpenAI(
                model=cfg.get("model", "gpt-4o-mini"),
                api_key=env_key,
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
        from core.privacy_filter import policy_from_config, redact_text
        policy = policy_from_config()
        if policy.get("local_only"):
            raise RuntimeError(
                "已开启『强制本地运行』：browser-use 云端引擎属云端出站，未发起请求")
        if policy.get("redact_outbound", True):
            task, _hits = redact_text(task)

        llm = self._build_llm()
        browser = None
        try:
            browser = Browser(headless=self.headless)
            agent = Agent(task=task, llm=llm, browser=browser, max_steps=max_steps)
            result = await agent.run()
        finally:
            # P2：异常路径也必须关闭浏览器，避免无头 Chromium 进程泄漏。
            if browser is not None:
                try:
                    await browser.close()
                except Exception as exc:
                    logger.warning(f"browser-use 关闭浏览器失败: {type(exc).__name__}: {str(exc)[:120]}")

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
