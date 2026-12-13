# 贡献指南

感谢你愿意为 智办 贡献代码！本项目由开源项目拼装而成，欢迎任何形式的贡献：
报告 Bug、提交功能、改进文档、翻译、测试。

## 行为准则

请保持友善、专业。所有讨论以技术事实为准，对事不对人。

## 🔴 不可协商的红线（提交前必读）

本项目是**真实个人的网页助手**，一切以真人行为为基准。**绝不碰不合规、不合法的事项。**

提交任何插件、技能、动作、配置或文档前，先阅读 [不可协商的红线（最高原则）](docs/COMPLIANCE-REDLINES.md)，逐条核对六条红线：不做批量、不用 API 替代 UI、不碰风控对抗、不做无人值守循环、不做违法违规内容、不夸大能力。

- 命中任何一条的改动不得合入；不得以"效率""商业需要""用户要求"为由放宽。
- 公开层插件必须自包含，不得引入违反红线的依赖或用法（如 HTTP 客户端并发抓取、验证码识别用于破解）。
- 存量能力与红线冲突时按"默认禁用 + 明确标注"处理，不得作为卖点宣传。

## 项目结构速览

```
openofficeagent/
├── main.py               # 应用入口（GUI）
├── core/                 # 核心：插件管理 / Agent 引擎 / 用户 / 历史
├── sdk/                  # 插件 SDK（BasePlugin 等基类）
├── plugins/              # 内置插件（tools / skills / llm / ui）
├── market/               # 插件市场服务端（零依赖 HTTP API）
├── community/            # 内嵌社区（FlaskBB）
├── admin/                # 官方管理后台（Flask-Admin）
├── installer/            # 一键安装 / PyInstaller 打包 / Inno Setup
├── docs/                 # 用户文档站（mkdocs + Material）
└── ui/                   # PyQt6 界面（主窗口 / 向导）
```

## 开发环境

> 🔴 **云端大模型只在服务端配置，开发机不需要、也不允许填 Key / 接口地址 / 模型名。**
> 本地 `config.json` 的 `llm.api_key` 为空是正确状态，不代表"云端大模型没配置"；
> 判断能不能用只看：是否登录 + `gateway.enabled` + 服务端模型白名单（见
> [ARCHITECTURE.md §0·3](ARCHITECTURE.md) 与 [LLM-USAGE-CREDITS-CONTRACT.md](docs/LLM-USAGE-CREDITS-CONTRACT.md)）。

```bash
# 1. 克隆并创建虚拟环境
git clone https://github.com/openofficeagent/ooa.git
cd openofficeagent
python -m venv venv
venv\Scripts\activate            # Windows（Linux/macOS: source venv/bin/activate）

# 2. 安装依赖
pip install -r requirements.txt

# 3. 安装浏览器内核（Playwright）
python -m playwright install chromium

# 4. 运行
python main.py
```

## 如何贡献

### 1. 报告 Bug

- 先搜索 [Issues](https://github.com/openofficeagent/ooa/issues) 是否已存在
- 使用 [Bug 报告模板](.github/ISSUE_TEMPLATE/bug_report.md)
- 尽量附带：版本号、系统环境、复现步骤、日志（`logs/` 或 `~/.openofficeagent/logs/`）

### 2. 提交功能 / 改进

1. **Fork** 本仓库并创建特性分支：`git checkout -b feature/xxx`
2. 编写代码，遵循现有风格（PEP 8，中文注释，loguru 日志）
3. 本地自测通过（至少不破坏现有功能）
4. 提交 PR，描述清楚改动内容与动机

### 3. 开发插件

插件是独立目录，不侵入主程序：

```
plugins/tools/my_tool/
├── plugin.json   # name/version/type/description/entry_point
└── main.py       # 继承 sdk.plugin_base.ToolPlugin
```

详见 [插件开发指南](docs/plugin-development.md)。写完可发布到 [插件市场](docs/market.md)。

### 4. 改进文档

文档站源码在 `docs/`（mkdocs + Material）：

```bash
pip install mkdocs mkdocs-material
mkdocs serve        # 本地预览 http://127.0.0.1:8000
```

## 代码规范

- Python 3.10+，PEP 8
- 插件必须实现 `get_name()` / `get_version()` / `get_description()`
- 工具返回 `{"success": bool, ...}` 结构
- 敏感数据（凭据）必须走 `credential_tool` 加密存储，禁止明文落盘
- 新增功能尽量以"插件"形式实现，保持主程序薄

## 测试

- 本项目以手工验证 + 内置脚本测试为主（沙箱限制较多）
- 提交前至少运行：
  ```bash
  python -m py_compile core/plugin_manager.py core/agent_engine.py ui/main_window.py
  python market/_test_market.py        # 市场 API 端到端测试
  ```

## 提交信息规范

```
feat: 新增 xxx 插件
fix: 修复 xxx 问题
docs: 更新文档
refactor: 重构 xxx
test: 添加测试
```

## PR 流程

1. 从 `main` 拉最新代码，解决冲突
2. PR 标题简明描述改动
3. 在描述中说明：改了什么、为什么、如何验证
4. 等待 review，根据反馈修改

## 路线图

见 [docs/进化路线图](docs/Agent%20Browser%20进化路线图：个人%20Agent%20操作系统.md)：
个人 Agent 操作系统方向（duckdb 分析、cron 调度、Google/Notion 集成、SSH、本地 AI 等已落地）。

感谢你的贡献！🎉
