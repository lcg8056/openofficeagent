"""
Provider 基类 - 所有 LLM Provider 的统一接口
参考交付文档 v2.0 第三部分 3.6
"""

from abc import ABC, abstractmethod
from typing import Dict, List


class ProviderBase(ABC):
    """LLM Provider 基类"""

    #: Provider 名称（ollama / openai / deepseek / claude）
    name: str = "base"

    def __init__(self):
        self.config: dict = {}

    def configure(self, config: dict):
        """注入配置"""
        self.config = config or {}

    @abstractmethod
    def chat(self, messages: List[Dict[str, str]]) -> str:
        """发送对话消息，返回回复文本"""
        pass

    @abstractmethod
    def get_name(self) -> str:
        """Provider 名称"""
        pass

    @abstractmethod
    def get_models(self) -> List[str]:
        """可用模型列表"""
        pass

    def get_model(self) -> str:
        """当前模型"""
        return self.config.get("model", "default")

    @abstractmethod
    def is_available(self) -> bool:
        """是否可用（本地检查服务、云端检查 Key 等）"""
        pass
