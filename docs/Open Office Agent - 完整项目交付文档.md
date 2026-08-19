Open Office Agent - 完整项目交付文档
版本: v2.0
目标: 生成完整的 Open Office Agent 项目代码，包含插件系统、浏览器引擎、Agent 引擎、多 LLM 适配器
交付方式: 直接喂给 DeepSeek API / DeepSeek Harness / 任何编程 AI
预计生成时间: 5-10 分钟（含所有文件）

📦 第一部分：项目需求概述
1.1 项目名称
Open Office Agent - 基于 PyQt6 的插件化 AI 浏览器

1.2 技术栈
组件	版本
Python	3.10+
PyQt6	6.5.0+
PyQt6-WebEngine	6.5.0+
本地 LLM	Ollama + Qwen2.5:1.5b
云端 LLM	OpenAI / DeepSeek / Claude API
1.3 核心架构
浏览器壳: PyQt6 + QWebEngineView

插件系统: 动态加载，热插拔，依赖解析

Agent 引擎: "观察-思考-行动"循环

LLM 适配器: 统一接口，支持本地 + 云端切换

📁 第二部分：完整文件清单
需要生成以下文件，每个文件必须完整可运行：

核心包 (core/)
text
core/
├── __init__.py              # 包初始化
├── plugin_manager.py        # 插件管理器（完整版）
├── browser_engine.py        # 浏览器引擎
├── agent_engine.py          # Agent 引擎
└── session_manager.py       # 会话管理
SDK (sdk/)
text
sdk/
├── __init__.py              # 导出插件基类
└── plugin_base.py           # 插件基类（完整版）
LLM 适配器插件 (plugins/llm/llm_adapter/)
text
plugins/llm/llm_adapter/
├── plugin.json              # 插件清单
├── main.py                  # 插件主文件
└── providers/
    ├── __init__.py
    ├── base.py              # Provider 基类
    ├── ollama.py            # 本地 Ollama
    ├── openai.py            # OpenAI API
    ├── deepseek.py          # DeepSeek API
    └── claude.py            # Claude API
基础工具插件 (plugins/tools/)
text
plugins/tools/
├── click_tool/
│   ├── plugin.json
│   └── main.py
├── fill_tool/
│   ├── plugin.json
│   └── main.py
└── navigate_tool/
    ├── plugin.json
    └── main.py
UI (ui/)
text
ui/
├── __init__.py
├── main_window.py           # 主窗口
├── address_bar.py           # 地址栏
├── llm_selector.py          # LLM 切换
├── agent_panel.py           # Agent 对话面板
└── market_window.py         # 插件市场
入口与配置
text
main.py                      # 程序入口
config.json                  # 配置文件
requirements.txt             # 依赖清单
📝 第三部分：每个文件的完整代码规范
3.1 sdk/plugin_base.py
要求：包含以下类

BasePlugin - 所有插件基类

LLMAdapterPlugin - LLM 适配器基类

ToolPlugin - 工具插件基类

SkillPlugin - 技能包基类

UIExtensionPlugin - UI 扩展基类

@plugin - 注册装饰器

接口定义：

python
class BasePlugin(ABC):
    @abstractmethod
    def get_type(self) -> str: pass
    @abstractmethod
    def get_name(self) -> str: pass
    @abstractmethod
    def get_version(self) -> str: pass
    def configure(self, config: dict): pass
    def on_load(self): pass
    def on_unload(self): pass

class LLMAdapterPlugin(BasePlugin):
    @abstractmethod
    def chat(self, messages: List[Dict]) -> str: pass
    def get_available_models(self) -> List[str]: pass
    def get_current_model(self) -> str: pass
3.2 core/plugin_manager.py
要求：

自动扫描 plugins/ 目录，读取 plugin.json

动态加载插件（importlib.util）

依赖解析（先加载依赖）

配置管理（用户配置覆盖默认配置）

热加载/卸载（可逆副作用）

事件钩子系统

插件市场安装/卸载 API

关键类：

