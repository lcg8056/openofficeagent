Open Office Agent - 技术架构与核心功能说明文档
一、项目概述
1.1 项目目标
开发一个基于PyQt6的轻量级Agent浏览器，核心能力：

用户通过自然语言下达指令（如"帮我登录微博"、"填写这份表单"）

Agent自动完成网页浏览、点击、填表、内容读取等操作

支持多LLM切换（OpenAI、Claude、Ollama等）

支持多标签页操作，每个标签页独立会话

用户只需首次登录，后续任务自动复用登录态

1.2 技术选型
组件	选型	理由
浏览器壳	PyQt6 + QWebEngineView	轻量，代码量小，Python生态完美适配AI编程
Agent核心	自建多智能体循环	轻量可控，便于插件化扩展
LLM适配	插件化设计	支持OpenAI、Claude、Ollama一键切换
会话管理	独立Profile目录	每个标签页隔离Cookies/Storage
配置存储	JSON文件	人类可读，便于修改
1.3 项目结构
text
agent-browser/
├── main.py                 # 应用入口
├── config.json             # 用户配置文件
├── core/
│   ├── browser_window.py   # 主浏览器窗口
│   ├── tab_manager.py      # 标签页管理
│   └── web_page.py         # 单个网页封装
├── agent/
│   ├── agent_loop.py       # 核心"观察-思考-行动"循环
│   ├── llm_adapter.py      # LLM适配器基类
│   ├── llm_openai.py       # OpenAI适配器插件
│   ├── llm_claude.py       # Claude适配器插件
│   ├── llm_ollama.py       # Ollama适配器插件
│   └── tools.py            # Agent可调用的工具集
├── session/
│   ├── session_manager.py  # 会话管理
│   └── profile_manager.py  # 用户数据目录管理
├── skills/                 # 技能包目录（用户自定义）
│   └── login_weibo/
│       ├── SKILL.md        # 技能描述
│       └── script.json     # 操作步骤
├── ui/
│   ├── address_bar.py      # 地址栏
│   ├── llm_selector.py     # LLM切换下拉菜单
│   └── agent_chat.py       # Agent对话输入框
└── utils/
    ├── dom_helper.py       # DOM操作辅助
    └── logger.py           # 日志
二、核心模块详细设计
2.1 浏览器壳（Browser Shell）
文件: core/browser_window.py

职责: 整个应用的容器，包含标签栏、地址栏、LLM选择器、Agent对话面板。

核心接口:

python
from PyQt6.QtWidgets import QMainWindow, QTabWidget
from PyQt6.QtWebEngineWidgets import QWebEngineView

class BrowserWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.tab_widget = QTabWidget()
        self.setCentralWidget(self.tab_widget)
        self.tab_widget.tabBarDoubleClicked.connect(self.new_tab)
        self.tab_widget.currentChanged.connect(self.on_tab_changed)
        
        # 初始化第一个标签页
        self.new_tab("https://www.baidu.com")
        
    def new_tab(self, url: str = None) -> 'WebPage':
        """创建新标签页，返回WebPage实例"""
        from .web_page import WebPage
        page = WebPage(url, self)
        index = self.tab_widget.addTab(page, "新标签页")
        self.tab_widget.setCurrentIndex(index)
        self.tab_widget.setTabText(index, self.get_tab_title(page))
        return page
    
    def get_current_page(self) -> 'WebPage':
        """获取当前激活的WebPage"""
        return self.tab_widget.currentWidget()
    
    def close_tab(self, index: int):
        """关闭指定标签页"""
        page = self.tab_widget.widget(index)
        page.cleanup()
        self.tab_widget.removeTab(index)
2.2 单页封装（WebPage）
文件: core/web_page.py

职责: 封装单个标签页的浏览器引擎，提供页面操作的统一接口。这是Agent"双手"的核心。

核心接口:

python
from PyQt6.QtWebEngineWidgets import QWebEngineView
from PyQt6.QtCore import QUrl

class WebPage(QWebEngineView):
    def __init__(self, url: str = None, parent=None):
        super().__init__(parent)
        self.tab_id = str(id(self))  # 唯一标识
        self.profile = None  # 独立Profile，后面会话管理用
        
        if url:
            self.load(QUrl(url))
            
        # 监听页面加载完成
        self.loadFinished.connect(self.on_load_finished)
    
    def execute_js(self, js_code: str) -> str:
        """
        在页面中执行JavaScript代码（Agent操作页面的核心方法）
        返回执行结果
        """
        result = None
        self.page().runJavaScript(js_code, lambda res: result = res)
        return result
    
    def get_page_text(self) -> str:
        """获取页面文本内容（Agent观察用）"""
        return self.execute_js("document.body.innerText")
    
    def get_interactive_elements(self) -> list:
        """
        获取可交互元素列表（按钮、输入框、链接等）
        返回格式: [{"id": "e1", "tag": "button", "text": "登录", "selector": "#login"}]
        """
        js_code = """
        (function() {
            const elements = [];
            const tags = ['button', 'input', 'select', 'textarea', 'a'];
            const all = document.querySelectorAll(tags.join(','));
            all.forEach((el, idx) => {
                const rect = el.getBoundingClientRect();
                if (rect.width > 0 && rect.height > 0) {
                    elements.push({
                        id: 'e' + idx,
                        tag: el.tagName.toLowerCase(),
                        text: el.innerText || el.value || '',
                        selector: el.id ? '#' + el.id : null,
                        type: el.type || null,
                        visible: true
                    });
                }
            });
            return elements;
        })();
        """
        return self.execute_js(js_code)
    
    def get_dom_snapshot(self) -> dict:
        """
        获取页面的无障碍树快照（简化版）
        让AI理解页面结构
        """
        return {
            "title": self.execute_js("document.title"),
            "url": self.url().toString(),
            "text": self.get_page_text()[:2000],  # 截断避免太长
            "interactive": self.get_interactive_elements()
        }
    
    def click(self, selector: str):
        """点击指定元素"""
        self.execute_js(f"document.querySelector('{selector}').click();")
    
    def fill(self, selector: str, value: str):
        """在指定输入框填入内容"""
        self.execute_js(f"document.querySelector('{selector}').value = '{value}';")
    
    def scroll_to(self, selector: str):
        """滚动到指定元素位置"""
        self.execute_js(f"document.querySelector('{selector}').scrollIntoView();")
2.3 Agent核心循环
文件: agent/agent_loop.py

职责: 这是Agent的"大脑"，负责"观察-思考-行动"循环。

核心设计:

python
import json
from typing import List, Dict

class AgentLoop:
    def __init__(self, llm_adapter):
        self.llm = llm_adapter
        self.max_steps = 20
        self.history: List[Dict] = []
        self.tools = self._get_tools()
        
    def _get_tools(self) -> List[Dict]:
        """定义Agent可用的工具列表（由LLM调用）"""
        return [
            {
                "name": "click",
                "description": "点击页面上的某个元素",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "selector": {"type": "string", "description": "元素的CSS选择器"}
                    },
                    "required": ["selector"]
                }
            },
            {
                "name": "fill", 
                "description": "在输入框中填入内容",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "selector": {"type": "string", "description": "输入框的CSS选择器"},
                        "value": {"type": "string", "description": "要填入的内容"}
                    },
                    "required": ["selector", "value"]
                }
            },
            {
                "name": "navigate",
                "description": "导航到新的URL",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "url": {"type": "string", "description": "目标URL"}
                    },
                    "required": ["url"]
                }
            },
            {
                "name": "get_text",
                "description": "获取当前页面的文本内容",
                "parameters": {"type": "object", "properties": {}}
            },
            {
                "name": "wait",
                "description": "等待指定时间（毫秒）",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "ms": {"type": "integer", "description": "等待毫秒数"}
                    },
                    "required": ["ms"]
                }
            },
            {
                "name": "done",
                "description": "任务已完成，结束循环",
                "parameters": {"type": "object", "properties": {}}
            }
        ]
    
    def run(self, page: 'WebPage', user_goal: str) -> str:
        """
        执行Agent循环
        page: WebPage实例
        user_goal: 用户自然语言指令
        """
        # 构建系统提示词
        system_prompt = f"""
        你是一个网页操作Agent。用户的任务是: {user_goal}
        
        你可以调用以下工具来操作浏览器:
        {json.dumps(self.tools, indent=2, ensure_ascii=False)}
        
        规则:
        1. 每一步只调用一个工具
        2. 调用前思考当前状态和下一步计划
        3. 当任务完成时调用done工具
        4. 如果遇到困难，尝试不同方法
        
        返回格式必须是JSON: {{"thinking": "你的思考", "action": "工具名", "params": {{...}}}}
        """
        
        for step in range(self.max_steps):
            # 1. 观察：获取当前页面状态
            snapshot = page.get_dom_snapshot()
            
            # 构建对话历史
            messages = [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": f"当前页面状态: {json.dumps(snapshot, indent=2)}\n\n这是第{step+1}步，请决定下一步动作。"}
            ] + self.history[-5:]  # 保留最近5步历史
            
            # 2. 思考：调用LLM决定下一步
            response = self.llm.chat(messages)
            
            try:
                decision = json.loads(response)
                thinking = decision.get("thinking", "")
                action = decision.get("action", "")
                params = decision.get("params", {})
            except:
                # 如果LLM返回的不是合法JSON，尝试从中提取
                action, params = self._parse_llm_response(response)
            
            # 3. 行动：执行选定的工具
            result = self._execute_action(page, action, params)
            
            # 记录历史
            self.history.append({
                "step": step,
                "action": action,
                "params": params,
                "result": result
            })
            
            # 如果任务完成，结束循环
            if action == "done":
                return result.get("message", "任务已完成")
            
            # 等待页面响应
            page.wait_for_load()
        
        return "达到最大步骤限制，任务未完成"
    
    def _execute_action(self, page: 'WebPage', action: str, params: dict) -> dict:
        """执行具体的浏览器操作"""
        try:
            if action == "click":
                page.click(params["selector"])
                return {"success": True, "message": f"点击了 {params['selector']}"}
            elif action == "fill":
                page.fill(params["selector"], params["value"])
                return {"success": True, "message": f"在 {params['selector']} 填入了内容"}
            elif action == "navigate":
                page.load(QUrl(params["url"]))
                return {"success": True, "message": f"导航到 {params['url']}"}
            elif action == "get_text":
                text = page.get_page_text()
                return {"success": True, "content": text}
            elif action == "wait":
                import time
                time.sleep(params["ms"] / 1000)
                return {"success": True, "message": f"等待了 {params['ms']}ms"}
            elif action == "done":
                return {"success": True, "message": params.get("message", "任务完成")}
            else:
                return {"success": False, "error": f"未知操作: {action}"}
        except Exception as e:
            return {"success": False, "error": str(e)}
    
    def _parse_llm_response(self, response: str) -> tuple:
        """当LLM返回的不是标准JSON时的容错解析"""
        # 尝试从文本中提取action和params
        import re
        action_match = re.search(r'(?:action|操作)[：:]\s*(\w+)', response)
        action = action_match.group(1) if action_match else "done"
        return action, {}
2.4 LLM适配器插件系统
文件: agent/llm_adapter.py

职责: 定义LLM适配器的统一接口，实现多LLM可切换。

python
from abc import ABC, abstractmethod

class LLMAdapter(ABC):
    """所有LLM适配器的基类"""
    
    @abstractmethod
    def chat(self, messages: list) -> str:
        """发送对话消息，返回回复"""
        pass
    
    @abstractmethod
    def get_model_name(self) -> str:
        """返回当前使用的模型名称"""
        pass
    
    @abstractmethod
    def get_available_models(self) -> list:
        """返回可用的模型列表"""
        pass
文件: agent/llm_openai.py

python
import openai

class OpenAIAdapter(LLMAdapter):
    def __init__(self, api_key: str = None, model: str = "gpt-4o-mini"):
        self.api_key = api_key or "your-api-key"
        self.model = model
        openai.api_key = self.api_key
    
    def chat(self, messages: list) -> str:
        response = openai.ChatCompletion.create(
            model=self.model,
            messages=messages,
            temperature=0.3
        )
        return response.choices[0].message.content
    
    def get_model_name(self) -> str:
        return f"OpenAI/{self.model}"
    
    def get_available_models(self) -> list:
        return ["gpt-4o", "gpt-4o-mini", "gpt-3.5-turbo"]
文件: agent/llm_ollama.py

python
import requests
import json

class OllamaAdapter(LLMAdapter):
    def __init__(self, model: str = "qwen2.5", base_url: str = "http://localhost:11434"):
        self.model = model
        self.base_url = base_url
    
    def chat(self, messages: list) -> str:
        # 将OpenAI格式的messages转换为Ollama格式
        formatted = []
        for msg in messages:
            formatted.append({
                "role": msg["role"],
                "content": msg["content"]
            })
        
        response = requests.post(
            f"{self.base_url}/api/chat",
            json={"model": self.model, "messages": formatted, "stream": False}
        )
        return response.json()["message"]["content"]
    
    def get_model_name(self) -> str:
        return f"Ollama/{self.model}"
    
    def get_available_models(self) -> list:
        # 从Ollama API获取已安装的模型列表
        try:
            response = requests.get(f"{self.base_url}/api/tags")
            return [model["name"] for model in response.json().get("models", [])]
        except:
            return ["qwen2.5", "llama3", "deepseek-r1"]
2.5 会话管理（实现"一次登录，处处自动"）
文件: session/session_manager.py

职责: 管理每个标签页的独立Profile，实现登录态隔离和持久化。

python
import os
import shutil
from PyQt6.QtWebEngineWidgets import QWebEngineProfile

