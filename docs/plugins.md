# 内置插件清单

所有插件随源码打包在 `plugins/` 目录，安装后自动发现并加载，**无需额外安装**。
可通过 🛒 市场安装第三方插件，或按 [插件开发指南](plugin-development.md) 自研。

### 市场安装安全（2026-12-06）

市场插件一律 fail-closed，下载后先验再落地：

- 市场元数据必须提供 `sha256` 与 Ed25519 `signature`（或 `signature_url`），只接受 HTTPS 下载地址；
- 公钥只从本机 `OOA_PLUGIN_PUBLIC_KEY` / `config.security.plugin_public_key` /
  `installer/plugin_public_key.pem`（缺省回退升级公钥）读取，绝不从插件包里取；
- 校验 Zip Slip、符号链接、文件数（≤500）与解压体积（≤50MB）；
- `plugin.json` 的 `permissions` 必须落在已知清单内；`send_message` / `publish` /
  `arbitrary_sql` / `system_control` 等敏感权限拒绝自动安装，需人工审核后手动安装；
- 先解压到暂存目录，验证通过的 manifest 才原子替换；加载失败自动回滚旧版本，
  失败原因写入 `PluginManager.last_install_error`，不再谎报成功。

内置插件不走市场安装路径，存量插件不会被一刀切禁用。验收：
`tools/smoke/verify_plugin_install_security_1206.py`。

## 🧠 LLM 适配器（1）

| 插件 | 说明 |
|---|---|
| `llm_adapter` | 多 LLM：Ollama（本地）/ OpenAI / DeepSeek / Claude，统一接口可切换 |

## 🛠️ 工具（41）

