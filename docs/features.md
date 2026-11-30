# 功能演示

Open Office Agent 是"看得见、想得到、动得了"的 AI 浏览器。以下按场景演示核心能力。

## 🤖 AI Agent：一句话完成任务

在地址栏输入自然语言任务，AI 自主完成"观察 → 思考 → 行动"循环：

```
"帮我搜索 Python 异步编程教程，整理前 5 篇的标题和链接，保存成 Markdown 文件"
```

Agent 会：打开搜索引擎 → 输入关键词 → 阅读结果 → 提炼信息 → 写入本地文件 → 汇报结果。

![Agent 执行任务动图](assets/demos/agent-task.gif){ loading=lazy }

!!! tip "实时可视"
    右侧 Agent 面板实时显示思考过程、每一步操作和工具调用，你可以随时看到它在做什么。

## 🌐 网页浏览与内容提取

| 能力 | 示例指令 | 开源组件 |
|---|---|---|
| 正文提取 | "提取当前页面正文，去掉广告" | trafilatura / readability |
| 转 Markdown | "把这篇 HTML 转成 Markdown 存下来" | markdownify |
| 截图 | "截取当前页面保存" | WebEngine |
| PDF 解析 | "提取这份 PDF 的表格" | pypdf + pdfplumber |
| 多页抓取 | "批量抓取这个网站的所有文章链接" | scrapy |

## 🧠 知识库（RAG）

把文档加入本地知识库，之后提问自动关联上下文：

```
"把 docs/ 下的开发文档加入知识库"
"根据知识库回答：插件系统怎么加载插件？"
```

![知识库检索动图](assets/demos/rag-demo.gif){ loading=lazy }

技术栈：chromadb 向量数据库 + 语义检索，完全本地、隐私安全。

## 📁 文件读写与上传

- **读写文件**："读取桌面 data.json" / "把结果保存到 note.txt"
- **剪贴板**："把剪贴板内容粘贴到搜索框"
- **上传文件**："把这个文件上传到页面的上传控件"

## 🛠️ 高级工具集（45+ 插件）

| 分类 | 工具 | 开源组件 |
|---|---|---|
| 浏览器自动化 | browser-use 自主 Agent、Playwright 无头 | browser-use / Playwright |
| 办公文档 | Word / PDF 生成、Excel 读写 | python-docx / fpdf2 / openpyxl |
| OCR / 语音 | 图片文字识别、语音转文字、文字转语音 | easyocr / Whisper / edge-tts |
| 数据 | 任意 SQL、分析型数据库、图表 | SQLAlchemy / duckdb / matplotlib |
| 自动化 | 定时任务、cron 调度 | schedule / apscheduler |
| 网络 | SSH / SFTP / SMB / 邮件收发 | paramiko / smbprotocol / imap-tools / smtplib |
| 个人化 | 偏好、凭据、记忆、跨设备同步 | pyyaml / keyring / gitpython |
| 云服务 | Google（Gmail/Calendar/Drive）、Notion | google-api / notion-client |
| 本地 AI | 情感分析、分类、摘要（离线） | transformers |

![工具面板动图](assets/demos/tools-demo.gif){ loading=lazy }

## 🛒 插件市场

内置插件市场服务端（零依赖 HTTP API），支持：

- 搜索 / 分类 / 热门榜
- **插件上传**（zip 或 multipart）
- **审核流程**（新上传默认待审核，管理员审批后可见）
- **下载统计**与**用户评分聚合**（按用户去重，星级分布）

![插件市场动图](assets/demos/market-demo.gif){ loading=lazy }

## 🌐 内嵌社区

社区论坛直接内嵌在浏览器标签页内（FlaskBB 引擎），不跳出应用：

- 点工具栏 **🌐 社区** 即打开
- 注册 / 发帖 / 回帖，CSRF 保护
- 内置"公告"与"社区交流"板块

## 👥 多用户与记忆系统

- 用户偏好自动注入 Agent 决策（输出格式、语气等）
- 任务完成后**自动记忆**关键信息，下次直接调用
- 凭据用系统密钥链 + Fernet 加密存储
- 偏好/记忆支持跨设备 Git 同步

![记忆系统动图](assets/demos/memory-demo.gif){ loading=lazy }

## 💳 会员与订阅

免费 / 基础 / 专业 / 企业四级，权益由 Agent 自动检查；Stripe Billing 订阅、发票、支付全流程管理，订单自动同步到官方管理后台。

## 🖥️ 官方管理后台

平台级维护（系统 / 功能 / 用户 / 会员 / 订单）：

```
python -m admin.server --port 8766
# 访问 http://127.0.0.1:8766/admin/（默认 admin / admin123）
```

Flask-Admin + Flask + SQLAlchemy 组装，含数据看板（用户/会员/订单/收入统计）。

---

!!! note "截图与动图"
    以上动图为占位示意，实际发布时在 `docs/assets/demos/` 放置真实录屏
    （GIF/WebM）即可自动替换，无需改代码。