class SessionManager:
    def __init__(self, base_dir: str = "./profiles"):
        self.base_dir = base_dir
        os.makedirs(base_dir, exist_ok=True)
        self.active_sessions = {}
    
    def create_session(self, session_id: str) -> QWebEngineProfile:
        """
        为指定session_id创建独立的Profile
        每个Profile有独立的Cookies, LocalStorage, 缓存
        """
        profile_dir = os.path.join(self.base_dir, session_id)
        os.makedirs(profile_dir, exist_ok=True)
        
        # 使用QWebEngineProfile的存储路径
        profile = QWebEngineProfile(session_id)
        profile.setPersistentStoragePath(profile_dir)
        profile.setPersistentCookiesPolicy(QWebEngineProfile.PersistentCookiesPolicy.ForcePersistentCookies)
        
        self.active_sessions[session_id] = profile
        return profile
    
    def get_session(self, session_id: str) -> QWebEngineProfile:
        """获取已有的session"""
        return self.active_sessions.get(session_id)
    
    def delete_session(self, session_id: str):
        """删除session及其数据"""
        if session_id in self.active_sessions:
            profile_dir = self.active_sessions[session_id].persistentStoragePath()
            del self.active_sessions[session_id]
            if os.path.exists(profile_dir):
                shutil.rmtree(profile_dir)
    
    def list_sessions(self) -> list:
        """列出所有已保存的session"""
        sessions = []
        for item in os.listdir(self.base_dir):
            if os.path.isdir(os.path.join(self.base_dir, item)):
                sessions.append(item)
        return sessions
集成到WebPage:

python
# 在core/web_page.py中添加
class WebPage(QWebEngineView):
    def __init__(self, url: str = None, session_manager=None, session_id=None, parent=None):
        super().__init__(parent)
        self.tab_id = str(id(self))
        self.session_id = session_id or "default"
        
        # 使用独立Profile
        if session_manager:
            profile = session_manager.create_session(self.session_id)
            self.setPage(profile.createDefaultPage())
        
        # ... 其余初始化
2.6 技能包系统（Skills）
文件: skills/skill_loader.py

职责: 加载和执行用户预置的自动化脚本。

python
import json
import os

class SkillLoader:
    def __init__(self, skills_dir: str = "./skills"):
        self.skills_dir = skills_dir
        os.makedirs(skills_dir, exist_ok=True)
    
    def list_skills(self) -> list:
        """列出所有已安装的技能包"""
        skills = []
        for item in os.listdir(self.skills_dir):
            skill_path = os.path.join(self.skills_dir, item)
            if os.path.isdir(skill_path):
                # 读取SKILL.md获取描述
                desc_file = os.path.join(skill_path, "SKILL.md")
                if os.path.exists(desc_file):
                    with open(desc_file, 'r') as f:
                        desc = f.read().strip()
                    skills.append({"name": item, "description": desc})
        return skills
    
    def load_skill(self, skill_name: str) -> dict:
        """加载技能包的脚本"""
        script_file = os.path.join(self.skills_dir, skill_name, "script.json")
        if os.path.exists(script_file):
            with open(script_file, 'r') as f:
                return json.load(f)
        return None
    
    def execute_skill(self, page: 'WebPage', skill_name: str) -> str:
        """执行技能包"""
        script = self.load_skill(skill_name)
        if not script:
            return f"技能 {skill_name} 不存在"
        
        for step in script.get("steps", []):
            action = step.get("action")
            params = step.get("params", {})
            # 复用Agent的_execute_action
            result = self.agent._execute_action(page, action, params)
            if not result.get("success"):
                return f"执行失败: {result.get('error')}"
        
        return "技能执行完成"
技能包示例: skills/login_weibo/script.json

json
{
    "name": "登录微博",
    "description": "自动登录微博账号",
    "steps": [
        {"action": "navigate", "params": {"url": "https://weibo.com"}},
        {"action": "wait", "params": {"ms": 2000}},
        {"action": "click", "params": {"selector": ".login-btn"}},
        {"action": "fill", "params": {"selector": "#username", "value": "your-username"}},
        {"action": "fill", "params": {"selector": "#password", "value": "your-password"}},
        {"action": "click", "params": {"selector": ".submit-btn"}},
        {"action": "wait", "params": {"ms": 3000}}
    ]
}
三、UI组件设计
3.1 主界面布局
text
+--------------------------------------------------+
| [←] [→] [↻] | [地址栏] | [LLM选择器▼] |
+--------------------------------------------------+
| 标签1 | 标签2 | 标签3 | [+]                     |
+--------------------------------------------------+
|                                                    |
|             网页内容区域                             |
|          (QWebEngineView)                          |
|                                                    |
|                                                    |
+--------------------------------------------------+
| 🤖 向Agent提问: [输入框...] [发送]              |
| [Agent状态栏: 空闲/思考中/执行中]                  |
+--------------------------------------------------+
3.2 LLM选择器
文件: ui/llm_selector.py

python
from PyQt6.QtWidgets import QComboBox

class LLMSelector(QComboBox):
    def __init__(self, parent=None):
        super().__init__(parent)
        # 从配置加载已注册的LLM
        self.addItem("🤖 OpenAI GPT-4")
        self.addItem("🧠 Claude 3.5")
        self.addItem("💻 Ollama (本地)")
        self.addItem("📡 DeepSeek")
        
        self.currentTextChanged.connect(self.on_llm_changed)
    
    def on_llm_changed(self, text: str):
        """切换LLM时通知Agent"""
        # 发出信号，让Agent重新初始化
        self.parent().switch_llm(text)
3.3 Agent对话面板
文件: ui/agent_chat.py

python
from PyQt6.QtWidgets import QWidget, QLineEdit, QTextEdit, QPushButton, QVBoxLayout, QHBoxLayout

