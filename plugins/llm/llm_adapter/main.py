"""
多 LLM 适配器插件
统一接口，通过配置切换 Provider（Ollama / OpenAI / DeepSeek / Claude）
参考交付文档 v2.0 第三部分 3.6
"""

import os
import sys

# 确保可以导入同目录下的 providers 包
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from sdk.plugin_base import LLMAdapterPlugin

from providers.base import ProviderBase
from providers.ollama import OllamaProvider
from providers.openai import OpenAIProvider
from providers.deepseek import DeepSeekProvider
from providers.claude import ClaudeProvider

try:
    from loguru import logger
except ImportError:
    import logging

    logging.basicConfig(level=logging.INFO)
    logger = logging.getLogger("openofficeagent")


class LLMAdapterPlugin(LLMAdapterPlugin):
    """多 LLM 适配器插件"""

    PROVIDER_CLASSES = {
        "ollama": OllamaProvider,
        "openai": OpenAIProvider,
        "deepseek": DeepSeekProvider,
        "claude": ClaudeProvider,
    }

    def __init__(self):
        self.config: dict = {}
        self.provider: ProviderBase = OllamaProvider()
        self.gateway_tenant: str = ""   # 设置后 chat() 走统一网关计量
        self._gateway = None
        # 只读记录最近一次实际路由，供 GUI trace/排障；不参与决策、不外发。
        self.last_route: str = ""

    def get_name(self) -> str:
        return "llm_adapter"

    def get_version(self) -> str:
        return "1.0.0"

    def configure(self, config: dict):
        """注入配置：选择当前 provider 并配置它"""
        self.config = config or {}
        provider_name = self.config.get("provider", "ollama")
        self.set_provider(provider_name)

    def set_provider(self, provider_name: str) -> bool:
        """切换 Provider"""
        provider_cls = self.PROVIDER_CLASSES.get(provider_name)
        if not provider_cls:
            logger.error(f"未知 Provider: {provider_name}")
            return False
        provider_cfg = self.config.get("providers", {}).get(provider_name, {})
        self.provider = provider_cls()
        self.provider.configure(provider_cfg)
        logger.info(f"LLM Provider 已切换: {provider_name} ({self.provider.get_model()})")
        return True

    def get_provider_name(self) -> str:
        """当前 Provider 名称"""
        return self.provider.get_name()

    # ---------- 统一网关（多租户计量） ----------

    def set_gateway_tenant(self, tenant_id: str):
        """设置后所有 chat() 经统一网关：Key 不出网关 + 按租户计量 + 总开关生效。
        传空字符串则回到直连模式（本地开发兼容）。"""
        self.gateway_tenant = tenant_id or ""
        if tenant_id:
            from gateway.llm_gateway import LLMGateway
            self._gateway = LLMGateway()
            logger.info(f"LLM 已接入统一网关，租户: {tenant_id}")
        else:
            self._gateway = None

    # ---------- LLMAdapterPlugin 接口 ----------

    def _gateway_chat(self, messages: list) -> str:
        """统一网关调用（唯一云端出口：服务端 Key + 积分 + 多模型降级）。"""
        # 路由提示取真实 user 文本，不要喂整个消息 dict；否则 CostGuard
        # 可能只看到 {'role'... 而把用户目标中的网址/动作词漏掉。
        hint = ""
        for msg in reversed(list(messages or [])):
            if isinstance(msg, dict) and str(msg.get("role") or "") == "user":
                hint = str(msg.get("content") or "")[:300]
                break
        if not hint:
            hint = str(messages[-1])[:200] if messages else ""
        r = self._gateway.chat(self.gateway_tenant, messages, task_hint=hint)
        self.last_route = str(r.get("routed") or "")
        return r["content"]

    def chat(self, messages: list) -> str:
        """调用 LLM：已登录统一走网关（含故障降级），否则直连当前 Provider。"""
        from core.privacy_filter import policy_from_config, redact_outbound
        policy = policy_from_config()
        if self.gateway_tenant and self._gateway is not None:
            return self._gateway_chat(messages)
        # 🔴 2026-12-11 / 1.0.15：已登录但 adapter 尚未挂租户时补挂网关。
        # 直连 Provider 走本机明文/空 Key，既无服务端积分计量，也拿不到
        # "多模型故障降级"能力；已登录用户必须收敛到网关唯一出口。
        # 未登录 / 网关未启用 / 显式开发直连开关时维持原兼容路径，不伪造成功。
        if os.environ.get("OOA_DEV_LOCAL_LLM_KEY") != "1" and not policy.get("local_only"):
            try:
                from core.llm_key_path import bind_llm_adapter
                if bind_llm_adapter(self) and self._gateway is not None:
                    return self._gateway_chat(messages)
            except Exception:
                pass  # 补挂失败不伪装；继续走既有兼容路径与 fail-closed 判据
        # 🔴 直连 Provider 是云端旁路：强制本地-only 时必须一起堵住，
        # 否则只改网关并不能真正"禁止一切云端出站"。
        if policy.get("local_only"):
            raise RuntimeError(
                "已开启『强制本地运行』：直连 Provider 属云端出站，本次未发起请求")
        if not self.provider.is_available():
            raise RuntimeError(
                f"Provider '{self.provider.get_name()}' 不可用，请检查配置"
            )
        safe, _ = redact_outbound(
            messages, enabled=bool(policy.get("redact_outbound", True)))
        self.last_route = "direct_provider"
        return self.provider.chat(safe)

    def get_available_models(self) -> list:
        """可用模型列表"""
        return self.provider.get_models()

    def get_current_model(self) -> str:
        """当前模型名称"""
        return self.provider.get_model()

    def get_model_name(self) -> str:
        return f"{self.provider.get_name()}/{self.provider.get_model()}"

    # ---------- 生命周期 ----------

    def on_load(self):
        logger.info(f"LLM 适配器插件已加载: {self.get_model_name()}")

    def on_unload(self):
        logger.info("LLM 适配器插件已卸载")
