---
hide:
  - toc
---

# 🛠️ Open Office Agent — 告别机械性网页点击

> **一句话介绍**：给办公室白领的**个人网页效率工作台**。
> 很多工作必须在网页上完成，却充满机械性重复点击（查系统、填表格、传文件、反复下载）。
> 你一句话描述目标，Agent 自己打开网页、点击、填写、提取、保存，把结果交给你。

!!! warning "🔴 最高原则：真人助手，绝不碰不合规不合法事项"
    OOA 代替真人完成**一次**网页操作，速度、轨迹、判断都以真人为基准。**不做批量、不用 API 替代 UI、不碰风控对抗、不做无人值守循环、不碰违法违规内容**。只有验证码 / 扫码 / 支付 / 实名等环节需要你本人动手。更多说明请阅读：[不可协商的红线](COMPLIANCE-REDLINES.md)。

<div class="grid cards" markdown>

- :material-robot: **AI Agent 引擎**
    网页操作工作台 + Agent 循环（观察 → 思考 → 行动），支持本地 Ollama 与 OpenAI / DeepSeek / Claude 等多 LLM。

- :material-cog-outline: **一切皆插件**
    45+ 内置工具插件，全部由成熟开源项目拼装（browser-use、Playwright、chromadb、Whisper…），可热加载第三方插件。

- :material-bolt: **插件即时代工**
    Agent 缺能力自动检索市场；市场无匹配则用你的 LLM 现场生产插件并上架，循环自愈。

- :material-account-multiple: **个性化与记忆**
    用户偏好、凭据加密存储、永久记忆、跨设备同步，让 AI 越来越懂你。

- :material-web: **内嵌社区**
    社区论坛直接内嵌在工作台标签页里，不跳出应用，粘性更强。

- :material-currency-cny: **会员与订阅**
    免费 / 基础 / 专业 / 企业四级，Stripe Billing 订阅管理。

- :material-rocket-launch: **一键安装**
    双击安装包 → 下一步 → 完成。Ollama 本地模型、依赖、浏览器内核全自动补齐，零命令行。

</div>

## 它能做什么？

| 场景 | 你只需要说 |
|---|---|
| 网页搜索 | "搜索 Python 教程，把前 5 条链接存成文件" |
| 信息提取 | "打开这篇文章，提取正文，去掉广告，转成 Markdown" |
| 自动化操作 | "用 browser-use 登录微博并查看首页" |
| 数据整理 | "把这个页面上的表格读出来存成 Excel" |
| 文档生成 | "把会议记录生成 Word / PDF" |
| 定时任务 | "每天早上 8 点检查我的 RSS 并汇总" |
| 知识库 | "把这份文档加入知识库，之后问我都能答" |
| 语音 | "把这段录音转成文字" / "把这篇文章读给我听" |

!!! tip "为什么选 Open Office Agent？"

    - **一切皆插件**：功能全部用开源项目拼装，不重复造轮子，插件市场可扩展
    - **本地优先**：Ollama 本地模型，隐私安全，可完全离线
    - **一站式**：浏览器、Agent、文件、知识库、社区、管理后台全在一体
    - **傻瓜式安装**：无需接触命令行，双击即可用

## 快速上手

```bash
# 1. 下载安装包：OpenOfficeAgent-Setup-x.x.x.exe（或从源码运行）
# 2. 双击安装 → 完成 → 自动启动
# 3. 首次启动向导：一键安装本地模型 / 选择云端 LLM
# 4. 在地址栏输入任务，回车，AI 开始干活
```

或者从源码运行：

```bash
pip install -r requirements.txt
python main.py
```

详见 [快速开始](quickstart.md) 与 [一键安装](quickstart/one-click-install.md)。

## 开源组装原则

本项目核心能力**全部复用 GitHub / PyPI 成熟开源项目**，只写薄薄的胶水插件接入统一插件系统：

- [browser-use](https://github.com/browser-use/browser-use) · [Playwright](https://github.com/microsoft/playwright) — AI 浏览器 Agent
- [chromadb](https://github.com/chroma-core/chroma) — 本地语义知识库
- [FlaskBB](https://github.com/flaskbb/flaskbb) — 内嵌社区论坛
- [Flask-Admin](https://github.com/flask-admin/flask-admin) — 官方管理后台
- [Ollama](https://github.com/ollama/ollama) — 本地大模型引擎
- [PyInstaller](https://github.com/pyinstaller/pyinstaller) + [Inno Setup](https://github.com/jrsoftware/issrc) — 一键打包安装
- 以及 trafilatura、Whisper、easyocr、edge-tts、duckdb、Stripe… 共 **46+ 开源组件**

完整清单见 [内置插件清单](plugins.md)。