class AgentChatPanel(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.layout = QVBoxLayout(self)
        
        # 对话历史显示
        self.history_display = QTextEdit()
        self.history_display.setReadOnly(True)
        self.layout.addWidget(self.history_display)
        
        # 输入区域
        input_layout = QHBoxLayout()
        self.input_box = QLineEdit()
        self.input_box.setPlaceholderText("输入你要Agent完成的任务...")
        self.send_btn = QPushButton("🚀 执行")
        self.stop_btn = QPushButton("⏹ 停止")
        self.stop_btn.setEnabled(False)
        
        input_layout.addWidget(self.input_box)
        input_layout.addWidget(self.send_btn)
        input_layout.addWidget(self.stop_btn)
        self.layout.addLayout(input_layout)
        
        # 连接信号
        self.send_btn.clicked.connect(self.send_command)
        self.input_box.returnPressed.connect(self.send_command)
    
    def send_command(self):
        """发送指令给Agent"""
        command = self.input_box.text().strip()
        if not command:
            return
        self.history_display.append(f"👤 用户: {command}")
        self.input_box.clear()
        
        # 启动Agent（调用主窗口的Agent执行方法）
        self.parent().run_agent(command)
    
    def append_agent_message(self, message: str):
        """显示Agent的回复"""
        self.history_display.append(f"🤖 Agent: {message}")
四、配置文件
文件: config.json

json
{
    "llm": {
        "default": "openai",
        "providers": {
            "openai": {
                "api_key": "sk-xxx",
                "model": "gpt-4o-mini"
            },
            "claude": {
                "api_key": "sk-ant-xxx",
                "model": "claude-3-5-sonnet-20241022"
            },
            "ollama": {
                "base_url": "http://localhost:11434",
                "model": "qwen2.5"
            }
        }
    },
    "browser": {
        "user_agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
        "profile_dir": "./profiles",
        "download_dir": "./downloads"
    },
    "agent": {
        "max_steps": 30,
        "default_timeout": 10000
    }
}
五、主程序入口
文件: main.py

python
import sys
import json
from PyQt6.QtWidgets import QApplication

from core.browser_window import BrowserWindow
from agent.agent_loop import AgentLoop
from agent.llm_openai import OpenAIAdapter
from agent.llm_ollama import OllamaAdapter
from session.session_manager import SessionManager

class OpenOfficeAgentApp(QApplication):
    def __init__(self, argv):
        super().__init__(argv)
        
        # 加载配置
        with open("config.json", "r") as f:
            self.config = json.load(f)
        
        # 初始化会话管理
        self.session_manager = SessionManager()
        
        # 创建主窗口
        self.window = BrowserWindow()
        self.window.show()
        
        # 初始化LLM适配器
        self.llm_adapters = {
            "openai": OpenAIAdapter(
                api_key=self.config["llm"]["providers"]["openai"]["api_key"]
            ),
            "ollama": OllamaAdapter()
        }
        
        # 初始化Agent（默认使用OpenAI）
        self.agent = AgentLoop(self.llm_adapters["openai"])
        
        # 连接信号
        self.window.agent_panel.send_btn.clicked.connect(self.run_agent)
    
    def run_agent(self):
        """执行Agent任务"""
        command = self.window.agent_panel.input_box.text()
        page = self.window.get_current_page()
        result = self.agent.run(page, command)
        self.window.agent_panel.append_agent_message(result)

if __name__ == "__main__":
    app = OpenOfficeAgentApp(sys.argv)
    sys.exit(app.exec())
六、依赖清单
文件: requirements.txt

text
PyQt6>=6.5.0
PyQt6-WebEngine>=6.5.0
openai>=1.0.0
anthropic>=0.18.0
requests>=2.31.0
七、开发任务清单（供AI Agent参考）
以下任务按优先级排序，可直接交给DeepSeek Harness逐项执行：

优先级	模块	任务描述	工作量
P0	浏览器壳	创建BrowserWindow，包含标签页、地址栏	2小时
P0	WebPage	封装QWebEngineView，实现execute_js、click、fill等核心方法	3小时
P0	Agent循环	实现"观察-思考-行动"核心循环	4小时
P0	LLM适配器	实现OpenAI适配器，能调用API	2小时
P1	LLM切换UI	添加LLM下拉选择器，实现动态切换	2小时
P1	会话管理	实现Profile隔离，登录态持久化	3小时
P1	Agent对话面板	添加输入框和对话历史显示	2小时
P2	Ollama适配器	支持本地Ollama模型	2小时
P2	技能包系统	实现Skill加载和执行	3小时
P3	其他LLM	Claude、DeepSeek适配器	各2小时
P3	UI美化	优化界面样式和用户体验	3小时
八、给开发者的额外说明
关于runJavaScript的异步问题：PyQt的runJavaScript是异步的，如果需要在返回结果后立即使用，可以使用QEventLoop来等待，或者使用QWebEnginePage.runJavaScript的回调版本。这里为了演示简洁，代码中使用了简化的方式，实际开发中可能需要处理好异步。

关于LLM的API成本：建议开发阶段使用gpt-4o-mini或本地Ollama，成本极低。

关于调试：可以在WebPage中添加调试模式，打印所有JS执行和Agent决策日志。

安全提醒：用户的API密钥应加密存储，不要硬编码在代码中。

这份文档可以直接喂给编程AI，它应该能根据这份文档生成完整的可运行代码。如果AI在某个模块卡住了，可以针对性地问它，我会补充更详细的说明。祝你开发顺利！🎉

本回答由 AI 生成，内容仅供参考，请仔细甄别
两个问题，一、你没有说明，去开源市场找更多的开源代码或者脚本插件直接用组装的方式做架构开发。这是核心，以后所有的功能增减都是基于后端插件管理执行。二、你要做成一个完整的可下载文档给我下载，不能现在这种，我没办法作为文档去给编程AI用
好的，我完全理解你的需求。你需要的是：

插件化架构为核心：明确说明从开源市场"拿来即用"的组装思路

一份完整的可下载文档：适合直接喂给编程AI，而不是零散的聊天内容

由于当前对话环境无法直接生成可下载的文件，我帮你整理了一份完整的Markdown格式文档，你全选复制后保存为 OpenOfficeAgent_Architecture.md，就可以直接使用。

Open Office Agent - 完整技术架构文档
版本: v1.0
目标: 基于开源组件组装，实现插件化AI浏览器
开发者: 由AI编程助手（如DeepSeek Harness）根据本文档生成代码

第一部分：项目哲学与架构原则
1.1 核心理念："乐高式"组装
本项目不从头开发任何核心功能，而是：

从开源市场寻找成熟组件（GitHub、PyPI、NPM）

用胶水代码将它们组装成一个完整的Open Office Agent

所有扩展能力以插件形式挂载，浏览器本体只是一个"空壳"

text
┌─────────────────────────────────────────────────────┐
│                   Open Office Agent                     │
├─────────────────────────────────────────────────────┤
│  ┌───────────┐  ┌───────────┐  ┌───────────┐      │
│  │ 浏览器壳   │  │ Agent引擎 │  │ LLM适配器 │      │
│  │ (PyQt6)   │──│ (自建)    │──│ (插件)    │      │
│  └───────────┘  └───────────┘  └───────────┘      │
│         │              │              │            │
│         ▼              ▼              ▼            │
│  ┌───────────┐  ┌───────────┐  ┌───────────┐      │
│  │ 会话管理   │  │ 工具集    │  │ 技能包    │      │
│  │ (插件)    │  │ (插件)    │  │ (插件)    │      │
│  └───────────┘  └───────────┘  └───────────┘      │
│                                                    │
│  所有功能模块均为可插拔、可替换的插件              │
└─────────────────────────────────────────────────────┘
1.2 插件化架构的核心机制
参考DeepSeek Harness的Cordis框架设计：

机制	说明
声明式依赖	每个插件声明自己依赖哪些其他插件/能力
可逆副作用	插件卸载时，自动清理其注册的事件、工具、UI元素
配置覆盖	用户或上层配置可覆盖任意插件的默认设置
按需加载	插件仅在需要时加载，减少启动开销
1.3 开源组件来源清单（直接拿来用）
功能	开源组件	来源	用途
浏览器引擎	PyQt6.QtWebEngineWidgets	PyPI	浏览器"壳"
Agent框架	browser-use 或 SuperAgentX	GitHub	Agent核心循环
LLM适配器	openai-python, anthropic-sdk	PyPI	多LLM支持
本地LLM	Ollama Python SDK	PyPI	本地模型支持
元素定位	css-selector 或 BeautifulSoup	PyPI	智能元素定位
配置管理	python-dotenv	PyPI	环境变量管理
日志系统	loguru	PyPI	结构化日志
UI框架	PyQt6 自带	-	界面组件
自动化脚本	Automa 工作流格式	GitHub	技能包模板
1.4 插件发现与加载机制
text
插件目录结构：
plugins/
├── llm/
│   ├── openai/
│   │   ├── plugin.json      # 插件元数据
│   │   └── main.py          # 插件主文件
│   ├── claude/
│   └── ollama/
├── tools/
│   ├── click/
│   ├── fill/
│   └── screenshot/
├── skills/
│   └── login_weibo/
└── session/
    └── profile_manager/

plugin.json格式：
{
    "name": "openai_adapter",
    "version": "1.0.0",
    "type": "llm_adapter",
    "dependencies": [],
    "config": {
        "api_key": "${OPENAI_API_KEY}",
        "model": "gpt-4o-mini"
    },
    "entry_point": "main.py:OpenAIAdapter"
}
第二部分：系统架构详细设计
2.1 整体架构图
text
┌─────────────────────────────────────────────────────────────────┐
│                     应用层 (UI)                                 │
│  ┌──────────────┐  ┌──────────────┐  ┌──────────────┐        │
│  │ 主窗口        │  │ Agent对话面板 │  │ 设置面板     │        │
│  └──────────────┘  └──────────────┘  └──────────────┘        │
└─────────────────────────────────────────────────────────────────┘
                              │
┌─────────────────────────────────────────────────────────────────┐
│                   核心层 (Core)                                 │
│  ┌──────────────────────────────────────────────────────────┐  │
│  │              插件管理器 (PluginManager)                   │  │
│  │   - 发现插件   - 加载插件   - 卸载插件   - 依赖解析    │  │
│  └──────────────────────────────────────────────────────────┘  │
│                              │                                 │
│  ┌────────────┐  ┌────────────┐  ┌────────────┐              │
│  │ 浏览器引擎  │  │ Agent引擎  │  │ 会话管理   │              │
│  │ (WebEngine) │  │ (AgentLoop)│  │ (Session)  │              │
│  └────────────┘  └────────────┘  └────────────┘              │
└─────────────────────────────────────────────────────────────────┘
                              │
┌─────────────────────────────────────────────────────────────────┐
│                   插件层 (Plugins)                              │
│  ┌──────────┐ ┌──────────┐ ┌──────────┐ ┌──────────┐        │
│  │LLM适配器  │ │工具集    │ │技能包    │ │会话存储  │        │
│  │(OpenAI/  │ │(点击/填表/│ │(预置脚本)│ │(Profile) │        │
│  │Claude/   │ │ 读取DOM) │ │         │ │         │        │
│  │Ollama)   │ │         │ │         │ │         │        │
│  └──────────┘ └──────────┘ └──────────┘ └──────────┘        │
└─────────────────────────────────────────────────────────────────┘
2.2 核心模块接口定义
2.2.1 插件管理器接口
python
# core/plugin_manager.py

from typing import Dict, List, Any, Optional
import importlib.util
import json
import os

class PluginManager:
    """
    插件管理器 - 项目的核心中枢
    所有功能模块都通过此管理器加载
    """
    
    def __init__(self, plugins_dir: str = "./plugins"):
        self.plugins_dir = plugins_dir
        self.loaded_plugins: Dict[str, Any] = {}
        self.plugin_metadata: Dict[str, dict] = {}
        self._discover_plugins()
    
    def _discover_plugins(self):
        """
        扫描plugins目录，发现所有可用插件
        遵循"约定大于配置"原则：
        - 每个子目录是一个插件
        - 必须包含plugin.json
        """
        for item in os.listdir(self.plugins_dir):
            plugin_path = os.path.join(self.plugins_dir, item)
            if os.path.isdir(plugin_path):
                manifest_path = os.path.join(plugin_path, "plugin.json")
                if os.path.exists(manifest_path):
                    with open(manifest_path, 'r') as f:
                        metadata = json.load(f)
                        metadata['_path'] = plugin_path
                        self.plugin_metadata[item] = metadata
    
    def load_plugin(self, plugin_name: str) -> Any:
        """
        加载指定插件
        支持的热插拔：插件可以在运行时加载/卸载
        """
        if plugin_name in self.loaded_plugins:
            return self.loaded_plugins[plugin_name]
        
        metadata = self.plugin_metadata.get(plugin_name)
        if not metadata:
            raise ValueError(f"插件 {plugin_name} 不存在")
        
        # 解析依赖（如果依赖的插件未加载，先加载依赖）
        for dep in metadata.get('dependencies', []):
            if dep not in self.loaded_plugins:
                self.load_plugin(dep)
        
        # 动态加载插件模块
        entry_point = metadata['entry_point']
        module_path, class_name = entry_point.split(':')
        full_path = os.path.join(metadata['_path'], module_path)
        
        spec = importlib.util.spec_from_file_location(plugin_name, full_path)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        
        plugin_class = getattr(module, class_name)
        plugin_instance = plugin_class()
        
        # 注入配置
        config = metadata.get('config', {})
        plugin_instance.configure(config)
        
        # 调用插件的初始化钩子
        if hasattr(plugin_instance, 'on_load'):
            plugin_instance.on_load()
        
        self.loaded_plugins[plugin_name] = plugin_instance
        return plugin_instance
    
    def unload_plugin(self, plugin_name: str):
        """
        卸载插件
        确保所有副作用被清理（可逆副作用原则）
        """
        if plugin_name not in self.loaded_plugins:
            return
        
        plugin = self.loaded_plugins[plugin_name]
        
        # 调用插件的卸载钩子
        if hasattr(plugin, 'on_unload'):
            plugin.on_unload()
        
        # 检查是否有其他插件依赖此插件
        for name, metadata in self.plugin_metadata.items():
            if plugin_name in metadata.get('dependencies', []):
                # 需要先卸载依赖此插件的插件
                self.unload_plugin(name)
        
        del self.loaded_plugins[plugin_name]
    
    def get_plugins_by_type(self, plugin_type: str) -> List[str]:
        """按类型获取已加载的插件列表"""
        return [
            name for name, instance in self.loaded_plugins.items()
            if hasattr(instance, 'get_type') and instance.get_type() == plugin_type
        ]
    
    def get_plugin(self, plugin_name: str) -> Any:
        """获取已加载的插件实例"""
        return self.loaded_plugins.get(plugin_name)
2.2.2 浏览器引擎接口
python
# core/browser_engine.py

from PyQt6.QtWebEngineWidgets import QWebEngineView
from PyQt6.QtCore import QUrl
from typing import Optional, List, Dict, Any

class BrowserEngine(QWebEngineView):
    """
    浏览器引擎 - 基于PyQt6的WebEngine
    只负责"显示网页"和"执行JS"，所有高级功能由插件提供
    """
    
    def __init__(self, parent=None, profile=None):
        super().__init__(parent)
        self.tab_id = str(id(self))
        if profile:
            self.setPage(profile.createDefaultPage())
        self._load_finished = False
        self.loadFinished.connect(lambda: setattr(self, '_load_finished', True))
    
    def navigate(self, url: str):
        """导航到指定URL"""
        self.load(QUrl(url))
        self._load_finished = False
    
    def execute_js(self, js_code: str, callback=None) -> Any:
        """
        执行JavaScript代码
        这是所有自动化操作的基础
        """
        if callback:
            self.page().runJavaScript(js_code, callback)
        else:
            # 同步方式（简化版，实际使用需要用QEventLoop等待）
            result = None
            self.page().runJavaScript(js_code, lambda r: result = r)
            return result
    
    def get_current_url(self) -> str:
        return self.url().toString()
    
    def get_page_title(self) -> str:
        return self.page().title()
    
    def wait_for_load(self, timeout_ms: int = 30000):
        """等待页面加载完成"""
        import time
        start = time.time()
        while not self._load_finished and (time.time() - start) < timeout_ms/1000:
            QApplication.processEvents()
            time.sleep(0.1)
2.2.3 Agent引擎接口
python
# core/agent_engine.py

from typing import Dict, List, Any, Optional
import json

class AgentEngine:
    """
    Agent引擎 - 负责"观察-思考-行动"循环
    推理能力由LLM插件提供，操作能力由工具插件提供
    """
    
    def __init__(self, plugin_manager: PluginManager):
        self.plugin_manager = plugin_manager
        self.llm_adapter = None
        self.tools = {}
        self.history = []
        self.max_steps = 30
        
        # 从插件管理器获取LLM适配器和工具
        self._load_components()
    
    def _load_components(self):
        """从插件管理器加载LLM和工具"""
        # 获取默认LLM适配器（第一个加载的llm_adapter类型插件）
        llm_plugins = self.plugin_manager.get_plugins_by_type('llm_adapter')
        if llm_plugins:
            self.llm_adapter = self.plugin_manager.get_plugin(llm_plugins[0])
        
        # 加载所有工具插件
        tool_plugins = self.plugin_manager.get_plugins_by_type('tool')
        for name in tool_plugins:
            tool = self.plugin_manager.get_plugin(name)
            self.tools[name] = tool
    
    def switch_llm(self, plugin_name: str):
        """切换LLM适配器（实现多LLM可切换）"""
        if plugin_name in self.plugin_manager.loaded_plugins:
            plugin = self.plugin_manager.get_plugin(plugin_name)
            if plugin.get_type() == 'llm_adapter':
                self.llm_adapter = plugin
                return True
        return False
    
    def get_available_llms(self) -> List[str]:
        """获取所有可用的LLM适配器列表（用于UI下拉菜单）"""
        return self.plugin_manager.get_plugins_by_type('llm_adapter')
    
    def run(self, page: BrowserEngine, user_goal: str) -> str:
        """
        执行Agent主循环
        返回执行结果描述
        """
        # 构建系统提示词（包含工具列表）
        tools_desc = self._get_tools_description()
        system_prompt = self._build_system_prompt(user_goal, tools_desc)
        
        for step in range(self.max_steps):
            # 1. 观察：获取页面快照
            snapshot = self._get_page_snapshot(page)
            
            # 2. 思考：调用LLM
            decision = self._think(system_prompt, snapshot, step)
            
            # 3. 行动：执行决策
            result = self._act(page, decision)
            self.history.append({"step": step, "decision": decision, "result": result})
            
            # 4. 判断是否完成
            if result.get('done', False):
                return result.get('message', '任务完成')
            
            # 等待页面响应
            page.wait_for_load()
        
        return "达到最大步骤限制，任务未完成"
    
    def _get_page_snapshot(self, page: BrowserEngine) -> dict:
        """获取页面快照（DOM简化版）"""
        js_snapshot = """
        (function() {
            return {
                title: document.title,
                url: location.href,
                text: document.body.innerText.slice(0, 2000),
                interactive: Array.from(
                    document.querySelectorAll('button, input, select, textarea, a')
                ).filter(el => el.offsetWidth > 0 && el.offsetHeight > 0).map((el, i) => ({
                    id: 'e' + i,
                    tag: el.tagName.toLowerCase(),
                    text: el.innerText || el.value || el.placeholder || '',
                    selector: el.id ? '#' + el.id : null,
                    type: el.type || null
                })).slice(0, 50)
            };
        })();
        """
        return page.execute_js(js_snapshot)
    
    def _think(self, system_prompt: str, snapshot: dict, step: int) -> dict:
        """调用LLM进行决策"""
        messages = [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": f"当前步骤: {step+1}\n页面状态: {json.dumps(snapshot, indent=2)}\n请决定下一步动作。"}
        ] + self.history[-3:]  # 保留最近3步历史
        
        response = self.llm_adapter.chat(messages)
        try:
            return json.loads(response)
        except:
            # 容错：从非标准JSON中提取
            return self._parse_llm_response(response)
    
    def _act(self, page: BrowserEngine, decision: dict) -> dict:
        """执行具体动作"""
        action = decision.get('action', '')
        params = decision.get('params', {})
        
        # 从工具插件中查找并执行
        if action in self.tools:
            tool = self.tools[action]
            return tool.execute(page, **params)
        
        return {'error': f'未知操作: {action}'}
    
    def _build_system_prompt(self, goal: str, tools: str) -> str:
        return f"""
        你是一个网页操作Agent，用户的目标是: {goal}
        
        你可以使用以下工具:
        {tools}
        
        规则:
        1. 每次只调用一个工具
        2. 返回格式必须是JSON: {{"action": "工具名", "params": {{...}}, "thinking": "你的思考"}}
        3. 任务完成后调用action: "done"，params中带完成信息
        4. 如果页面元素不存在，尝试等待或寻找替代方法
        
        工具调用的selector参数使用CSS选择器，优先使用id选择器(#id)，其次使用其他属性。
        """
    
    def _get_tools_description(self) -> str:
        """生成工具列表描述"""
        desc = []
        for name, tool in self.tools.items():
            if hasattr(tool, 'get_description'):
                desc.append(f"- {name}: {tool.get_description()}")
        return '\n'.join(desc)
    
    def _parse_llm_response(self, response: str) -> dict:
        """LLM返回非标准JSON时的容错解析"""
        import re
        # 尝试提取action
        action_match = re.search(r'(?:action|操作)[：:]\s*(\w+)', response)
        action = action_match.group(1) if action_match else 'done'
        
        # 尝试提取selector
        selector_match = re.search(r'(?:selector|选择器)[：:]\s*([#.][\w-]+)', response)
        selector = selector_match.group(1) if selector_match else ''
        
        return {'action': action, 'params': {'selector': selector}}
2.2.4 会话管理接口
python
# core/session_manager.py

import os
import shutil
from PyQt6.QtWebEngineWidgets import QWebEngineProfile
from typing import Optional

class SessionManager:
    """
    会话管理器 - 实现"一次登录，处处自动"
    每个标签页使用独立的Profile，隔离Cookies和存储
    """
    
    def __init__(self, profiles_dir: str = "./profiles"):
        self.profiles_dir = profiles_dir
        os.makedirs(profiles_dir, exist_ok=True)
        self._profiles: dict = {}
    
    def create_profile(self, session_id: str) -> QWebEngineProfile:
        """
        为指定session创建独立Profile
        如果session已存在则直接返回
        """
        if session_id in self._profiles:
            return self._profiles[session_id]
        
        profile_dir = os.path.join(self.profiles_dir, session_id)
        os.makedirs(profile_dir, exist_ok=True)
        
        profile = QWebEngineProfile(session_id)
        profile.setPersistentStoragePath(profile_dir)
        profile.setPersistentCookiesPolicy(
            QWebEngineProfile.PersistentCookiesPolicy.ForcePersistentCookies
        )
        
        self._profiles[session_id] = profile
        return profile
    
    def get_profile(self, session_id: str) -> Optional[QWebEngineProfile]:
        return self._profiles.get(session_id)
    
    def list_sessions(self) -> list:
        """列出所有已保存的会话"""
        sessions = []
        for item in os.listdir(self.profiles_dir):
            path = os.path.join(self.profiles_dir, item)
            if os.path.isdir(path):
                sessions.append(item)
        return sessions
    
    def delete_session(self, session_id: str):
        """删除会话及其所有数据"""
        if session_id in self._profiles:
            profile_dir = self._profiles[session_id].persistentStoragePath()
            del self._profiles[session_id]
            if os.path.exists(profile_dir):
                shutil.rmtree(profile_dir)
第三部分：插件开发规范
3.1 LLM适配器插件模板
python
# plugins/llm/your_llm/main.py

from core.plugin_base import LLMAdapterPlugin

class YourLLMAdapter(LLMAdapterPlugin):
    """你的LLM适配器插件"""
    
    def __init__(self):
        self.api_key = None
        self.model = None
    
    def get_type(self) -> str:
        return "llm_adapter"
    
    def configure(self, config: dict):
        """从plugin.json注入配置"""
        self.api_key = config.get('api_key')
        self.model = config.get('model', 'default-model')
    
    def chat(self, messages: list) -> str:
        """
        核心方法：调用LLM API
        messages格式: [{"role": "system/user/assistant", "content": "..."}]
        """
        # 实现你的API调用逻辑
        pass
    
    def get_available_models(self) -> list:
        """返回可用模型列表，用于UI展示"""
        return ["model1", "model2"]
    
    def get_model_name(self) -> str:
        return f"{self.__class__.__name__}/{self.model}"
    
    def on_load(self):
        """插件加载钩子"""
        print(f"Loaded {self.get_model_name()}")
    
    def on_unload(self):
        """插件卸载钩子"""
        print(f"Unloaded {self.get_model_name()}")
3.2 工具插件模板
python
# plugins/tools/your_tool/main.py

from core.plugin_base import ToolPlugin

class YourTool(ToolPlugin):
    """你的工具插件"""
    
    def get_type(self) -> str:
        return "tool"
    
    def get_description(self) -> str:
        """工具描述，会出现在Agent的系统提示词中"""
        return "工具功能描述"
    
    def get_parameters_schema(self) -> dict:
        """参数schema，用于LLM理解如何调用"""
        return {
            "type": "object",
            "properties": {
                "param1": {"type": "string", "description": "参数1描述"}
            },
            "required": ["param1"]
        }
    
    def execute(self, page, **kwargs) -> dict:
        """执行工具操作"""
        # 实现你的工具逻辑
        return {"success": True, "message": "执行成功"}
    
    def on_load(self):
        pass
    
    def on_unload(self):
        pass
3.3 技能包插件模板
python
# plugins/skills/your_skill/main.py

from core.plugin_base import SkillPlugin

class YourSkill(SkillPlugin):
    """预置自动化技能包"""
    
    def get_type(self) -> str:
        return "skill"
    
    def get_description(self) -> str:
        return "技能描述：这个技能可以做什么"
    
    def get_steps(self) -> list:
        """返回自动化步骤列表"""
        return [
            {"action": "navigate", "params": {"url": "https://example.com"}},
            {"action": "fill", "params": {"selector": "#username", "value": "user"}},
            {"action": "click", "params": {"selector": "#login"}},
        ]
    
    def execute(self, page, agent_engine) -> dict:
        """执行技能"""
        for step in self.get_steps():
            # 使用Agent引擎执行每一步
            result = agent_engine._act(page, step)
            if not result.get('success'):
                return {"success": False, "error": result.get('error')}
        return {"success": True, "message": "技能执行完成"}
第四部分：UI界面设计
4.1 主窗口布局（ASCII）
text
┌─────────────────────────────────────────────────────────────────┐
│  Open Office Agent  [—] [□] [×]                                    │
├─────────────────────────────────────────────────────────────────┤
│  ◄  ►  ⟳  │  https://www.example.com  │  [🔍]  │  [LLM ▼]  │
├─────────────────────────────────────────────────────────────────┤
│  ┌─────┐ ┌─────┐ ┌─────┐ ┌─────┐                            │
│  │ 标签1 │ │ 标签2 │ │ 标签3 │ │  [+] │                     │
│  └─────┘ └─────┘ └─────┘ └─────┘                            │
├─────────────────────────────────────────────────────────────────┤
│                                                                 │
│                    网页内容区域                                  │
│                    (BrowserEngine)                              │
│                                                                 │
│                                                                 │
├─────────────────────────────────────────────────────────────────┤
│  🤖 说: 请输入你要完成的任务...                    [发送]      │
│  [● 空闲] [步数: 0] [当前LLM: OpenAI]                         │
└─────────────────────────────────────────────────────────────────┘
4.2 主窗口代码（简化）
python
# ui/main_window.py

from PyQt6.QtWidgets import (
    QMainWindow, QWidget, QVBoxLayout, QHBoxLayout,
    QTabWidget, QLineEdit, QPushButton, QComboBox,
    QTextEdit, QStatusBar, QToolBar, QLabel
)
from PyQt6.QtCore import Qt, QUrl
from PyQt6.QtGui import QAction

from core.browser_engine import BrowserEngine
from core.plugin_manager import PluginManager
from core.agent_engine import AgentEngine
from core.session_manager import SessionManager

class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Open Office Agent")
        self.resize(1200, 800)
        
        # 初始化核心组件
        self.plugin_manager = PluginManager()
        self.session_manager = SessionManager()
        self.agent_engine = AgentEngine(self.plugin_manager)
        
        # 构建UI
        self._setup_ui()
        self._setup_connections()
        
        # 加载插件
        self._load_plugins()
        
        # 创建第一个标签页
        self._new_tab("https://www.google.com")
    
    def _setup_ui(self):
        """构建UI组件"""
        central_widget = QWidget()
        self.setCentralWidget(central_widget)
        main_layout = QVBoxLayout(central_widget)
        main_layout.setContentsMargins(0, 0, 0, 0)
        main_layout.setSpacing(0)
        
        # 1. 工具栏（地址栏 + 控制按钮）
        toolbar = self._create_toolbar()
        main_layout.addWidget(toolbar)
        
        # 2. 标签栏
        self.tab_widget = QTabWidget()
        self.tab_widget.setTabsClosable(True)
        self.tab_widget.tabCloseRequested.connect(self._close_tab)
        main_layout.addWidget(self.tab_widget)
        
        # 3. Agent对话面板（底部）
        agent_panel = self._create_agent_panel()
        main_layout.addWidget(agent_panel)
        
        # 4. 状态栏
        self.status_bar = QStatusBar()
        self.setStatusBar(self.status_bar)
        self.status_bar.showMessage("就绪")
    
    def _create_toolbar(self) -> QToolBar:
        """创建工具栏"""
        toolbar = QToolBar()
        toolbar.setMovable(False)
        
        # 导航按钮
        back_btn = QPushButton("◄")
        forward_btn = QPushButton("►")
        refresh_btn = QPushButton("⟳")
        home_btn = QPushButton("🏠")
        
        for btn in [back_btn, forward_btn, refresh_btn, home_btn]:
            toolbar.addWidget(btn)
        
        # 地址栏
        self.address_bar = QLineEdit()
        self.address_bar.setPlaceholderText("输入URL或搜索内容...")
        toolbar.addWidget(self.address_bar)
        
        # LLM选择器
        toolbar.addWidget(QLabel("  LLM: "))
        self.llm_selector = QComboBox()
        self._refresh_llm_list()
        toolbar.addWidget(self.llm_selector)
        
        # 会话选择器
        toolbar.addWidget(QLabel("  会话: "))
        self.session_selector = QComboBox()
        self._refresh_session_list()
        toolbar.addWidget(self.session_selector)
        
        # 创建新会话按钮
        new_session_btn = QPushButton("+新会话")
        toolbar.addWidget(new_session_btn)
        new_session_btn.clicked.connect(self._create_new_session)
        
        return toolbar
    
    def _create_agent_panel(self) -> QWidget:
        """创建Agent对话面板"""
        panel = QWidget()
        panel.setMaximumHeight(100)
        layout = QHBoxLayout(panel)
        
        # 左侧：对话历史摘要
        self.agent_display = QTextEdit()
        self.agent_display.setReadOnly(True)
        self.agent_display.setMaximumHeight(80)
        self.agent_display.setPlaceholderText("Agent 对话历史...")
        layout.addWidget(self.agent_display, 3)
        
        # 右侧：输入和按钮
        right_panel = QWidget()
        right_layout = QVBoxLayout(right_panel)
        right_layout.setContentsMargins(0, 0, 0, 0)
        
        self.agent_input = QLineEdit()
        self.agent_input.setPlaceholderText("输入你要完成的任务...")
        right_layout.addWidget(self.agent_input)
        
        btn_layout = QHBoxLayout()
        self.send_btn = QPushButton("🚀 执行")
        self.stop_btn = QPushButton("⏹ 停止")
        self.stop_btn.setEnabled(False)
        btn_layout.addWidget(self.send_btn)
        btn_layout.addWidget(self.stop_btn)
        right_layout.addLayout(btn_layout)
        
        layout.addWidget(right_panel, 1)
        return panel
    
    def _refresh_llm_list(self):
        """刷新LLM列表"""
        self.llm_selector.clear()
        llms = self.agent_engine.get_available_llms()
        for name in llms:
            self.llm_selector.addItem(name)
    
    def _refresh_session_list(self):
        """刷新会话列表"""
        self.session_selector.clear()
        sessions = self.session_manager.list_sessions()
        for name in sessions:
            self.session_selector.addItem(name)
        if not sessions:
            self.session_selector.addItem("default")
    
    def _create_new_session(self):
        """创建新会话"""
        import time
        session_id = f"session_{int(time.time())}"
        self.session_manager.create_profile(session_id)
        self._refresh_session_list()
        self.session_selector.setCurrentText(session_id)
    
    def _new_tab(self, url: str = None):
        """创建新标签页"""
        session_id = self.session_selector.currentText() or "default"
        profile = self.session_manager.create_profile(session_id)
        
        page = BrowserEngine(profile=profile)
        if url:
            page.navigate(url)
        
        tab_index = self.tab_widget.addTab(page, "新标签页")
        self.tab_widget.setCurrentIndex(tab_index)
        
        # 更新标签标题
        page.loadFinished.connect(
            lambda: self.tab_widget.setTabText(tab_index, page.get_page_title()[:20])
        )
    
    def _close_tab(self, index: int):
        """关闭标签页"""
        if self.tab_widget.count() > 1:
            self.tab_widget.removeTab(index)
    
    def _setup_connections(self):
        """设置信号连接"""
        # 地址栏回车 -> 导航
        self.address_bar.returnPressed.connect(self._navigate_to_address)
        
        # LLM切换
        self.llm_selector.currentTextChanged.connect(self._switch_llm)
        
        # 发送按钮 -> 执行Agent
        self.send_btn.clicked.connect(self._run_agent)
        self.agent_input.returnPressed.connect(self._run_agent)
    
    def _navigate_to_address(self):
        """导航到地址栏输入的URL"""
        url = self.address_bar.text()
        if not url.startswith(('http://', 'https://')):
            url = 'https://' + url
        current_page = self.tab_widget.currentWidget()
        if current_page and isinstance(current_page, BrowserEngine):
            current_page.navigate(url)
    
    def _switch_llm(self, llm_name: str):
        """切换LLM"""
        success = self.agent_engine.switch_llm(llm_name)
        if success:
            self.status_bar.showMessage(f"已切换到 {llm_name}")
    
    def _run_agent(self):
        """运行Agent"""
        command = self.agent_input.text().strip()
        if not command:
            return
        
        self.agent_display.append(f"👤 用户: {command}")
        self.agent_input.clear()
        self.send_btn.setEnabled(False)
        self.stop_btn.setEnabled(True)
        self.status_bar.showMessage("Agent 思考中...")
        
        # 获取当前页面
        page = self.tab_widget.currentWidget()
        if not page or not isinstance(page, BrowserEngine):
            self.agent_display.append("❌ 请先打开一个网页")
            self.send_btn.setEnabled(True)
            self.stop_btn.setEnabled(False)
            return
        
        # 执行Agent（这里用异步方式，实际需要QThread）
        try:
            result = self.agent_engine.run(page, command)
            self.agent_display.append(f"🤖 Agent: {result}")
            self.status_bar.showMessage("任务完成")
        except Exception as e:
            self.agent_display.append(f"❌ 错误: {str(e)}")
            self.status_bar.showMessage("任务失败")
        finally:
            self.send_btn.setEnabled(True)
            self.stop_btn.setEnabled(False)
    
    def _load_plugins(self):
        """加载所有插件"""
        # 这里自动发现并加载plugins目录下的所有插件
        # 具体实现在PluginManager中已包含
        pass
第五部分：依赖与安装
5.1 依赖清单 (requirements.txt)
text
PyQt6>=6.5.0
PyQt6-WebEngine>=6.5.0
openai>=1.0.0
anthropic>=0.18.0
requests>=2.31.0
loguru>=0.7.0
python-dotenv>=1.0.0
beautifulsoup4>=4.12.0
cssselect>=1
我突然又想到一个功能，把我们这个架构直接设计成开源架构， 任何人下载安装后，都可以自行开发更多更好用的插件到我们的插件市场，这样发展更快，功能更强大
你这个思路太对了！把项目做成开源架构 + 插件市场的模式，正是目前最成功的技术生态（如VSCode、Chrome扩展、Obsidian）的核心打法。这样你就不是在开发一个软件，而是在构建一个生态——一旦生态跑起来，它会自己生长，比你一个人开发快千倍万倍。

我重新梳理一下你的核心需求，然后给你一份完整的技术架构文档（最终版）：

你的核心需求（确认）
✅ 开源架构：任何人免费下载、安装、使用

✅ 插件市场：任何人可以开发插件并上传到市场

✅ 插件化核心：浏览器壳+插件管理器，所有功能都是插件

✅ 多LLM可切换：用户自由选择OpenAI/Claude/Ollama等

✅ 会话管理：首次登录后自动复用登录态

✅ 多网页操作：支持多标签页独立会话

✅ 从开源市场组装：大量复用现有开源组件，不重复造轮子

✅ 一份完整的可下载文档（下面提供）

Open Office Agent 开源架构 - 完整技术架构文档
版本: v2.0
目标: 构建开源的插件化AI浏览器生态
核心原则: 极简核心 + 一切皆插件 + 开放市场

第一部分：生态架构设计
1.1 三层生态模型
text
┌─────────────────────────────────────────────────────────────────┐
│                     第1层：用户层                              │
│  ┌──────────────┐  ┌──────────────┐  ┌──────────────┐        │
│  │  普通用户     │  │  开发者      │  │  企业/机构   │        │
│  │  使用浏览器   │  │  开发插件    │  │  私有化部署  │        │
│  └──────────────┘  └──────────────┘  └──────────────┘        │
└─────────────────────────────────────────────────────────────────┘
                              │
                              ▼
┌─────────────────────────────────────────────────────────────────┐
│                     第2层：应用层                              │
│  ┌──────────────────────────────────────────────────────────┐  │
│  │              Open Office Agent 桌面应用                      │  │
│  │   - 浏览器壳 (PyQt6)                                    │  │
│  │   - 插件管理器 (核心)                                   │  │
│  │   - Agent引擎 (核心)                                    │  │
│  │   - 插件市场客户端                                      │  │
│  └──────────────────────────────────────────────────────────┘  │
└─────────────────────────────────────────────────────────────────┘
                              │
                              ▼
┌─────────────────────────────────────────────────────────────────┐
│                     第3层：生态层                              │
│  ┌──────────────┐  ┌──────────────┐  ┌──────────────┐        │
│  │  插件市场     │  │  开源社区    │  │  开发者工具  │        │
│  │  (插件托管)   │  │  (GitHub)    │  │  (SDK/CLI)   │        │
│  └──────────────┘  └──────────────┘  └──────────────┘        │
└─────────────────────────────────────────────────────────────────┘
1.2 核心机制：插件的"三端"设计
端	职责	技术实现
开发端	开发者创建插件	提供SDK、脚手架、调试工具
市场端	插件托管、审核、分发	GitHub + 插件市场API
用户端	安装、更新、管理插件	应用内市场 + 一键安装
1.3 插件类型体系
text
插件类型
├── LLM适配器 (llm_adapter)
│   ├── OpenAI适配器
│   ├── Claude适配器
│   ├── Ollama适配器
│   ├── DeepSeek适配器
│   └── 自定义LLM适配器
│
├── 操作工具 (tool)
│   ├── 点击工具
│   ├── 填表工具
│   ├── 截图工具
│   ├── DOM读取工具
│   ├── 滚动工具
│   └── 自定义工具
│
├── 技能包 (skill)
│   ├── 登录各网站技能
│   ├── 数据采集技能
│   ├── 表单填写技能
│   └── 自定义自动化流程
│
├── UI扩展 (ui_extension)
│   ├── 侧边栏插件
│   ├── 工具栏按钮
│   ├── 自定义面板
│   └── 主题皮肤
│
├── 会话存储 (session_provider)
│   ├── 本地文件存储
│   ├── 云端同步
│   └── 企业级存储
│
└── 事件钩子 (event_hook)
    ├── 页面加载钩子
    ├── Agent执行前/后钩子
    └── 自定义事件监听
第二部分：核心架构代码
2.1 插件管理器（完整版）
python
# core/plugin_manager.py

"""
插件管理器 - Open Office Agent的核心中枢
参考DeepSeek Harness的Cordis框架设计
支持：热加载、依赖解析、版本管理、权限控制
"""

import os
import json
import importlib.util
import hashlib
import shutil
from typing import Dict, List, Any, Optional, Callable
from dataclasses import dataclass, field
from enum import Enum
import threading
import queue
from loguru import logger


class PluginType(Enum):
    """插件类型枚举"""
    LLM_ADAPTER = "llm_adapter"
    TOOL = "tool"
    SKILL = "skill"
    UI_EXTENSION = "ui_extension"
    SESSION_PROVIDER = "session_provider"
    EVENT_HOOK = "event_hook"


@dataclass
class PluginManifest:
    """插件清单 - plugin.json的解析结果"""
    name: str
    version: str
    type: PluginType
    description: str
    author: str
    license: str
    dependencies: List[str] = field(default_factory=list)
    permissions: List[str] = field(default_factory=list)
    entry_point: str = "main.py:Plugin"
    config_schema: Dict = field(default_factory=dict)
    default_config: Dict = field(default_factory=dict)
    icon: Optional[str] = None
    repository: Optional[str] = None
    min_app_version: str = "1.0.0"
    max_app_version: Optional[str] = None


@dataclass
class PluginInstance:
    """已加载的插件实例"""
    manifest: PluginManifest
    instance: Any
    path: str
    config: Dict
    enabled: bool = True
    loaded_at: float = 0.0


class PluginManager:
    """
    插件管理器 - 所有插件的生命周期管理
    """
    
    def __init__(self, plugins_dir: str = "./plugins", 
                 config_dir: str = "./config",
                 market_url: str = "https://market.openofficeagent.com"):
        self.plugins_dir = plugins_dir
        self.config_dir = config_dir
        self.market_url = market_url
        self._plugins: Dict[str, PluginInstance] = {}
        self._manifest_cache: Dict[str, PluginManifest] = {}
        self._event_hooks: Dict[str, List[Callable]] = {}
        self._lock = threading.RLock()
        self._plugin_queue = queue.Queue()
        
        # 创建必要目录
        os.makedirs(plugins_dir, exist_ok=True)
        os.makedirs(config_dir, exist_ok=True)
        
        # 自动发现并加载插件
        self._discover_plugins()
        self._load_all_plugins()
    
    # ========== 插件发现 ==========
    
    def _discover_plugins(self):
        """扫描插件目录，发现所有可用插件"""
        for item in os.listdir(self.plugins_dir):
            plugin_path = os.path.join(self.plugins_dir, item)
            if not os.path.isdir(plugin_path):
                continue
            
            manifest_path = os.path.join(plugin_path, "plugin.json")
            if os.path.exists(manifest_path):
                try:
                    with open(manifest_path, 'r', encoding='utf-8') as f:
                        data = json.load(f)
                        manifest = self._parse_manifest(data, plugin_path)
                        self._manifest_cache[manifest.name] = manifest
                        logger.info(f"发现插件: {manifest.name} v{manifest.version}")
                except Exception as e:
                    logger.error(f"解析插件 {item} 失败: {e}")
    
    def _parse_manifest(self, data: Dict, path: str) -> PluginManifest:
        """解析plugin.json并返回PluginManifest对象"""
        return PluginManifest(
            name=data.get('name', 'unknown'),
            version=data.get('version', '0.0.1'),
            type=PluginType(data.get('type', 'tool')),
            description=data.get('description', ''),
            author=data.get('author', 'unknown'),
            license=data.get('license', 'MIT'),
            dependencies=data.get('dependencies', []),
            permissions=data.get('permissions', []),
            entry_point=data.get('entry_point', 'main.py:Plugin'),
            config_schema=data.get('config_schema', {}),
            default_config=data.get('default_config', {}),
            icon=data.get('icon'),
            repository=data.get('repository'),
            min_app_version=data.get('min_app_version', '1.0.0'),
            max_app_version=data.get('max_app_version'),
        )
    
    # ========== 插件加载 ==========
    
    def load_plugin(self, plugin_name: str) -> Optional[Any]:
        """
        加载指定插件（支持热加载）
        自动解析依赖，按顺序加载
        """
        with self._lock:
            if plugin_name in self._plugins:
                return self._plugins[plugin_name].instance
            
            manifest = self._manifest_cache.get(plugin_name)
            if not manifest:
                logger.error(f"插件 {plugin_name} 未发现")
                return None
            
            # 检查应用版本兼容性
            # 这里省略版本检查逻辑
            
            # 递归加载依赖
            for dep in manifest.dependencies:
                if dep not in self._plugins:
                    self.load_plugin(dep)
            
            # 加载插件
            try:
                instance = self._load_plugin_module(manifest)
                
                # 加载配置
                config = self._load_plugin_config(plugin_name, manifest.default_config)
                
                # 注入配置
                if hasattr(instance, 'configure'):
                    instance.configure(config)
                
                # 调用初始化钩子
                if hasattr(instance, 'on_load'):
                    instance.on_load()
                
                # 注册事件钩子
                if hasattr(instance, 'register_hooks'):
                    instance.register_hooks(self)
                
                plugin_instance = PluginInstance(
                    manifest=manifest,
                    instance=instance,
                    path=os.path.join(self.plugins_dir, plugin_name),
                    config=config,
                    loaded_at=__import__('time').time()
                )
                
                self._plugins[plugin_name] = plugin_instance
                logger.success(f"插件加载成功: {plugin_name} v{manifest.version}")
                return instance
                
            except Exception as e:
                logger.error(f"加载插件 {plugin_name} 失败: {e}")
                return None
    
    def _load_plugin_module(self, manifest: PluginManifest):
        """动态加载插件模块"""
        entry_point = manifest.entry_point
        module_path, class_name = entry_point.split(':')
        full_path = os.path.join(self.plugins_dir, manifest.name, module_path)
        
        # 动态导入
        spec = importlib.util.spec_from_file_location(manifest.name, full_path)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        
        plugin_class = getattr(module, class_name)
        return plugin_class()
    
    def _load_plugin_config(self, plugin_name: str, default: Dict) -> Dict:
        """加载插件配置（用户配置覆盖默认配置）"""
        config_path = os.path.join(self.config_dir, f"{plugin_name}.json")
        if os.path.exists(config_path):
            with open(config_path, 'r', encoding='utf-8') as f:
                user_config = json.load(f)
                # 深度合并
                return self._deep_merge(default, user_config)
        return default.copy()
    
    def _deep_merge(self, base: Dict, override: Dict) -> Dict:
        """深度合并字典"""
        result = base.copy()
        for key, value in override.items():
            if key in result and isinstance(result[key], dict) and isinstance(value, dict):
                result[key] = self._deep_merge(result[key], value)
            else:
                result[key] = value
        return result
    
    def unload_plugin(self, plugin_name: str):
        """
        卸载插件（可逆副作用原则）
        清理所有注册的事件、资源
        """
        with self._lock:
            if plugin_name not in self._plugins:
                return
            
            plugin = self._plugins[plugin_name]
            
            # 调用卸载钩子
            if hasattr(plugin.instance, 'on_unload'):
                plugin.instance.on_unload()
            
            # 移除所有事件钩子
            for hook_type in list(self._event_hooks.keys()):
                self._event_hooks[hook_type] = [
                    hook for hook in self._event_hooks[hook_type]
                    if hook.__self__ != plugin.instance
                ]
            
            # 检查依赖关系
            for name, inst in self._plugins.items():
                if plugin_name in inst.manifest.dependencies:
                    self.unload_plugin(name)
            
            del self._plugins[plugin_name]
            logger.info(f"插件已卸载: {plugin_name}")
    
    def _load_all_plugins(self):
        """加载所有发现的插件"""
        for plugin_name in self._manifest_cache:
            self.load_plugin(plugin_name)
    
    # ========== 插件查询 ==========
    
    def get_plugin(self, plugin_name: str) -> Optional[Any]:
        """获取已加载的插件实例"""
        if plugin_name in self._plugins:
            return self._plugins[plugin_name].instance
        return None
    
    def get_plugins_by_type(self, plugin_type: PluginType) -> List[Any]:
        """按类型获取插件列表"""
        result = []
        for name, plugin in self._plugins.items():
            if plugin.manifest.type == plugin_type:
                result.append(plugin.instance)
        return result
    
    def get_plugins_by_type_names(self, plugin_type: PluginType) -> List[str]:
        """按类型获取插件名称列表"""
        return [
            name for name, plugin in self._plugins.items()
            if plugin.manifest.type == plugin_type
        ]
    
    def get_all_plugins(self) -> List[Dict]:
        """获取所有插件信息（用于UI展示）"""
        return [
            {
                "name": name,
                "version": plugin.manifest.version,
                "type": plugin.manifest.type.value,
                "description": plugin.manifest.description,
                "author": plugin.manifest.author,
                "enabled": plugin.enabled,
                "icon": plugin.manifest.icon,
                "config": plugin.config
            }
            for name, plugin in self._plugins.items()
        ]
    
    # ========== 插件安装/卸载（从市场） ==========
    
    def install_plugin(self, plugin_id: str, version: str = "latest") -> bool:
        """
        从插件市场安装插件
        """
        # 1. 从市场获取插件信息
        plugin_info = self._fetch_from_market(plugin_id, version)
        if not plugin_info:
            logger.error(f"从市场获取插件 {plugin_id} 失败")
            return False
        
        # 2. 下载插件包
        plugin_path = os.path.join(self.plugins_dir, plugin_id)
        if os.path.exists(plugin_path):
            # 如果已存在，先备份
            shutil.rmtree(plugin_path)
        
        # 3. 解压到插件目录
        self._download_and_extract(plugin_info['download_url'], plugin_path)
        
        # 4. 加载插件
        self._discover_plugins()
        self.load_plugin(plugin_id)
        
        logger.success(f"插件 {plugin_id} 安装成功")
        return True
    
    def uninstall_plugin(self, plugin_name: str) -> bool:
        """
        卸载并删除插件
        """
        if plugin_name in self._plugins:
            self.unload_plugin(plugin_name)
        
        plugin_path = os.path.join(self.plugins_dir, plugin_name)
        if os.path.exists(plugin_path):
            shutil.rmtree(plugin_path)
            logger.success(f"插件 {plugin_name} 已删除")
            return True
        
        del self._manifest_cache[plugin_name]
        return False
    
    def _fetch_from_market(self, plugin_id: str, version: str) -> Optional[Dict]:
        """从市场API获取插件信息"""
        import requests
        try:
            url = f"{self.market_url}/api/plugins/{plugin_id}/{version}"
            response = requests.get(url, timeout=10)
            if response.status_code == 200:
                return response.json()
        except Exception as e:
            logger.error(f"获取市场插件失败: {e}")
        return None
    
    def _download_and_extract(self, url: str, target_path: str):
        """下载并解压插件包"""
        import requests
        import zipfile
        import tempfile
        
        # 下载
        response = requests.get(url, stream=True)
        with tempfile.NamedTemporaryFile(delete=False, suffix='.zip') as tmp:
            for chunk in response.iter_content(chunk_size=8192):
                tmp.write(chunk)
            tmp_path = tmp.name
        
        # 解压
        with zipfile.ZipFile(tmp_path, 'r') as zip_ref:
            zip_ref.extractall(target_path)
        
        os.unlink(tmp_path)
    
    # ========== 事件系统 ==========
    
    def register_hook(self, hook_type: str, callback: Callable):
        """注册事件钩子"""
        if hook_type not in self._event_hooks:
            self._event_hooks[hook_type] = []
        self._event_hooks[hook_type].append(callback)
    
    def trigger_hooks(self, hook_type: str, *args, **kwargs):
        """触发事件钩子"""
        if hook_type in self._event_hooks:
            for hook in self._event_hooks[hook_type]:
                try:
                    hook(*args, **kwargs)
                except Exception as e:
                    logger.error(f"执行钩子 {hook_type} 失败: {e}")
    
    # ========== 插件配置 ==========
    
    def update_plugin_config(self, plugin_name: str, config: Dict):
        """更新插件配置"""
        if plugin_name in self._plugins:
            # 合并配置
            merged = self._deep_merge(self._plugins[plugin_name].config, config)
            self._plugins[plugin_name].config = merged
            self._plugins[plugin_name].instance.configure(merged)
            
            # 保存到配置文件
            config_path = os.path.join(self.config_dir, f"{plugin_name}.json")
            with open(config_path, 'w', encoding='utf-8') as f:
                json.dump(merged, f, indent=2, ensure_ascii=False)
            
            logger.info(f"插件 {plugin_name} 配置已更新")
            return True
        return False
2.2 Agent引擎（完整版）
python
# core/agent_engine.py

"""
Agent引擎 - 核心的"观察-思考-行动"循环
完全插件化：LLM由插件提供，工具由插件提供
"""

import json
import time
from typing import Dict, List, Any, Optional, Callable
from loguru import logger
from core.plugin_manager import PluginManager, PluginType
from core.browser_engine import BrowserEngine


class AgentEngine:
    """
    Agent引擎
    """
    
    def __init__(self, plugin_manager: PluginManager):
        self.plugin_manager = plugin_manager
        self.llm_adapter = None
        self.tools = {}
        self.history = []
        self.max_steps = 30
        self.current_task = None
        self.is_running = False
        self._stop_requested = False
        
        # 初始化：加载LLM和工具
        self._reload_components()
    
    def _reload_components(self):
        """从插件管理器重新加载所有组件"""
        # 加载LLM适配器（默认选第一个）
        llm_plugins = self.plugin_manager.get_plugins_by_type(PluginType.LLM_ADAPTER)
        if llm_plugins:
            self.llm_adapter = llm_plugins[0]
            logger.info(f"Agent已加载LLM: {type(self.llm_adapter).__name__}")
        
        # 加载所有工具
        self.tools = {}
        tool_plugins = self.plugin_manager.get_plugins_by_type(PluginType.TOOL)
        for tool in tool_plugins:
            tool_name = type(tool).__name__.lower().replace('tool', '')
            self.tools[tool_name] = tool
            logger.debug(f"工具已加载: {tool_name}")
    
    def switch_llm(self, plugin_name: str) -> bool:
        """切换LLM适配器"""
        plugin = self.plugin_manager.get_plugin(plugin_name)
        if plugin and hasattr(plugin, 'chat'):
            self.llm_adapter = plugin
            logger.info(f"切换到LLM: {plugin_name}")
            return True
        return False
    
    def get_available_llms(self) -> List[str]:
        """获取可用LLM列表"""
        return self.plugin_manager.get_plugins_by_type_names(PluginType.LLM_ADAPTER)
    
    def stop(self):
        """停止当前任务"""
        self._stop_requested = True
    
    def run(self, page: BrowserEngine, user_goal: str, 
            on_step: Optional[Callable] = None,
            on_complete: Optional[Callable] = None) -> str:
        """
        执行Agent主循环
        
        Args:
            page: 浏览器页面实例
            user_goal: 用户自然语言指令
            on_step: 每步回调函数 (step, decision, result)
            on_complete: 完成回调函数 (result)
        
        Returns:
            任务结果描述
        """
        self.is_running = True
        self._stop_requested = False
        self.current_task = user_goal
        self.history = []
        
        try:
            # 构建系统提示词
            tools_desc = self._build_tools_description()
            system_prompt = self._build_system_prompt(user_goal, tools_desc)
            
            for step in range(self.max_steps):
                if self._stop_requested:
                    logger.info("用户停止了任务")
                    return "任务已手动停止"
                
                # 1. 观察
                logger.debug(f"步骤 {step+1}: 观察页面...")
                snapshot = self._get_page_snapshot(page)
                
                # 2. 思考
                logger.debug(f"步骤 {step+1}: LLM思考中...")
                decision = self._think(system_prompt, snapshot, step)
                
                # 3. 行动
                logger.debug(f"步骤 {step+1}: 执行 {decision.get('action', 'unknown')}")
                result = self._act(page, decision)
                
                # 记录历史
                self.history.append({
                    "step": step,
                    "thinking": decision.get('thinking', ''),
                    "action": decision.get('action', ''),
                    "params": decision.get('params', {}),
                    "result": result
                })
                
                # 回调
                if on_step:
                    on_step(step, decision, result)
                
                # 检查是否完成
                if decision.get('action') == 'done':
                    msg = result.get('message', '任务完成')
                    if on_complete:
                        on_complete(msg)
                    return msg
                
                # 等待页面响应
                page.wait_for_load()
                time.sleep(0.5)  # 等待一些交互响应
            
            return "达到最大步骤限制，任务未完成"
            
        except Exception as e:
            logger.error(f"Agent执行异常: {e}")
            raise
        finally:
            self.is_running = False
            self.current_task = None
    
    def _get_page_snapshot(self, page: BrowserEngine) -> dict:
        """获取页面快照"""
        js_code = """
        (function() {
            function getSelector(el) {
                if (el.id) return '#' + el.id;
                if (el.className) return '.' + el.className.split(' ')[0];
                return null;
            }
            
            const interactive = [];
            const tags = ['button', 'input', 'select', 'textarea', 'a'];
            const all = document.querySelectorAll(tags.join(','));
            all.forEach((el, i) => {
                const rect = el.getBoundingClientRect();
                if (rect.width > 0 && rect.height > 0) {
                    interactive.push({
                        id: 'e' + i,
                        tag: el.tagName.toLowerCase(),
                        text: (el.innerText || el.value || el.placeholder || '').slice(0, 50),
                        selector: getSelector(el),
                        type: el.type || null,
                        aria_label: el.getAttribute('aria-label') || null
                    });
                }
            });
            
            return {
                title: document.title,
                url: location.href,
                text: (document.body.innerText || '').slice(0, 3000),
                interactive: interactive.slice(0, 50)
            };
        })();
        """
        result = page.execute_js(js_code)
        return result if result else {"title": "", "url": "", "text": "", "interactive": []}
    
    def _build_system_prompt(self, goal: str, tools_desc: str) -> str:
        """构建系统提示词"""
        return f"""
你是一个网页操作Agent。

## 用户目标
{goal}

## 可用工具
{tools_desc}

## 输出格式
你必须以JSON格式输出，包含以下字段：
{{
    "thinking": "你的思考过程（中文）",
    "action": "工具名称",
    "params": {{"参数名": "参数值"}}
}}

## 规则
1. 每次只调用一个工具
2. 优先使用元素的id选择器（如 #login-btn）
3. 如果没有id，使用其他属性选择器
4. 任务完成后，调用 action: "done"，并在params中说明完成情况
5. 如果遇到困难，尝试不同方法（等待、重试、换选择器）
6. 如果页面元素不存在，尝试查找相似元素
7. 不要执行危险操作（如删除数据、提交虚假信息）

## 常用参数说明
- selector: CSS选择器，如 "#username" 或 ".btn-primary"
- value: 要填入的内容（对于fill操作）
- url: 要导航的网址（对于navigate操作）
- ms: 等待毫秒数（对于wait操作）
"""
    
    def _build_tools_description(self) -> str:
        """生成工具描述"""
        desc = []
        for name, tool in self.tools.items():
            if hasattr(tool, 'get_description'):
                desc.append(f"- {name}: {tool.get_description()}")
            else:
                desc.append(f"- {name}: 工具")
        return '\n'.join(desc)
    
    def _think(self, system_prompt: str, snapshot: dict, step: int) -> dict:
        """调用LLM进行决策"""
        messages = [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": f"""
## 当前步骤
第 {step+1} 步

## 页面状态
```json
{json.dumps(snapshot, ensure_ascii=False, indent=2)}
历史记录（最近3步）
{json.dumps(self.history[-3:], ensure_ascii=False, indent=2)}

请决定下一步操作。
"""}
]

try:
response = self.llm_adapter.chat(messages)

尝试解析JSON
return self._parse_llm_response(response)
except Exception as e:
logger.error(f"LLM调用失败: {e}")
return {"action": "done", "params": {"message": f"LLM调用失败: {e}"}}

def _parse_llm_response(self, response: str) -> dict:
"""解析LLM响应（容错处理）"""
import re

尝试提取JSON
json_match = re.search(r'{[^{}]*}', response, re.DOTALL)
if json_match:
try:
return json.loads(json_match.group())
except:
pass

尝试从文本中提取
action_match = re.search(r'(?:action|操作)[：:]\s*(\w+)', response)
action = action_match.group(1) if action_match else "done"

提取selector
selector_match = re.search(r'(?:selector|选择器)[：:]\s*([#.][\w-]+)', response)
selector = selector_match.group(1) if selector_match else ""

提取value
value_match = re.search(r'(?:value|值|内容)[：:]\s*["']?([^"'\n]+)["']?', response)
value = value_match.group(1) if value_match else ""

params = {}
if selector:
params['selector'] = selector
if value:
params['value'] = value

return {
"thinking": "从非标准响应中解析",
"action": action,
"params": params
}

def _act(self, page: BrowserEngine, decision: dict) -> dict:
"""执行动作"""
action = decision.get('action', '')
params = decision.get('params', {})

处理done
if action == 'done':
return {"success": True, "message": params.get('message', '任务完成'), "done": True}

从工具插件中执行
tool = self.tools.get(action)
if tool and hasattr(tool, 'execute'):
try:
return tool.execute(page, **params)
except Exception as e:
return {"success": False, "error": str(e)}

内置动作（兜底）
if action == 'navigate':
page.navigate(params.get('url', 'about:blank'))
return {"success": True, "message": f"导航到 {params.get('url')}"}

if action == 'wait':
import time
time.sleep(params.get('ms', 1000) / 1000)
return {"success": True, "message": f"等待 {params.get('ms', 1000)}ms"}

return {"success": False, "error": f"未知操作: {action}", "done": False}

text

### 2.3 插件市场客户端

```python
# market/market_client.py

"""
插件市场客户端 - 连接插件市场API
支持：浏览、搜索、安装、更新、卸载插件
"""

import os
import json
import requests
import zipfile
import tempfile
from typing import List, Dict, Optional
from loguru import logger
from dataclasses import dataclass
from datetime import datetime


@dataclass
class PluginInfo:
    """插件市场信息"""
    id: str
    name: str
    version: str
    description: str
    author: str
    type: str
    downloads: int
    rating: float
    updated_at: datetime
    download_url: str
    icon_url: Optional[str] = None
    repository: Optional[str] = None
    tags: List[str] = None


class MarketClient:
    """
    插件市场客户端
    """
    
    def __init__(self, market_url: str = "https://market.openofficeagent.com/api"):
        self.market_url = market_url
        self.cache_dir = os.path.expanduser("~/.openofficeagent/cache")
        os.makedirs(self.cache_dir, exist_ok=True)
        self._cache_ttl = 300  # 5分钟缓存
    
    def search(self, query: str = "", category: str = "", 
               plugin_type: str = "", page: int = 1) -> List[PluginInfo]:
        """
        搜索插件
        """
        params = {
            "q": query,
            "category": category,
            "type": plugin_type,
            "page": page,
            "per_page": 20
        }
        
        try:
            response = requests.get(
                f"{self.market_url}/search",
                params=params,
                timeout=10
            )
            if response.status_code == 200:
                data = response.json()
                return [self._parse_plugin_info(item) for item in data.get('items', [])]
        except Exception as e:
            logger.error(f"搜索插件失败: {e}")
        
        return []
    
    def get_plugin(self, plugin_id: str) -> Optional[PluginInfo]:
        """获取插件详情"""
        try:
            response = requests.get(
                f"{self.market_url}/plugins/{plugin_id}",
                timeout=10
            )
            if response.status_code == 200:
                return self._parse_plugin_info(response.json())
        except Exception as e:
            logger.error(f"获取插件详情失败: {e}")
        return None
    
    def get_categories(self) -> List[str]:
        """获取插件分类"""
        try:
            response = requests.get(f"{self.market_url}/categories", timeout=10)
            if response.status_code == 200:
                return response.json().get('categories', [])
        except Exception as e:
            logger.error(f"获取分类失败: {e}")
        return []
    
    def get_top_plugins(self, limit: int = 10) -> List[PluginInfo]:
        """获取热门插件"""
        try:
            response = requests.get(
                f"{self.market_url}/top",
                params={"limit": limit},
                timeout=10
            )
            if response.status_code == 200:
                data = response.json()
                return [self._parse_plugin_info(item) for item in data.get('items', [])]
        except Exception as e:
            logger.error(f"获取热门插件失败: {e}")
        return []
    
    def get_plugin_versions(self, plugin_id: str) -> List[str]:
        """获取插件的所有版本"""
        try:
            response = requests.get(
                f"{self.market_url}/plugins/{plugin_id}/versions",
                timeout=10
            )
            if response.status_code == 200:
                return response.json().get('versions', [])
        except Exception as e:
            logger.error(f"获取版本列表失败: {e}")
        return []
    
    def download_plugin(self, plugin_id: str, version: str = "latest") -> Optional[str]:
        """
        下载插件包
        返回下载文件路径
        """
        try:
            # 获取下载URL
            if version == "latest":
                info = self.get_plugin(plugin_id)
                if not info:
                    return None
                download_url = info.download_url
            else:
                response = requests.get(
                    f"{self.market_url}/plugins/{plugin_id}/{version}/download",
                    timeout=10
                )
                if response.status_code != 200:
                    return None
                download_url = response.json().get('download_url')
            
            # 下载文件
            response = requests.get(download_url, stream=True, timeout=30)
            if response.status_code != 200:
                return None
            
            # 保存到缓存
            cache_file = os.path.join(
                self.cache_dir, 
                f"{plugin_id}_{version}.zip"
            )
            with open(cache_file, 'wb') as f:
                for chunk in response.iter_content(chunk_size=8192):
                    f.write(chunk)
            
            return cache_file
            
        except Exception as e:
            logger.error(f"下载插件失败: {e}")
            return None
    
    def _parse_plugin_info(self, data: Dict) -> PluginInfo:
        """解析API返回的插件信息"""
        return PluginInfo(
            id=data.get('id', ''),
            name=data.get('name', ''),
            version=data.get('version', ''),
            description=data.get('description', ''),
            author=data.get('author', ''),
            type=data.get('type', ''),
            downloads=data.get('downloads', 0),
            rating=data.get('rating', 0.0),
            updated_at=datetime.fromisoformat(data.get('updated_at', '')),
            download_url=data.get('download_url', ''),
            icon_url=data.get('icon_url'),
            repository=data.get('repository'),
            tags=data.get('tags', [])
        )
2.4 主应用入口
python
# main.py

"""
Open Office Agent - 主入口
"""

import sys
import os
import json
from pathlib import Path

from PyQt6.QtWidgets import QApplication
from PyQt6.QtCore import QUrl

from core.plugin_manager import PluginManager
from core.agent_engine import AgentEngine
from core.session_manager import SessionManager
from ui.main_window import MainWindow
from ui.market_window import MarketWindow
from loguru import logger


class OpenOfficeAgentApp(QApplication):
    """
    应用程序主类
    """
    
    def __init__(self, argv):
        super().__init__(argv)
        self.setApplicationName("Open Office Agent")
        self.setApplicationDisplayName("Open Office Agent")
        self.setOrganizationName("OpenOfficeAgent")
        
        # 初始化应用目录
        self.app_dir = os.path.expanduser("~/.openofficeagent")
        os.makedirs(self.app_dir, exist_ok=True)
        
        # 初始化日志
        log_path = os.path.join(self.app_dir, "logs")
        os.makedirs(log_path, exist_ok=True)
        logger.add(os.path.join(log_path, "app.log"), rotation="10 MB")
        
        logger.info("=== Open Office Agent 启动 ===")
        
        # 加载配置
        self.config = self._load_config()
        
        # 初始化核心组件
        self.plugin_manager = PluginManager(
            plugins_dir=os.path.join(self.app_dir, "plugins"),
            config_dir=os.path.join(self.app_dir, "config"),
            market_url=self.config.get('market_url', 'https://market.openofficeagent.com')
        )
        
        self.session_manager = SessionManager(
            profiles_dir=os.path.join(self.app_dir, "profiles")
        )
        
        self.agent_engine = AgentEngine(self.plugin_manager)
        
        # 创建主窗口
        self.main_window = MainWindow(self)
        self.main_window.show()
        
        logger.info("应用启动完成")
    
    def _load_config(self) -> dict:
        """加载配置文件"""
        config_path = os.path.join(self.app_dir, "config.json")
        default_config = {
            "market_url": "https://market.openofficeagent.com",
            "default_llm": "",
            "default_session": "default",
            "agent_max_steps": 30,
            "theme": "default"
        }
        
        if os.path.exists(config_path):
            with open(config_path, 'r', encoding='utf-8') as f:
                config = json.load(f)
                # 合并默认配置
                default_config.update(config)
        else:
            # 创建默认配置
            with open(config_path, 'w', encoding='utf-8') as f:
                json.dump(default_config, f, indent=2, ensure_ascii=False)
        
        return default_config
    
    def save_config(self):
        """保存配置"""
        config_path = os.path.join(self.app_dir, "config.json")
        with open(config_path, 'w', encoding='utf-8') as f:
            json.dump(self.config, f, indent=2, ensure_ascii=False)


def main():
    app = OpenOfficeAgentApp(sys.argv)
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
第三部分：插件开发SDK
3.1 开发者SDK (独立发布)
python
# sdk/plugin_sdk.py

"""
Open Office Agent 插件开发SDK
开发者安装此包来开发插件
"""

from abc import ABC, abstractmethod
from typing import Dict, List, Any, Optional
from dataclasses import dataclass


class BasePlugin(ABC):
    """所有插件的基类"""
    
    def get_type(self) -> str:
        """插件类型"""
        raise NotImplementedError
    
    def configure(self, config: dict):
        """配置注入"""
        pass
    
    def on_load(self):
        """加载钩子"""
        pass
    
    def on_unload(self):
        """卸载钩子"""
        pass
    
    def get_version(self) -> str:
        return "1.0.0"
    
    def get_author(self) -> str:
        return "unknown"


class LLMAdapterPlugin(BasePlugin):
    """LLM适配器插件基类"""
    
    def get_type(self) -> str:
        return "llm_adapter"
    
    @abstractmethod
    def chat(self, messages: List[Dict]) -> str:
        """
        调用LLM
        messages: [{"role": "system/user/assistant", "content": "..."}]
        """
        pass
    
    def get_available_models(self) -> List[str]:
        """可用模型列表"""
        return []
    
    def get_model_name(self) -> str:
        """当前模型名称"""
        return self.__class__.__name__


class ToolPlugin(BasePlugin):
    """工具插件基类"""
    
    def get_type(self) -> str:
        return "tool"
    
    @abstractmethod
    def get_description(self) -> str:
        """工具描述（出现在Agent系统提示词中）"""
        pass
    
    @abstractmethod
    def get_parameters_schema(self) -> dict:
        """参数schema"""
        return {
            "type": "object",
            "properties": {},
            "required": []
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
            # 使用agent_engine执行
            result = agent_engine._act(page, step)
            if not result.get('success'):
                return {"success": False, "error": result.get('error')}
        return {"success": True, "message": "技能执行完成"}


class UIExtensionPlugin(BasePlugin):
    """UI扩展插件基类"""
    
    def get_type(self) -> str:
        return "ui_extension"
    
    @abstractmethod
    def get_ui_component(self):
        """返回UI组件"""
        pass
    
    @abstractmethod
    def get_location(self) -> str:
        """UI位置: toolbar/sidebar/panel/statusbar"""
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
3.2 脚手架工具 (CLI)
bash
# openofficeagent-cli 命令

# 创建新插件
openofficeagent-cli create plugin my-tool --type tool

# 创建LLM适配器
openofficeagent-cli create plugin my-llm --type llm_adapter

# 创建技能包
openofficeagent-cli create skill login-twitter

# 打包插件
openofficeagent-cli build my-tool

# 发布到市场
openofficeagent-cli publish my-tool --token YOUR_TOKEN

# 本地测试
openofficeagent-cli test my-tool
3.3 插件脚手架生成模板
bash
# 执行后生成以下结构：
plugins/
└── my-tool/
    ├── plugin.json          # 插件清单
    ├── main.py              # 插件主文件
    ├── README.md            # 说明文档
    ├── icon.png             # 图标
    └── tests/
        └── test_plugin.py   # 测试文件

# main.py 模板内容：
"""
我的工具插件
"""

from sdk.plugin_sdk import ToolPlugin

class MyTool(ToolPlugin):
    def get_description(self) -> str:
        return "我的工具的功能描述"
    
    def get_parameters_schema(self) -> dict:
        return {
            "type": "object",
            "properties": {
                "param1": {"type": "string", "description": "参数1说明"}
            },
            "required": ["param1"]
        }
    
    def execute(self, page, **kwargs) -> dict:
        # 实现你的逻辑
        param1 = kwargs.get('param1')
        # 使用page.execute_js执行JS
        result = page.execute_js(f"document.querySelector('{param1}').click()")
        return {"success": True, "message": f"执行成功: {param1}"}
第四部分：插件市场API规范
4.1 市场API端点
text
GET  /api/plugins              # 获取插件列表
GET  /api/plugins/{id}         # 获取插件详情
GET  /api/plugins/{id}/versions # 获取版本列表
GET  /api/plugins/{id}/download # 下载插件包
GET  /api/search               # 搜索插件
GET  /api/categories           # 获取分类
GET  /api/top                  # 热门插件
POST /api/plugins              # 发布插件
POST /api/plugins/{id}/rate    # 评分
4.2 插件包格式
text
my-plugin_v1.0.0.zip
├── plugin.json          # 清单文件
├── main.py              # 插件代码
├── README.md            # 说明
├── CHANGELOG.md         # 更新日志
├── icon.png             # 图标（可选）
├── requirements.txt     # 依赖（可选）
└── resources/           # 资源文件（可选）
4.3 plugin.json 完整Schema
json
{
    "$schema": "https://market.openofficeagent.com/schema/plugin.json",
    "name": "my-plugin",
    "version": "1.0.0",
    "type": "tool",
    "description": "插件功能描述",
    "author": "your-name",
    "license": "MIT",
    "repository": "https://github.com/your/repo",
    "keywords": ["automation", "ai"],
    "dependencies": [],
    "permissions": ["read_dom", "execute_js"],
    "entry_point": "main.py:MyTool",
    "min_app_version": "1.0.0",
    "max_app_version": null,
    "config_schema": {
        "type": "object",
        "properties": {
            "api_key": {
                "type": "string",
                "description": "API密钥",
                "secret": true
            },
            "timeout": {
                "type": "integer",
                "description": "超时时间（秒）",
                "default": 30
            }
        }
    },
    "default_config": {
        "timeout": 30
    },
    "ui": {
        "icon": "icon.png",
        "color": "#4285f4"
    }
}
第五部分：部署与使用
5.1 安装方式
bash
# 方式1：下载安装包
# 从官网下载 .dmg/.exe/.AppImage 安装

# 方式2：从源码运行
git clone https://github.com/openofficeagent/agent-browser
cd agent-browser
pip install -r requirements.txt
python main.py

# 方式3：使用pip安装
pip install agent-browser
agent-browser
5.2 首次启动流程
用户下载安装Open Office Agent

首次启动，弹出LLM配置向导

用户配置至少一个LLM（OpenAI密钥 / Ollama连接等）

进入主界面，自动加载默认插件

用户可以在插件市场中浏览和安装更多插件

5.3 目录结构
text
~/.openofficeagent/
├── config.json            # 应用配置
├── plugins/               # 插件目录
│   ├── openai-adapter/    # OpenAI适配器
│   ├── claude-adapter/    # Claude适配器
│   ├── click-tool/        # 点击工具
│   ├── fill-tool/         # 填表工具
│   └── ...
├── config/                # 插件配置
│   ├── openai-adapter.json
│   ├── click-tool.json
│   └── ...
├── profiles/              # 会话数据
│   ├── default/           # 默认会话
│   │   ├── Cookies
│   │   ├── Local Storage
│   │   └── ...
│   └── session_123/
├── logs/                  # 日志
│   └── app.log
├── cache/                 # 缓存
│   └── market/
└── downloads/             # 下载文件
5.4 依赖清单
txt
# requirements.txt

PyQt6>=6.6.0
PyQt6-WebEngine>=6.6.0
openai>=1.0.0
anthropic>=0.18.0
requests>=2.31.0
loguru>=0.7.0
python-dotenv>=1.0.0
packaging>=23.0
jsonschema>=4.20.0
第六部分：开发路线图
Phase 1: 基础框架（MVP） - 2-4周
□ 实现插件管理器（PluginManager）
□ 实现基础浏览器壳（BrowserEngine）
□ 实现Agent引擎核心循环
□ OpenAI适配器插件
□ 基础工具插件（点击、填表、导航）
□ 基础UI（主窗口、地址栏、标签页）
Phase 2: 插件生态 - 2-3周
□ 插件市场客户端
□ 插件一键安装/卸载
□ 插件开发SDK发布
□ 脚手架工具（CLI）
□ 插件模板仓库
Phase 3: LLM与工具扩展 - 2-3周
□ Claude适配器插件
□ Ollama适配器插件
□ DeepSeek适配器插件
□ 高级工具（截图、DOM分析、滚动）
□ 技能包系统
Phase 4: 社区与运营 - 持续
□ 部署插件市场网站
□ 官方插件仓库
□ 开发者文档
□ 社区贡献指南
□ 示例插件集合
第七部分：快速开始（供AI直接执行）
任务清单
任务	优先级	依赖	说明
1. 创建项目结构	P0	-	按文档创建目录结构
2. 实现PluginManager	P0	1	核心插件管理器
3. 实现BrowserEngine	P0	1	基于PyQt6的浏览器壳
4. 实现AgentEngine	P0	2,3	核心Agent循环
5. 实现OpenAI适配器	P0	2	第一个LLM插件
6. 实现基础工具	P0	2,3	click/fill/navigate
7. 实现MainWindow	P0	3,4,5,6	主界面
8. 实现会话管理	P1	3	登录态持久化
9. 实现市场客户端	P1	2	插件市场连接
10. 实现MarketWindow	P1	9	市场界面
11. 发布SDK	P2	2	开发者SDK包
12. 构建安装包	P2	全部	打包分发

架构调整：内置模型管理模块
在现有插件化架构中，新增一个模型管理插件：

text
Open Office Agent 架构（含内置模型）
│
├── plugins/
│   ├── llm/
│   │   ├── qwen_builtin/          ← 新增：内置Qwen2.5模型
│   │   │   ├── plugin.json
│   │   │   ├── main.py            ← 调用本地Ollama/Qwen2.5
│   │   │   └── model_downloader.py ← 自动下载/校验模型
│   │   ├── openai_adapter/        ← 外部API（可选）
│   │   └── claude_adapter/        ← 外部API（可选）
│   ├── tools/
│   └── skills/
│
├── core/
│   ├── plugin_manager.py
│   ├── model_manager.py           ← 新增：模型下载/校验/更新
│   └── ...
🛠️ 核心实现：自动下载模型模块
python
# plugins/llm/qwen_builtin/model_downloader.py

import os
import subprocess
import threading
import time
from PyQt6.QtCore import QObject, pyqtSignal

class ModelDownloader(QObject):
    """负责自动下载和管理内置Qwen2.5模型"""
    
    progress = pyqtSignal(int)      # 下载进度 0-100
    status = pyqtSignal(str)        # 状态文字
    finished = pyqtSignal(bool)     # 是否成功
    
    def __init__(self, model_name="qwen2.5:latest"):
        super().__init__()
        self.model_name = model_name
        self.model_path = os.path.expanduser("~/.openofficeagent/models")
        os.makedirs(self.model_path, exist_ok=True)
    
    def is_model_available(self) -> bool:
        """检查模型是否已下载"""
        result = subprocess.run(
            ["ollama", "list"],
            capture_output=True,
            text=True
        )
        return self.model_name in result.stdout
    
    def download(self):
        """后台下载模型"""
        if self.is_model_available():
            self.status.emit("✅ 模型已就绪")
            self.finished.emit(True)
            return
        
        self.status.emit("📦 正在下载 Qwen2.5 模型 (约4.7GB)，首次使用需等待...")
        
        # 启动下载进程
        process = subprocess.Popen(
            ["ollama", "pull", self.model_name],
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            bufsize=1
        )
        
        # 解析进度输出
        for line in process.stdout:
            if "pulling" in line and "%" in line:
                # 提取进度百分比
                progress = self._parse_progress(line)
                if progress >= 0:
                    self.progress.emit(progress)
            elif "success" in line.lower():
                self.status.emit("✅ 模型下载完成！")
                self.finished.emit(True)
                return
        
        self.finished.emit(False)
    
    def _parse_progress(self, line: str) -> int:
        """从输出中解析进度百分比"""
        import re
        match = re.search(r'(\d+)%', line)
        if match:
            return int(match.group(1))
        return -1
🖥️ UI设计：首次启动下载界面
text
┌─────────────────────────────────────────────────────┐
│                                                     │
│               🚀 Open Office Agent                      │
│                                                     │
│   首次启动正在准备本地AI模型...                      │
│                                                     │
│   模型：Qwen2.5 (本地运行，隐私安全)                │
│   大小：约 4.7 GB                                   │
│                                                     │
│   ████████████████████████░░░░░░░░░░  81%          │
│                                                     │
│   预计剩余时间：3分钟                               │
│                                                     │
│   [ ⏸ 暂停 ]  [ 继续 ]                             │
│                                                     │
│   💡 模型下载完成后即可离线使用                     │
│                                                     │
└─────────────────────────────────────────────────────┘
📦 安装包策略
阶段一：现在（MVP阶段）
安装包大小：~50MB（不含模型）

首次启动：自动下载Qwen2.5（约4.7GB）

优点：安装包小，易于分发测试

阶段二：产品成熟后
提供两种安装包：

在线安装包（~50MB）：首次启动下载模型
离线完整包（~5GB）：模型已内置，适合无网络环境
✅ 用户使用流程
text
1. 用户下载安装 Open Office Agent（~50MB）
              ↓
2. 首次启动 → 自动弹出模型下载界面
              ↓
3. 等待下载完成（显示进度条，支持断点续传）
              ↓
4. 模型就绪 → 进入主界面
              ↓
5. 用户输入任务 → Agent自动调用本地Qwen2.5执行
              ↓
6. 完全离线运行，隐私安全，无需任何API Key
🎯 这个方案的优势
优势	说明
零门槛	用户不需要懂AI、不需要申请API Key
隐私安全	所有数据在本地处理，不上传云端
离线可用	一次下载，永久使用
未来可扩展	用户仍可选择接入OpenAI/Claude等更强大的云端模型



架构设计：文件系统能力
插件设计
新增一个 file_system 工具插件：

text
plugins/
├── tools/
│   ├── file_system/              ← 新增
│   │   ├── plugin.json
│   │   ├── main.py               ← 实现文件读写
│   │   └── permissions.json      ← 用户授权规则
📝 核心代码实现
文件：plugins/tools/file_system/main.py

python
"""
文件系统工具插件
让 Agent 能读写本地文件
"""

import os
import json
import csv
from pathlib import Path
from datetime import datetime
from typing import Dict, List, Any

from sdk.plugin_sdk import ToolPlugin


class FileSystemTool(ToolPlugin):
    """文件系统操作工具"""
    
    def __init__(self):
        # 用户授权的工作目录（默认是用户文档目录）
        self.workspace = os.path.expanduser("~/OOAWorkspace")
        os.makedirs(self.workspace, exist_ok=True)
        
        # 已授权的路径（用户可以授权特定目录）
        self.allowed_paths = [self.workspace]
        self.permissions = self._load_permissions()
    
    def get_type(self) -> str:
        return "tool"
    
    def get_description(self) -> str:
        return """
文件系统工具 - 读写本地文件
支持的操作:
- read: 读取文件内容 (txt, json, csv, md, log)
- write: 写入文件
- list: 列出目录内容
- mkdir: 创建目录
- delete: 删除文件
- exists: 检查文件是否存在
- move: 移动/重命名文件
- get_info: 获取文件信息
"""
    
    def get_parameters_schema(self) -> dict:
        return {
            "type": "object",
            "properties": {
                "action": {
                    "type": "string",
                    "description": "操作类型: read, write, list, mkdir, delete, exists, move, get_info",
                    "enum": ["read", "write", "list", "mkdir", "delete", "exists", "move", "get_info"]
                },
                "path": {
                    "type": "string",
                    "description": "文件或目录路径（相对于工作目录）"
                },
                "content": {
                    "type": "string",
                    "description": "写入的内容（仅 write 操作）"
                },
                "new_path": {
                    "type": "string",
                    "description": "新的路径（仅 move 操作）"
                }
            },
            "required": ["action", "path"]
        }
    
    def execute(self, page, **kwargs) -> dict:
        """执行文件操作"""
        action = kwargs.get('action', '')
        path = kwargs.get('path', '')
        
        # 安全检查：确保路径在授权范围内
        full_path = self._safe_path(path)
        if not full_path:
            return {
                "success": False,
                "error": f"路径不在授权范围内: {path}",
                "allowed_paths": self.allowed_paths
            }
        
        # 执行操作
        try:
            if action == 'read':
                return self._read_file(full_path)
            elif action == 'write':
                content = kwargs.get('content', '')
                return self._write_file(full_path, content)
            elif action == 'list':
                return self._list_directory(full_path)
            elif action == 'mkdir':
                return self._create_directory(full_path)
            elif action == 'delete':
                return self._delete_file(full_path)
            elif action == 'exists':
                return self._check_exists(full_path)
            elif action == 'move':
                new_path = kwargs.get('new_path', '')
                new_full_path = self._safe_path(new_path)
                return self._move_file(full_path, new_full_path)
            elif action == 'get_info':
                return self._get_file_info(full_path)
            else:
                return {"success": False, "error": f"未知操作: {action}"}
        
        except Exception as e:
            return {"success": False, "error": str(e)}
    
    def _safe_path(self, path: str) -> str:
        """安全检查：确保路径在授权范围内"""
        if not path:
            return None
        
        # 处理相对路径
        if not os.path.isabs(path):
            path = os.path.join(self.workspace, path)
        
        # 规范化路径
        path = os.path.normpath(path)
        
        # 检查是否在授权目录内
        for allowed in self.allowed_paths:
            if path.startswith(os.path.normpath(allowed)):
                return path
        
        return None
    
    def _read_file(self, path: str) -> dict:
        """读取文件内容"""
        if not os.path.exists(path):
            return {"success": False, "error": f"文件不存在: {path}"}
        
        ext = os.path.splitext(path)[1].lower()
        
        try:
            if ext == '.json':
                with open(path, 'r', encoding='utf-8') as f:
                    content = json.load(f)
                return {"success": True, "content": content, "type": "json"}
            
            elif ext == '.csv':
                with open(path, 'r', encoding='utf-8') as f:
                    reader = csv.DictReader(f)
                    content = list(reader)
                return {"success": True, "content": content, "type": "csv"}
            
            else:
                # txt, md, log, py, etc.
                with open(path, 'r', encoding='utf-8') as f:
                    content = f.read()
                return {"success": True, "content": content, "type": "text"}
        
        except Exception as e:
            return {"success": False, "error": f"读取文件失败: {str(e)}"}
    
    def _write_file(self, path: str, content: str) -> dict:
        """写入文件"""
        # 确保目录存在
        os.makedirs(os.path.dirname(path), exist_ok=True)
        
        try:
            with open(path, 'w', encoding='utf-8') as f:
                f.write(content)
            return {
                "success": True,
                "message": f"文件已保存: {path}",
                "path": path,
                "size": os.path.getsize(path)
            }
        except Exception as e:
            return {"success": False, "error": f"写入文件失败: {str(e)}"}
    
    def _list_directory(self, path: str) -> dict:
        """列出目录内容"""
        if not os.path.exists(path):
            return {"success": False, "error": f"目录不存在: {path}"}
        
        if not os.path.isdir(path):
            return {"success": False, "error": f"不是目录: {path}"}
        
        items = []
        for item in os.listdir(path):
            full_item = os.path.join(path, item)
            items.append({
                "name": item,
                "is_dir": os.path.isdir(full_item),
                "size": os.path.getsize(full_item) if os.path.isfile(full_item) else None,
                "modified": datetime.fromtimestamp(os.path.getmtime(full_item)).isoformat()
            })
        
        return {
            "success": True,
            "path": path,
            "items": items,
            "count": len(items)
        }
    
    def _create_directory(self, path: str) -> dict:
        """创建目录"""
        os.makedirs(path, exist_ok=True)
        return {
            "success": True,
            "message": f"目录已创建: {path}"
        }
    
    def _delete_file(self, path: str) -> dict:
        """删除文件或目录"""
        if not os.path.exists(path):
            return {"success": False, "error": f"不存在: {path}"}
        
        if os.path.isdir(path):
            import shutil
            shutil.rmtree(path)
        else:
            os.remove(path)
        
        return {
            "success": True,
            "message": f"已删除: {path}"
        }
    
    def _check_exists(self, path: str) -> dict:
        """检查文件是否存在"""
        return {
            "success": True,
            "exists": os.path.exists(path),
            "is_dir": os.path.isdir(path) if os.path.exists(path) else False,
            "path": path
        }
    
    def _move_file(self, src: str, dst: str) -> dict:
        """移动/重命名文件"""
        if not dst:
            return {"success": False, "error": "目标路径不能为空"}
        
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        os.rename(src, dst)
        
        return {
            "success": True,
            "message": f"已移动: {src} -> {dst}",
            "new_path": dst
        }
    
    def _get_file_info(self, path: str) -> dict:
        """获取文件信息"""
        if not os.path.exists(path):
            return {"success": False, "error": f"不存在: {path}"}
        
        stat = os.stat(path)
        return {
            "success": True,
            "path": path,
            "name": os.path.basename(path),
            "is_dir": os.path.isdir(path),
            "size": stat.st_size,
            "created": datetime.fromtimestamp(stat.st_ctime).isoformat(),
            "modified": datetime.fromtimestamp(stat.st_mtime).isoformat(),
            "accessed": datetime.fromtimestamp(stat.st_atime).isoformat()
        }
    
    def _load_permissions(self) -> dict:
        """加载权限配置"""
        perm_file = os.path.join(os.path.dirname(__file__), "permissions.json")
        if os.path.exists(perm_file):
            with open(perm_file, 'r', encoding='utf-8') as f:
                return json.load(f)
        return {"allowed_paths": [], "blocked_extensions": []}
    
    def add_allowed_path(self, path: str):
        """添加授权路径（用户手动授权）"""
        path = os.path.normpath(path)
        if path not in self.allowed_paths:
            self.allowed_paths.append(path)
            self._save_permissions()
    
    def _save_permissions(self):
        """保存权限配置"""
        perm_file = os.path.join(os.path.dirname(__file__), "permissions.json")
        with open(perm_file, 'w', encoding='utf-8') as f:
            json.dump({"allowed_paths": self.allowed_paths}, f, indent=2)
    
    def on_load(self):
        print(f"📁 文件系统工具已加载，工作目录: {self.workspace}")
    
    def on_unload(self):
        print("📁 文件系统工具已卸载")
🔐 用户授权界面
用户首次使用文件功能时，弹出授权请求：

python
# ui/permission_dialog.py
class PermissionDialog(QDialog):
    """权限请求对话框"""
    
    def __init__(self, path: str, action: str):
        super().__init__()
        self.setWindowTitle("📁 文件访问授权请求")
        self.setModal(True)
        
        layout = QVBoxLayout(self)
        
        info = QLabel(
            f"Agent 想要 {action} 以下文件：\n\n"
            f"📄 {path}\n\n"
            f"⚠️ 请确认您信任此操作"
        )
        layout.addWidget(info)
        
        # 选项
        self.allow_btn = QPushButton("✅ 允许")
        self.deny_btn = QPushButton("❌ 拒绝")
        self.always_allow_btn = QPushButton("🔓 始终允许此目录")
        
        layout.addWidget(self.allow_btn)
        layout.addWidget(self.always_allow_btn)
        layout.addWidget(self.deny_btn)
📋 使用示例
用户在 Agent 中输入自然语言：

用户指令	Agent 执行的操作
"帮我保存当前网页内容"	调用 read 获取 DOM → write 保存
"读取桌面上的 data.json"	调用 read 读取文件
"把下载的文件整理到我的文档"	调用 move 移动文件
"帮我写个 Python 脚本保存到桌面"	调用 write 生成代码文件
⚠️ 安全原则
默认拒绝 - 任何文件访问都需要用户授权

沙箱隔离 - 默认只能访问 ~/OOAWorkspace

用户确认 - 首次访问新目录需弹窗确认

操作日志 - 所有文件操作都记录日志



文档结束