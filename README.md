# Open Office Agent（OOA）· 插件生态仓库（开源层）

[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)

**Open Office Agent（OOA，中文名：开源办公助手）** 是给办公室白领的**网页效率工作台**：
很多工作必须在网页上完成，却充满了机械性重复点击——查系统、填表格、传文件、批量下载。
OOA 让 AI Agent 替你做这些事：一句话描述目标，Agent 自己打开网页、点击、填写、提取、保存。
驾驶舱霓虹 UI · 插件化架构 · 本地 LLM 兜底 · 一切插件皆由开源项目组装。

> ⚠️ 本仓库是 OOA 的 **开源层（插件生态）**。
> 完整应用（含核心 Agent 引擎、官方后台、会员系统）通过官方安装包分发：
> **请到 [官网/Releases](https://github.com/openofficeagent/ooa/releases) 下载 `OOA-Setup-*.exe` 一键安装**。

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

## 快速开始：开发你的第一个插件

```bash
git clone https://github.com/openofficeagent/ooa.git
cd openofficeagent
pip install -r requirements.txt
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