python
class PluginManager:
    def __init__(self, plugins_dir: str = "./plugins", config_dir: str = "./config")
    def load_plugin(self, plugin_name: str) -> Optional[Any]
    def unload_plugin(self, plugin_name: str)
    def get_plugin(self, plugin_name: str) -> Optional[Any]
    def get_plugins_by_type(self, plugin_type: str) -> List[Any]
    def get_all_plugins(self) -> List[Dict]
    def install_plugin(self, plugin_id: str, version: str = "latest") -> bool
    def uninstall_plugin(self, plugin_name: str) -> bool
    def register_hook(self, hook_type: str, callback: Callable)
    def trigger_hooks(self, hook_type: str, *args, **kwargs)
3.3 core/browser_engine.py
要求：

封装 QWebEngineView

支持多标签页独立会话

提供页面操作统一接口

execute_js 使用 QEventLoop 处理异步

关键方法：

python
class BrowserEngine(QWebEngineView):
    def __init__(self, parent=None, profile=None, session_id: str = "default")
    def navigate(self, url: str)
    def execute_js(self, js_code: str, callback: Optional[Callable] = None) -> Any
    def wait_for_load(self, timeout_ms: int = 30000)
    def get_page_text(self) -> str
    def get_interactive_elements(self) -> list
    def get_dom_snapshot(self) -> Dict
    def click(self, selector: str)
    def fill(self, selector: str, value: str)
    def scroll_to(self, selector: str)
    def screenshot(self, path: str = None) -> bytes
3.4 core/agent_engine.py
要求：

"观察-思考-行动"循环

LLM 和工具全部来自插件

支持多轮对话

容错响应解析（4 层降级）

停止功能

步骤回调

关键方法：

python
class AgentEngine:
    def __init__(self, plugin_manager: PluginManager)
    def run(self, page: BrowserEngine, user_goal: str, on_step: Optional[Callable] = None) -> str
    def stop(self)
    def switch_llm(self, plugin_name: str) -> bool
    def get_available_llms(self) -> List[str]
    def execute_step(self, page: BrowserEngine, step: dict) -> dict
响应解析容错顺序：

提取 markdown 围栏内的 JSON

尝试解析整个响应为 JSON

用正则提取 {...} 花括号内容

用正则提取 action、selector、value

3.5 core/session_manager.py
要求：

管理多标签页独立 Profile

持久化 Cookies / LocalStorage

会话列表/创建/删除

python
class SessionManager:
    def __init__(self, profiles_dir: str = "./profiles")
    def create_profile(self, session_id: str) -> QWebEngineProfile
    def get_profile(self, session_id: str) -> Optional[QWebEngineProfile]
    def list_sessions(self) -> List[str]
    def delete_session(self, session_id: str)
