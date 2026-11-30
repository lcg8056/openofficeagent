# Open Office Agent（OOA）· 插件生态仓库（开源层）

[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)

**Open Office Agent（OOA，中文名：开源办公助手）** 是给办公室白领的**网页效率工作台**：
很多工作必须在网页上完成，却充满了机械性重复点击——查系统、填表格、传文件、批量下载。
OOA 让 AI Agent 替你做这些事：一句话描述目标，Agent 自己打开网页、点击、填写、提取、保存。
驾驶舱霓虹 UI · 插件化架构 · 本地 LLM 兜底 · 一切插件皆由开源项目组装。

> ⚠️ 本仓库是 OOA 的 **开源层（插件生态）**。
> 完整应用（含核心 Agent 引擎、官方后台、会员系统）通过官方安装包分发：
> **请到 [官网/Releases](https://github.com/lcg8056/openofficeagent/releases) 下载 `OOA-Setup-*.exe` 一键安装**。

## 本仓库包含什么（MIT 开源）

| 目录 | 说明 |
|---|---|
| `sdk/` | **插件开发 SDK**（`plugin_base.py` 基类）——写插件从这里开始 |
| `plugins/` | 45+ 内置插件源码（工具/技能/LLM 适配），是最好的开发教材 |
| `market/` | 插件市场服务器（零依赖 HTTP API，可独立部署） |
| `community/` | 内嵌社区服务端（FlaskBB 论坛引擎集成） |
| `docs/` | 用户文档站源码（mkdocs + Material） |
| `installer/` | 一键安装与打包配置 |
| `examples/` | 示例插件 |
| `core/plugin_manager.py` | 插件加载器（生态基础设施） |

## 环境唯一运行入口（重要）

本项目依赖较多且对版本敏感，**唯一运行入口是项目级虚拟环境 `.venv`**，不要用系统 Python 直接跑
（系统 Python 常缺 playwright/openai/loguru 等包，换会话/换人/换机即瘫痪）。

```bash
# 首次：用 Python 3.12 建虚拟环境（仅一次）
py -3.12 -m venv .venv
# Windows 后续所有 Python 命令都走这里：
.venv\Scripts\python.exe -m pip install -r requirements.txt
.venv\Scripts\python.exe run_headless.py --check     # 环境自检，应输出 PASS
.venv\Scripts\python.exe run_headless.py "<任务描述>"  # 跑无头 Agent
```

`run_headless.py --check` 在检测到非 `.venv` 解释器时会打印显著警告。依赖清单以 `requirements.txt`
为准，新增依赖后请同步更新该文件，保证 `pip freeze` 与清单对账零缺项。

### 已知环境例外：misaka（仅影响内嵌社区）

`requirements.txt` 中的 `misaka>=2.1.1` 是内嵌社区引擎 FlaskBB 的 Markdown 依赖，**不属于 Agent 主链路**
（无头 Agent / GUI / HTTP 服务 / 浏览器自动化均不依赖它）。在 Python 3.12 且未安装 MSVC C++ 构建工具的
Windows 机器上，`pip install -r requirements.txt` 会因该包只有源码包、无预编译 wheel 而报
`Failed building wheel for misaka` 并使整批安装中断。

处理方式二选一：

1. 安装 [Visual Studio Build Tools（C++ 桌面开发工作负载）](https://visualstudio.microsoft.com/visual-cpp-build-tools/) 后重跑安装，即可补齐；
2. 若暂不使用内嵌社区功能，可分批安装其余依赖、跳过 misaka/flaskbb，Agent 主链路不受影响。

其余依赖（含 playwright / openai / loguru / easyocr / trafilatura 等）均能正常安装，对账零缺项。

## 快速开始：开发你的第一个插件

```bash
git clone https://github.com/lcg8056/openofficeagent.git
cd openofficeagent
py -3.12 -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements.txt
```

在 `plugins/tools/my_tool/` 下创建两个文件：

**plugin.json**
```json
{
    "name": "my_tool",
    "version": "1.0.0",
    "type": "tool",
    "description": "我的第一个插件",
    "entry_point": "main.py:MyTool"
}
```

**main.py**
```python
from sdk.plugin_base import ToolPlugin


class MyTool(ToolPlugin):
    def get_name(self): return "my_tool"
    def get_version(self): return "1.0.0"
    def get_description(self): return "示例插件：回显文本"
    def execute(self, page, **kwargs):
        return {"success": True, "message": f"收到: {kwargs.get('text', '')}"}
```

详见 [插件开发指南](docs/plugin-development.md)。

## 插件市场部署（独立）

```bash
python market/server.py --port 8765
# GET  http://127.0.0.1:8765/api/plugins         列表
# GET  http://127.0.0.1:8765/api/search_semantic 语义检索
# POST /api/plugins                               上传（zip / multipart）
```

完整 API 见 [docs/market.md](docs/market.md)。

## 发布插件到市场

```bash
curl -X POST http://127.0.0.1:8765/api/plugins \
     -H "Content-Type: application/zip" \
     -H "X-Filename: my_tool.zip" -H "X-Author: yourname" \
     --data-binary @my_tool.zip
```

上传后进入**待审核**，管理员审核通过后对全部用户可见（下载统计/评分自动生效）。

## 开源策略

本项目采用 **Open Core 分层**（参考 Chrome/Chromium、VS Code）：

| 层 | 内容 | 许可 |
|---|---|---|
| 🟢 开源层（本仓库） | SDK / 插件 / 市场 / 文档 / 社区 | MIT |
| 🔴 商业层（随安装包） | 核心 Agent 引擎 / 官方后台 / 会员订阅 / AutoOps | 闭源 |

- **开源层换生态**：插件开发者贡献能力，市场网络效应成为护城河
- **商业层保壁垒**：核心编排策略与运营系统不公开，保障可持续运营
- **用户无感**：安装即用，LLM 自动兜底，插件三级兜底全自动

完整业务闭环与分发架构：`docs/business-closed-loop-and-open-source-strategy.md`

## 贡献

欢迎贡献插件、文档与市场改进！见 [CONTRIBUTING.md](CONTRIBUTING.md)。

## 许可证

[MIT](LICENSE) © Open Office Agent Team（第三方组件保留各自许可证，见 docs/plugins.md）
