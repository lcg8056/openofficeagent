"""
Ollama Provider - 本地 LLM（免费，隐私安全）
参考交付文档 v2.0 第三部分 3.6
"""

from typing import Dict, List

import requests

from providers.base import ProviderBase

try:
    from loguru import logger
except ImportError:
    import logging

    logging.basicConfig(level=logging.INFO)
    logger = logging.getLogger("openofficeagent")


class OllamaProvider(ProviderBase):
    """本地 Ollama Provider"""

    name = "ollama"

    def __init__(self):
        super().__init__()
        self.base_url = "http://localhost:11434"
        self.model = "qwen2.5:1.5b"

    def configure(self, config: dict):
        super().configure(config)
        self.base_url = self.config.get("base_url", self.base_url).rstrip("/")
        self.model = self.config.get("model", self.model)

    def chat(self, messages: List[Dict[str, str]]) -> str:
        """调用 Ollama /api/chat 接口"""
        payload = {
            "model": self.model,
            "messages": messages,
            "stream": False,
        }
        response = requests.post(
            f"{self.base_url}/api/chat", json=payload, timeout=120
        )
        response.raise_for_status()
        return response.json()["message"]["content"]

    def get_name(self) -> str:
        return "ollama"

    def get_models(self) -> List[str]:
        """从 Ollama API 获取已安装的模型列表"""
        try:
            response = requests.get(f"{self.base_url}/api/tags", timeout=10)
            response.raise_for_status()
            return [m["name"] for m in response.json().get("models", [])]
        except Exception as e:
            logger.warning(f"获取 Ollama 模型列表失败: {e}")
            return [self.model]

    def is_available(self) -> bool:
        """检查本地 Ollama 服务是否运行"""
        try:
            response = requests.get(f"{self.base_url}/api/tags", timeout=5)
            return response.status_code == 200
        except Exception:
            return False
