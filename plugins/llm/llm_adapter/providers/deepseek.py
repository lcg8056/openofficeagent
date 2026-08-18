"""
DeepSeek Provider - 云端 LLM（需要 API Key）
DeepSeek 使用 OpenAI 兼容接口（/v1/chat/completions）
参考交付文档 v2.0 第三部分 3.6
"""

import os
from typing import Dict, List

import requests

from providers.base import ProviderBase


class DeepSeekProvider(ProviderBase):
    """DeepSeek Provider"""

    name = "deepseek"

    def __init__(self):
        super().__init__()
        self.api_key = ""
        self.base_url = "https://api.deepseek.com/v1"
        self.model = "deepseek-chat"

    def configure(self, config: dict):
        super().configure(config)
        self.api_key = self.config.get("api_key") or os.environ.get("DEEPSEEK_API_KEY", "")
        self.base_url = self.config.get("base_url", self.base_url).rstrip("/")
        self.model = self.config.get("model", self.model)

    def chat(self, messages: List[Dict[str, str]]) -> str:
        """调用 DeepSeek 的 /chat/completions 接口（OpenAI 兼容）"""
        headers = {"Authorization": f"Bearer {self.api_key}"}
        payload = {
            "model": self.model,
            "messages": messages,
            "temperature": 0.3,
        }
        response = requests.post(
            f"{self.base_url}/chat/completions",
            headers=headers,
            json=payload,
            timeout=120,
        )
        response.raise_for_status()
        return response.json()["choices"][0]["message"]["content"]

    def get_name(self) -> str:
        return "deepseek"

    def get_models(self) -> List[str]:
        return ["deepseek-chat", "deepseek-reasoner", self.model]

    def is_available(self) -> bool:
        """有 API Key 即可用"""
        return bool(self.api_key)