3.6 plugins/llm/llm_adapter/providers/*.py
每个 Provider 必须实现：

python
class ProviderBase(ABC):
    @abstractmethod
    def chat(self, messages: List[Dict[str, str]]) -> str
    @abstractmethod
    def get_name(self) -> str
    @abstractmethod
    def get_models(self) -> List[str]
    @abstractmethod
    def is_available(self) -> bool
    def configure(self, config: dict)
具体实现：

Provider	文件	API 地址	说明
Ollama	ollama.py	http://localhost:11434/api/chat	本地，免费
OpenAI	openai.py	https://api.openai.com/v1	云端，需要 Key
DeepSeek	deepseek.py	https://api.deepseek.com/v1	云端，需要 Key
Claude	claude.py	https://api.anthropic.com/v1	云端，需要 Key
3.7 ui/main_window.py
要求：

主窗口包含：菜单栏、工具栏、标签栏、网页区域、Agent 面板、状态栏

地址栏 + 导航按钮（后退/前进/刷新/首页）

标签页管理（新建/关闭/切换）

LLM 切换下拉菜单

Agent 对话面板（输入框 + 发送/停止按钮 + 历史显示）

状态栏显示当前状态

3.8 main.py
要求：

初始化应用目录 ~/.openofficeagent

加载 config.json

初始化 PluginManager

初始化 AgentEngine

创建 MainWindow

显示窗口

日志记录

📋 第四部分：配置与依赖
4.1 config.json
json
{
    "app": {
        "name": "Open Office Agent",
        "version": "1.0.0"
    },
    "llm": {
        "default": "llm_adapter",
        "providers": {
            "ollama": {
                "base_url": "http://localhost:11434/api/chat",
                "model": "qwen2.5:1.5b"
            },
            "openai": {
                "api_key": "",
                "model": "gpt-4o-mini"
            },
            "deepseek": {
                "api_key": "",
                "model": "deepseek-chat"
            }
        }
    },
    "browser": {
        "profile_dir": "./profiles",
        "download_dir": "./downloads"
    },
    "agent": {
        "max_steps": 30,
        "default_timeout": 30000
    }
}
4.2 requirements.txt
text
PyQt6>=6.5.0
PyQt6-WebEngine>=6.5.0
requests>=2.31.0
loguru>=0.7.0
openai>=1.0.0
anthropic>=0.18.0
packaging>=23.0
🎯 第五部分：交付指令
直接复制以下内容发给 DeepSeek API / Harness：
text
请根据以下要求生成完整的 Open Office Agent 项目代码：

## 项目概述
基于 PyQt6 的插件化 AI 浏览器，核心架构是"浏览器壳 + 插件管理器 + Agent 引擎"。

## 技术栈
- Python 3.10+
- PyQt6 6.5.0+
- PyQt6-WebEngine 6.5.0+
- 本地 LLM: Ollama + Qwen2.5:1.5b
- 云端 LLM: OpenAI / DeepSeek / Claude API

## 必须生成的文件清单（完整内容）
1. sdk/plugin_base.py - 插件基类（完整）
2. core/plugin_manager.py - 插件管理器（完整）
3. core/browser_engine.py - 浏览器引擎（完整）
4. core/agent_engine.py - Agent 引擎（完整）
5. core/session_manager.py - 会话管理（完整）
6. core/__init__.py - 包初始化
7. sdk/__init__.py - SDK 导出
8. plugins/llm/llm_adapter/plugin.json
9. plugins/llm/llm_adapter/main.py
10. plugins/llm/llm_adapter/providers/__init__.py
11. plugins/llm/llm_adapter/providers/base.py
12. plugins/llm/llm_adapter/providers/ollama.py
13. plugins/llm/llm_adapter/providers/openai.py
14. plugins/llm/llm_adapter/providers/deepseek.py
15. plugins/llm/llm_adapter/providers/claude.py
16. plugins/tools/click_tool/plugin.json
17. plugins/tools/click_tool/main.py
18. plugins/tools/fill_tool/plugin.json
19. plugins/tools/fill_tool/main.py
20. plugins/tools/navigate_tool/plugin.json
21. plugins/tools/navigate_tool/main.py
22. ui/__init__.py
23. ui/main_window.py
24. ui/address_bar.py
25. ui/llm_selector.py
26. ui/agent_panel.py
27. ui/market_window.py
28. main.py
29. config.json
30. requirements.txt

## 代码要求
1. 所有代码必须是完整可运行的
2. 包含完整的 docstring 和类型注解
3. 使用 loguru 记录日志
4. 包含错误处理
5. 遵循 PEP 8 规范
6. Agent 响应解析需要 4 层容错（markdown 围栏 → 整体 JSON → 花括号提取 → 正则提取）
7. browser_engine.py 的 execute_js 必须使用 QEventLoop 处理异步

## 特别注意
- 插件系统支持热加载/卸载（可逆副作用）
- Agent 引擎的 LLM 和工具全部来自插件
- 所有文件必须符合文档中定义的接口

请生成以上所有文件的完整代码，确保每个文件都包含完整的实现。
🚀 如何使用这份文档
复制第三部分的"交付指令"

粘贴到 DeepSeek Chat / Harness / API

等待生成完成（约 5-10 分钟）

将生成的代码按文件路径保存到项目目录

运行 pip install -r requirements.txt

运行 python main.py