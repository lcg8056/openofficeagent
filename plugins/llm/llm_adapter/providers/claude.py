"""
Claude Provider - 云端 LLM（需要 API Key）
Anthropic Messages API（/v1/messages）
参考交付文档 v2.0 第三部分 3.6
"""

import os
from typing import Dict, List

import requests

from providers.base import ProviderBase


class ClaudeProvider(ProviderBase):
    """Claude Provider"""

    name = "claude"

    def __init__(self):
        super().__init__()
        self.api_key = ""
        self.base_url = "https://api.anthropic.com/v1"
        self.model = "claude-3-5-sonnet-20241022"

    def configure(self, config: dict):
        super().configure(config)
        self.api_key = self.config.get("api_key") or os.environ.get("ANTHROPIC_API_KEY", "")
        self.base_url = self.config.get("base_url", self.base_url).rstrip("/")
        self.model = self.config.get("model", self.model)

    def chat(self, messages: List[Dict[str, str]]) -> str:
        """
        调用 Anthropic Messages API
        Anthropic 没有 system 角色消息，需要单独提取 system prompt
        """
        system_parts = [m["content"] for m in messages if m["role"] == "system"]
        user_messages = [m for m in messages if m["role"] != "system"]

        headers = {
            "x-api-key": self.api_key,
            "anthropic-version": "2023-06-01",
            "content-type": "application/json",
        }
        payload: Dict = {
            "model": self.model,
            "max_tokens": 4096,
            "messages": user_messages,
        }
        if system_parts:
            payload["system"] = "\n\n".join(system_parts)

        response = requests.post(
            f"{self.base_url}/messages",
            headers=headers,
            json=payload,
            timeout=120,
        )
        response.raise_for_status()
        data = response.json()
        return "".join(
            block.get("text", "")
            for block in data.get("content", [])
            if block.get("type") == "text"
        )

    def get_name(self) -> str:
        return "claude"

    def get_models(self) -> List[str]:
        return ["claude-3-5-sonnet-20241022", "claude-3-5-haiku-20241022", self.model]

    def is_available(self) -> bool:
        """有 API Key 即可用"""
        return bool(self.api_key)
