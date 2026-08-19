"""
Open Office Agent 插件开发 SDK - 插件基类
参考交付文档 v2.0 第三部分 3.1
开发者引用此包来开发插件：
    from sdk.plugin_base import ToolPlugin
    from sdk.plugin_base import LLMAdapterPlugin
"""

from abc import ABC, abstractmethod
from typing import Dict, List, Any, Optional


class BasePlugin(ABC):
    """所有插件的基类"""

    @abstractmethod
    def get_type(self) -> str:
        """插件类型"""
        pass

    @abstractmethod
    def get_name(self) -> str:
        """插件名称"""
        pass

    @abstractmethod
    def get_version(self) -> str:
        """插件版本"""
        pass

    def get_author(self) -> str:
        """插件作者"""
        return "unknown"

    def configure(self, config: dict):
        """配置注入（由 PluginManager 调用，用户配置覆盖默认配置）
        保存到 self.config，所有插件子类可直接使用"""
        self.config = config or {}

    def on_load(self):
        """加载钩子"""
        pass

    def on_unload(self):
        """卸载钩子（可逆副作用：清理注册的事件、工具、UI 元素）"""
        pass


class LLMAdapterPlugin(BasePlugin):
    """LLM 适配器插件基类"""

    def get_type(self) -> str:
        return "llm_adapter"

    @abstractmethod
    def chat(self, messages: List[Dict]) -> str:
        """
        调用 LLM
        messages: [{"role": "system/user/assistant", "content": "..."}]
        """
        pass

    def get_available_models(self) -> List[str]:
        """可用模型列表（用于 UI 展示）"""
        return []

    def get_current_model(self) -> str:
        """当前模型名称"""
        return self.get_model_name()

    def get_model_name(self) -> str:
        """当前模型名称（兼容旧接口）"""
        return self.__class__.__name__


class ToolPlugin(BasePlugin):
    """工具插件基类"""

    def get_type(self) -> str:
        return "tool"

    @abstractmethod
    def get_description(self) -> str:
        """工具描述（出现在 Agent 系统提示词中）"""
        pass

    def get_parameters_schema(self) -> dict:
        """参数 schema（用于 LLM 理解如何调用）"""
        return {
            "type": "object",
            "properties": {},
            "required": [],
        }

    @abstractmethod
    def execute(self, page, **kwargs) -> dict:
        """执行工具"""
        return {"success": True, "message": "执行成功"}


class SkillPlugin(BasePlugin):
    """技能包插件基类"""

    def get_type(self) -> str:
        return "skill"

    @abstractmethod
    def get_description(self) -> str:
        """技能描述"""
        pass

    @abstractmethod
    def get_steps(self) -> List[Dict]:
        """获取执行步骤"""
        pass

    def execute(self, page, agent_engine) -> dict:
        """执行技能"""
        for step in self.get_steps():
            result = agent_engine.execute_step(page, step)
            if not result.get("success"):
                return {"success": False, "error": result.get("error")}
        return {"success": True, "message": "技能执行完成"}


class UIExtensionPlugin(BasePlugin):
    """UI 扩展插件基类"""

    def get_type(self) -> str:
        return "ui_extension"

    @abstractmethod
    def get_ui_component(self):
        """返回 UI 组件"""
        pass

    @abstractmethod
    def get_location(self) -> str:
        """UI 位置: toolbar/sidebar/panel/statusbar"""
        pass


# 装饰器：简化插件注册
def plugin(name: str, version: str = "1.0.0", type: str = "tool"):
    """插件注册装饰器"""

    def decorator(cls):
        cls._plugin_name = name
        cls._plugin_version = version
        cls._plugin_type = type
        return cls

    return decorator
