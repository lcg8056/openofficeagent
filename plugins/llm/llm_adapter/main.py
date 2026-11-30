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

    # ---------- LLMAdapterPlugin 接口 ----------

    def chat(self, messages: list) -> str:
        """调用当前 Provider 的 chat 接口"""
        if not self.provider.is_available():
            raise RuntimeError(
                f"Provider '{self.provider.get_name()}' 不可用，请检查配置"
            )
        return self.provider.chat(messages)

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
