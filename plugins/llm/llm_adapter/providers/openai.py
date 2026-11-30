"""
OpenAI Provider - 云端 LLM（需要 API Key）
OpenAI 兼容接口（/v1/chat/completions）
参考交付文档 v2.0 第三部分 3.6
"""

import os
from typing import Dict, List

import requests

from providers.base import ProviderBase


class OpenAIProvider(ProviderBase):
    """OpenAI Provider"""

    name = "openai"

    def __init__(self):
        super().__init__()
        self.api_key = ""
        self.base_url = "https://api.openai.com/v1"
        self.model = "gpt-4o-mini"

    def configure(self, config: dict):
        super().configure(config)
        self.api_key = self.config.get("api_key") or os.environ.get("OPENAI_API_KEY", "")
        self.base_url = self.config.get("base_url", self.base_url).rstrip("/")
        self.model = self.config.get("model", self.model)

    def chat(self, messages: List[Dict[str, str]]) -> str:
        """调用 OpenAI 兼容的 /chat/completions 接口"""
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
        return "openai"

    def get_models(self) -> List[str]:
        return ["gpt-4o", "gpt-4o-mini", "gpt-3.5-turbo", self.model]

    def is_available(self) -> bool:
        """有 API Key 即可用"""
        return bool(self.api_key)