| 插件 | 能力 | 组装来源 |
|---|---|---|
| `click_tool` | 点击页面元素 | 自研 |
| `fill_tool` | 在输入框填入内容（自动触发 input/change 事件） | 自研 |
| `navigate_tool` | 导航到 URL | 自研 |
| `read_tool` | 读取页面：文本 / 交互元素 / HTML / 快照 / 标题 / URL | 自研 |
| `content_tool` | 高质量正文提取（去除导航广告）/ Markdown / 元数据 | trafilatura + readability + markdownify |
| `search_tool` | 网页搜索：百度 / 必应 / 谷歌 | 自研 |
| `file_system` | 读写本地磁盘文件（权限沙箱） | 自研 |
| `clipboard_tool` | 复制粘贴上传：剪贴板读写 / 粘贴 / 上传文件到网页 | pyperclip |
| `download_tool` | 下载 URL / 保存页面文本 / HTML / 截图 | 自研 |
| `screenshot_tool` | 页面截图保存 | 自研 |
| `scroll_tool` | 页面滚动 | 自研 |
| `playwright_tool` | 无头浏览器：访问 URL / 截图 / 取 HTML / 执行 JS | Playwright |
| `browser_use_tool` | AI 浏览器 Agent：LLM 自主完成复杂网页任务 | browser-use |
| `pdf_tool` | PDF 解析：提取文本 / 搜索 / 表格 / 元数据 | pypdf + pdfplumber |
| `excel_tool` | Excel 读写：读取 / 写入 / 追加 / 工作表 | openpyxl |
| ~~`ocr_tool`~~ | 🔒 已对用户隐藏：与「🧰 能力工具 → 🔍 图片 OCR」的 RapidOCR 重叠且依赖更重，Agent 工具池不再暴露。插件仍在库中可供内部按需调用。图片 OCR 统一用 RapidOCR 面板 | easyocr + pytesseract |
| `crawler_tool` | ⚠️ 存量站内抓取插件；批量 / 并发能力违反现行红线，默认不得用于商业交付 | scrapy + requests |
| `email_tool` | 邮件处理：收件箱列表 / 邮件详情 / 搜索 | imap-tools |
| `speech_tool` | 语音转文字（音频 → 文本） | OpenAI Whisper |
| `tts_tool` | 文字转语音（文本 → mp3，60+ 音色） | Microsoft edge-tts |
| `knowledge_tool` | 本地语义知识库：添加文档 / 语义检索（RAG） | chromadb |
| `doc_tool` | 文档生成：Word / PDF（支持中文） | python-docx + fpdf2 |
| `rss_tool` | RSS 订阅阅读：读取 / 搜索 | feedparser |
| `chart_tool` | 数据可视化：折线 / 柱状 / 饼图 | matplotlib |
| `qrcode_tool` | 二维码生成与识别 | qrcode + pyzbar |
| `database_tool` | 数据库操作：任意 SQL / 查询 / 建表 / 表结构 / 连接任意数据库 | SQLite + SQLAlchemy |
| `scheduler_tool` | 定时任务：定时执行 Agent 指令（秒/分/时/天） | schedule |
| `image_tool` | 图片处理：缩放 / 裁剪 / 旋转 / 转换 / 水印 / 拼接 | Pillow |
| `network_tool` | 网络文件传输：FTP / SFTP / SMB 列目录/下载/上传 | ftplib + paramiko + smbprotocol |
| `preferences_tool` | 用户偏好：读写 YAML 偏好，注入 Agent 决策 | pyyaml |
| `credential_tool` | 凭据安全存储：加密保存密码，自动填充登录表单 | keyring + cryptography |
| `memory_tool` | 永久记忆：记住/回忆信息、任务历史、语义搜索记忆 | SQLite + chromadb |
| `sync_tool` | 跨设备同步：偏好/记忆同步到 Git 远程仓库 | gitpython |
| `analytics_tool` | 分析型数据库：duckdb SQL 分析 / CSV 导入导出 | duckdb |
| `cron_tool` | 高级调度：cron 表达式定时任务 | apscheduler |
| `google_tool` | Google 集成：Gmail 读发 / Calendar 事件 / Drive 文件 | google-api-python-client |
| `notion_tool` | Notion 读写：数据库查询 / 建条目 / 追加内容 / 搜索 | notion-client |
| `email_send_tool` | 发送邮件：SMTP 发送（正文+附件） | smtplib |
| `ssh_tool` | SSH 远程：执行命令 / 上传下载文件 | paramiko |
| `local_ai_tool` | 本地 AI 模型：情感分析 / 分类 / 摘要 / 语义向量（离线） | transformers + sentence-transformers |
| `membership_tool` | 会员等级与订阅管理：四级 + 权益检查 + Stripe Billing | stripe |
| `desktop_uia_tool` | 桌面控件级薄插件（唯一前台窗口：只读控件树 / 唯一控件点击 / 普通文本写入）；并入 desktop_tool 同一 schema 与五闸 | pywinauto + uiautomation |
| `workflow_graph_tool` | 可选工作流编排：白名单模板 → 可审计步骤计划 + HITL 中断；只产计划不执行宿主动作 | langgraph（可选 pip 依赖） |

## 📦 技能包（3）

| 插件 | 说明 |
|---|---|
| `skill_baidu_search` | 百度搜索并保存结果到本地 |
| `skill_weibo_login` | 自动登录微博 |
| `skill_download_images` | 下载当前页面所有图片 |

## 🧩 开源组件清单（46+）

