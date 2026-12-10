# 智能办公代理（智办）· 插件生态仓库（开源层）

> 正式名称：智能办公代理，简称智办；Open Office Agent 为英文历史代号。

[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)

**智能办公代理（智办，英文历史代号 Open Office Agent）** 是**全面智能本地电脑代理 Agent**：
装在用户本地电脑上的多用户终端软件，生态包含驾驶舱主程序与全能管家、智聊等独立项目，
覆盖网页操作、桌面应用、IM 沟通、内容发布等场景，业务形态同时含有人值守与无人值守两类。
一句话描述目标，Agent 自己打开网页、点击、填写、提取、保存。
驾驶舱霓虹 UI · 能力可扩展 · 模型与算力由账号服务提供 · 本地小模型为可选增强。

## 🔴 最高原则：真人助手，绝不碰不合规不合法事项

智办 是**真实个人的本地电脑代理 Agent**——代替真人完成操作，速度、轨迹、判断都以真人为基准。
生态同时含有人值守（如微信代理：屏幕前实时看着、随时急停）与无人值守（本地定时任务、后台工作流）两类业务形态；
**不做批量骚扰、不用 API 替代 UI、不碰风控对抗、不碰灰产、不承诺"保证不被识别"。**
所有能力默认自动；只有验证码 / 扫码 / 支付 / 实名等真人专属环节才需要你本人动手。

### 🔴 第 0 号最高法：智办对话框 = 总指挥 = 唯一用户执行口径

**左侧智办对话框是本软件唯一对话窗口，总指挥是唯一的用户对接与任务派发口径。**
浏览器 / 桌面 / 微信 / 智聊 / 外部代理都只是执行板块，不得接管对话框、不得改变其职能、
不得把对话框任务默认据为己有；右侧当前场景只代表"要办哪类事"，不代表派发目标。
拉起窗口 / 投屏等本机动作归桌面代理单板块执行，不是网页任务、不切浏览器代理页。
这是产品核心，任何把它改成某执行代理附庸 / 入口的改动一律不得合入。
机器可读真源见 `core/agent_constitution.py` 最高法案 S8。

**补充最高法（S10，全能力只增不减）**：这个对话框是全能力 Agent，能力任何时候只能递增；
不得删减、禁用、降配或回退既有能力，也不得缩小判据、绕过回归或改成只读展示器。
机器可读清单是 `core/agent_constitution.py::COMMANDER_CAPABILITIES`，
回归是 `tools/smoke/verify_commander_capability_monotonic_1210.py`。
其中桌面操控的硬能力是 `situation.read` / `situation.understand` / `situation.execute`：
接手桌面任务前读入系统状态与镜像真实画面，转成有界事实注入决策，再走白名单闸门执行并回读；
读不到就如实说没看见，不拿旧帧冒充当前。

**统一运行时编组**：`core/commander_runtime_fabric.py` 把电脑运行数据、桌面态势、板块状态、
执行事件和回执收敛成同一套事件模型；计划复用既有派单真源，执行必须注入宿主 executor，
缺证据不验收。架构详见 [总指挥统一运行时编组](docs/ARCHITECTURE-COMMANDER-RUNTIME-FABRIC.md)。

协同建设者与多用户请务必阅读：[不可协商的红线（最高原则）](docs/COMPLIANCE-REDLINES.md)。
任何功能、插件、文档与该红线冲突，以红线为准。

> ⚠️ 本仓库是 智办的 **开源层（插件生态）**。
> 完整应用（含核心 Agent 引擎、官方后台、会员系统）计划通过正式安装包分发。
>
> **目前状态（如实告知）**：版本单一事实源 `installer/version.json` 为 **1.0.1**。
> [GitHub Releases](https://github.com/lcg8056/openofficeagent/releases) 尚无已发布的安装包，
> 官网也未提供下载入口。当前可运行的方式是**从源码运行**（见下方"环境唯一运行入口"）。
> 本机 `installer/Output/` 里只有未上传、未打 tag 的便携 ZIP，仅供内部测试：
> - `installer/Output/智办-Win64-1.0.0.zip`、`智办-Win64-1.0.1.zip` — 免安装便携版
> - `installer/Output/SHA256SUMS.txt`、`*.zip.sig` — 校验和与签名
>
> `智办-Setup-*.exe` **不存在**：本机未安装 Inno Setup 6，无法生成该产物。
> `tools/smoke/verify_release_readiness.py` 当前 **FAIL**（工作树不干净、缺少 tag `v1.0.1`），
> 发布准入闸门未通过。发布到 Releases 需先让闸门 PASS，再由维护者上传构建产物并附 `SHA256SUMS.txt`。
> 提示：完整依赖较多，PyInstaller 首次构建可能耗时 30–60 分钟。

## 本仓库包含什么（MIT 开源）

| 目录 | 说明 |
|---|---|
| `sdk/` | **插件开发 SDK**（`plugin_base.py` 基类）——写插件从这里开始 |
| `plugins/` | 内置插件源码（工具/技能/LLM 适配，数量随版本变化）——用 `for d in plugins/tools plugins/skills plugins/llm; do ls -d $d/*/ 2>/dev/null \| wc -l; done` 实测，是最好的开发教材 |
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
python market/server.py --port 8765 --token <你的管理令牌>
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
| 🔴 商业层（正式发行版，尚未发布） | 核心 Agent 引擎 / 官方后台 / 会员订阅 / AutoOps | 闭源 |

- **开源层换生态**：插件开发者贡献能力，市场网络效应成为护城河
- **商业层保壁垒**：核心编排策略与运营系统不公开，保障可持续运营
- **用户无感**：登录账号后模型与算力自动可用，能力按需启用；本地小模型仅为可选增强

完整业务闭环与分发架构：`docs/business-closed-loop-and-open-source-strategy.md`

## 贡献

欢迎贡献插件、文档与市场改进！见 [CONTRIBUTING.md](CONTRIBUTING.md)。

## 许可证

[MIT](LICENSE) © 智办团队（第三方组件保留各自许可证，见 docs/plugins.md）