| 开源项目 | 许可证 | 组装进的功能 |
|---|---|---|
| [browser-use](https://github.com/browser-use/browser-use) | Apache 2.0 | AI 浏览器 Agent 框架 |
| [Playwright](https://github.com/microsoft/playwright) | Apache 2.0 | 无头浏览器自动化 |
| [trafilatura](https://github.com/adbar/trafilatura) | Apache 2.0 | 正文/元数据提取 |
| [readability-lxml](https://github.com/buriy/python-readability) | Apache 2.0 | 正文提取 |
| [markdownify](https://github.com/matthewwithanm/python-markdownify) | MIT | HTML → Markdown |
| [pypdf](https://github.com/py-pdf/pypdf) | BSD-3 | PDF 文本/搜索 |
| [pdfplumber](https://github.com/jsvine/pdfplumber) | MIT | PDF 表格 |
| [openpyxl](https://github.com/openpyxl/openpyxl) | MIT | Excel 读写 |
| [easyocr](https://github.com/JaidedAI/EasyOCR) | Apache 2.0 | 深度学习 OCR |
| [pytesseract](https://github.com/madmaze/pytesseract) | Apache 2.0 | Tesseract OCR |
| [scrapy](https://github.com/scrapy/scrapy) | BSD-3 | ⚠️ 存量插件使用（批量能力违反现行红线，不得用于商业交付） |
| [imap-tools](https://github.com/ikvk/imap_tools) | Apache 2.0 | IMAP 邮件 |
| [openai-whisper](https://github.com/openai/whisper) | MIT | 语音转文字 |
| [edge-tts](https://github.com/rany2/edge-tts) | GPL-3 | 文字转语音 |
| [chromadb](https://github.com/chroma-core/chroma) | Apache 2.0 | 本地语义知识库（RAG） |
| [SQLAlchemy](https://github.com/sqlalchemy/sqlalchemy) | MIT | 任意数据库连接 |
| [schedule](https://github.com/dbader/schedule) | MIT | 定时任务 |
| [python-docx](https://github.com/python-openxml/python-docx) | MIT | Word 生成 |
| [fpdf2](https://github.com/py-pdf/fpdf2) | LGPL-3 | PDF 生成 |
| [feedparser](https://github.com/kurtmckee/feedparser) | BSD-2 | RSS 解析 |
| [matplotlib](https://github.com/matplotlib/matplotlib) | PSF | 数据可视化 |
| [qrcode](https://github.com/lincolnloop/python-qrcode) | BSD-3 | 二维码生成 |
| [pyzbar](https://github.com/NaturalHistoryMuseum/pyzbar) | MIT | 二维码识别 |
| [pyperclip](https://github.com/asweigart/pyperclip) | BSD-3 | 系统剪贴板 |
| [Pillow](https://github.com/python-pillow/Pillow) | HPND | 图片处理 |
| [paramiko](https://github.com/paramiko/paramiko) | LGPL-2.1 | SSH/SFTP |
| [smbprotocol](https://github.com/jborean93/smbprotocol) | MIT | SMB 共享 |
| [pyyaml](https://github.com/yaml/pyyaml) | MIT | YAML 用户偏好 |
| [keyring](https://github.com/jaraco/keyring) | MIT | 系统密钥链 |
| [cryptography](https://github.com/pyca/cryptography) | Apache-2.0 / BSD | 凭据加密 |
| [gitpython](https://github.com/gitpython-developers/GitPython) | BSD-3 | 跨设备 Git 同步 |
| [duckdb](https://github.com/duckdb/duckdb) | MIT | 分析型数据库 |
| [apscheduler](https://github.com/agronholm/apscheduler) | MIT | cron 调度 |
| [google-api-python-client](https://github.com/googleapis/google-api-python-client) | Apache 2.0 | Gmail/Calendar/Drive |
| [notion-client](https://github.com/ramnes/notion-sdk-py) | MIT | Notion 读写 |
| [transformers](https://github.com/huggingface/transformers) | Apache 2.0 | 本地模型 |
| [sentence-transformers](https://github.com/UKPLab/sentence-transformers) | Apache 2.0 | 语义向量 |
| [stripe-python](https://github.com/stripe/stripe-python) | MIT | Stripe Billing 订阅管理 |
| [FlaskBB](https://github.com/flaskbb/flaskbb) | BSD-3 | 内嵌社区论坛 |
| [Flask-Admin](https://github.com/flask-admin/flask-admin) | BSD-3 | 官方管理后台框架 |
| [PyInstaller](https://github.com/pyinstaller/pyinstaller) | GPL-2.0（含例外） | 应用打包成独立 exe |
| [Inno Setup](https://github.com/jrsoftware/issrc) | Inno Setup License | Windows 安装向导 |
| [Ollama](https://github.com/ollama/ollama) | MIT | 本地大模型引擎 |
| [PyQt6-WebEngine](https://www.qt.io/) | LGPL | 浏览器壳（GUI 核心） |
