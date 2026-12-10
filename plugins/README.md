# 📦 智办 内置插件清单

所有插件随源码打包在 `plugins/` 目录，安装 智办 后自动发现并加载，**无需额外安装**。
用户可通过「🛒 市场」安装更多第三方插件，或自行开发新插件。

> 🧩 **开源组装原则**：本项目核心能力大量复用 GitHub/PyPI 成熟开源项目
> （browser-use、Playwright、trafilatura、Whisper、chromadb、scrapy 等），
> 只写薄薄的胶水插件把它们接入插件系统，见下方「开源组件清单」。

## 插件总览（47 个）

### 🧠 LLM 适配器（1）
| 插件 | 说明 |
|---|---|
| `llm_adapter` | 多 LLM：Ollama（本地）/ OpenAI / DeepSeek / Claude，统一接口可切换 |

### 🛠️ 工具（43）
| 插件 | 能力 | 组装来源 |
|---|---|---|
| `plugin_generator` | **用你自己的大模型生产插件**：自然语言描述 → LLM 生成 → 自动校验（语法/安全审计）→ 热加载 → 可选上架插件市场 | 🧩 llm_adapter + bandit |
| `market_search` | **语义检索插件市场**：Agent 任务缺工具时按需求找插件并自动安装调用 | 🧩 sentence-transformers + difflib |
| `click_tool` | 点击页面元素 | 自研 |
| `fill_tool` | 在输入框填入内容（自动触发 input/change 事件） | 自研 |
| `navigate_tool` | 导航到 URL | 自研 |
| `read_tool` | 读取页面：文本 / 交互元素 / HTML / 快照 / 标题 / URL | 自研 |
| `content_tool` | 高质量正文提取（去除导航广告）/ Markdown / 元数据 | 🧩 trafilatura + readability + markdownify |
| `search_tool` | 网页搜索：百度 / 必应 / 谷歌 | 自研 |
| `file_system` | 读写本地磁盘文件（权限沙箱） | 自研 |
| `clipboard_tool` | 复制粘贴上传：剪贴板读写 / 粘贴 / 上传文件到网页 | 🧩 pyperclip |
| `download_tool` | 下载 URL / 保存页面文本 / HTML / 截图 | 自研 |
| `screenshot_tool` | 页面截图保存 | 自研 |
| `scroll_tool` | 页面滚动 | 自研 |
| `playwright_tool` | 无头浏览器：访问 URL / 截图 / 取 HTML / 执行 JS | 🧩 Playwright |
| `browser_use_tool` | AI 浏览器 Agent：LLM 自主完成复杂网页任务 | 🧩 browser-use |
| `pdf_tool` | PDF 解析：提取文本 / 搜索 / 表格 / 元数据 | 🧩 pypdf + pdfplumber |
| `excel_tool` | Excel 读写：读取 / 写入 / 追加 / 工作表 | 🧩 openpyxl |
| ~~`ocr_tool`~~ | 🔒 已对用户隐藏：与「图片 OCR」子页的 RapidOCR 重叠且依赖更重，Agent 工具池不再暴露（图片 OCR 请用 RapidOCR 面板） | 🧩 easyocr + pytesseract |
| `crawler_tool` | ⚠️ 存量站内抓取插件；批量 / 并发能力违反现行红线，默认不得用于商业交付 | 🧩 scrapy + requests |
| `email_tool` | 邮件处理：收件箱列表 / 邮件详情 / 搜索 | 🧩 imap-tools |
| `speech_tool` | 语音转文字（音频 → 文本） | 🧩 OpenAI Whisper |
| `tts_tool` | 文字转语音（文本 → mp3，60+ 音色） | 🧩 Microsoft edge-tts |
| `knowledge_tool` | 本地语义知识库：添加文档 / 语义检索（RAG） | 🧩 chromadb |
| `doc_tool` | 文档生成：Word / PDF（支持中文） | 🧩 python-docx + fpdf2 |
| `rss_tool` | RSS 订阅阅读：读取 / 搜索 | 🧩 feedparser |
| `chart_tool` | 数据可视化：折线 / 柱状 / 饼图 | 🧩 matplotlib |
| `qrcode_tool` | 二维码生成与识别 | 🧩 qrcode + pyzbar |
| `database_tool` | 数据库操作：任意 SQL / 查询 / 建表 / 表结构 / 连接任意数据库 | 🧩 SQLite + SQLAlchemy |
| `scheduler_tool` | 定时任务：定时执行 Agent 指令（秒/分/时/天） | 🧩 schedule |
| `image_tool` | 图片处理：缩放 / 裁剪 / 旋转 / 转换 / 水印 / 拼接 | 🧩 Pillow |
| `network_tool` | 网络文件传输：FTP / SFTP / SMB 列目录/下载/上传 | 🧩 ftplib + paramiko + smbprotocol |
| `preferences_tool` | **用户偏好**：读写 YAML 偏好（用户画像/输出格式/图表风格），注入 Agent 决策 | 🧩 pyyaml |
| `credential_tool` | **凭据安全存储**：加密保存密码（系统密钥链/本地加密），自动填充登录表单 | 🧩 keyring + cryptography |
| `memory_tool` | **永久记忆**：记住/回忆信息、任务历史、语义搜索记忆（SQLite + chromadb） | 🧩 SQLite + chromadb |
| `sync_tool` | **跨设备同步**：把偏好/记忆同步到 Git 远程仓库（凭据目录默认排除） | 🧩 gitpython |
| `analytics_tool` | **分析型数据库**：duckdb SQL 分析 / CSV 导入导出 | 🧩 duckdb |
| `cron_tool` | **高级调度**：cron 表达式定时任务（"每天早上 8 点"） | 🧩 apscheduler |
| `google_tool` | **Google 集成**：Gmail 读发 / Calendar 事件 / Drive 文件 | 🧩 google-api-python-client |
| `notion_tool` | **Notion 读写**：数据库查询 / 建条目 / 追加内容 / 搜索 | 🧩 notion-client |
| `email_send_tool` | **发送邮件**：SMTP 发送（正文+附件），补充 email_tool 读取 | 🧩 smtplib |
| `ssh_tool` | **SSH 远程**：执行命令 / 上传下载文件 | 🧩 paramiko |
| `local_ai_tool` | **本地 AI 模型**：情感分析 / 分类 / 摘要 / 语义向量（离线） | 🧩 transformers + sentence-transformers |
| `membership_tool` | **会员等级与订阅管理**：免费/基础/专业/企业四级 + 权益检查 + Stripe Billing（订阅/发票/支付） | 🧩 stripe |
| `desktop_uia_tool` | **桌面控件级薄插件**：唯一前台窗口内只读列举控件 / 唯一控件点击 / 普通文本写入；复用 desktop_tool 五闸，拒绝微信与凭据文本 | 🧩 pywinauto + uiautomation |
| `workflow_graph_tool` | **可选工作流编排**：白名单模板编成步骤计划，确认节点中断交真人；只产计划不执行宿主动作 | 🧩 langgraph（可选，`requirements-optional.txt`） |

### 📦 技能包（3）
| 插件 | 说明 |
|---|---|
| `skill_baidu_search` | 百度搜索并保存结果到本地 |
| `skill_weibo_login` | 自动登录微博 |
| `skill_download_images` | 下载当前页面所有图片 |

## 🧩 开源组件清单（从开源市场组装）

| 开源项目 | 许可证 | 组装进的功能 |
|---|---|---|
| [browser-use](https://github.com/browser-use/browser-use) | Apache 2.0 | `browser_use_tool`：AI 浏览器 Agent 框架 |
| [Playwright](https://github.com/microsoft/playwright) | Apache 2.0 | `playwright_tool`：无头浏览器自动化 |
| [trafilatura](https://github.com/adbar/trafilatura) | Apache 2.0 | `content_tool`：正文/元数据提取 |
| [readability-lxml](https://github.com/buriy/python-readability) | Apache 2.0 | `content_tool`：正文提取 |
| [markdownify](https://github.com/matthewwithanm/python-markdownify) | MIT | `content_tool`：HTML → Markdown |
| [pypdf](https://github.com/py-pdf/pypdf) | BSD-3 | `pdf_tool`：PDF 文本/搜索 |
| [pdfplumber](https://github.com/jsvine/pdfplumber) | MIT | `pdf_tool`：PDF 表格 |
| [openpyxl](https://github.com/openpyxl/openpyxl) | MIT | `excel_tool`：Excel 读写 |
| [easyocr](https://github.com/JaidedAI/EasyOCR) | Apache 2.0 | `ocr_tool`：深度学习 OCR |
| [pytesseract](https://github.com/madmaze/pytesseract) | Apache 2.0 | `ocr_tool`：Tesseract OCR |
| [scrapy](https://github.com/scrapy/scrapy) | BSD-3 | ⚠️ `crawler_tool` 存量使用（批量能力违反现行红线，不得用于商业交付） |
| [imap-tools](https://github.com/ikvk/imap_tools) | Apache 2.0 | `email_tool`：IMAP 邮件 |
| [openai-whisper](https://github.com/openai/whisper) | MIT | `speech_tool`：语音转文字 |
| [edge-tts](https://github.com/rany2/edge-tts) | GPL-3 | `tts_tool`：文字转语音 |
| [chromadb](https://github.com/chroma-core/chroma) | Apache 2.0 | `knowledge_tool`：本地语义知识库（RAG） |
| [SQLAlchemy](https://github.com/sqlalchemy/sqlalchemy) | MIT | `database_tool`：任意数据库连接 |
| [schedule](https://github.com/dbader/schedule) | MIT | `scheduler_tool`：定时任务 |
| [python-docx](https://github.com/python-openxml/python-docx) | MIT | `doc_tool`：Word 生成 |
| [fpdf2](https://github.com/py-pdf/fpdf2) | LGPL-3 | `doc_tool`：PDF 生成 |
| [feedparser](https://github.com/kurtmckee/feedparser) | BSD-2 | `rss_tool`：RSS 解析 |
| [matplotlib](https://github.com/matplotlib/matplotlib) | PSF | `chart_tool`：数据可视化 |
| [qrcode](https://github.com/lincolnloop/python-qrcode) | BSD-3 | `qrcode_tool`：二维码生成 |
| [pyzbar](https://github.com/NaturalHistoryMuseum/pyzbar) | MIT | `qrcode_tool`：二维码识别 |
| [pyperclip](https://github.com/asweigart/pyperclip) | BSD-3 | `clipboard_tool`：系统剪贴板 |
| [Pillow](https://github.com/python-pillow/Pillow) | HPND | `image_tool`：图片处理 |
| [paramiko](https://github.com/paramiko/paramiko) | LGPL-2.1 | `network_tool`：SSH/SFTP |
| [smbprotocol](https://github.com/jborean93/smbprotocol) | MIT | `network_tool`：SMB 共享 |
| [pyyaml](https://github.com/yaml/pyyaml) | MIT | `preferences_tool`：YAML 用户偏好 |
| [keyring](https://github.com/jaraco/keyring) | MIT | `credential_tool`：系统密钥链 |
| [cryptography](https://github.com/pyca/cryptography) | Apache-2.0 / BSD | `credential_tool`：凭据加密 |
| [gitpython](https://github.com/gitpython-developers/GitPython) | BSD-3 | `sync_tool`：跨设备 Git 同步 |
| [duckdb](https://github.com/duckdb/duckdb) | MIT | `analytics_tool`：分析型数据库 |
| [apscheduler](https://github.com/agronholm/apscheduler) | MIT | `cron_tool`：cron 调度 |
| [google-api-python-client](https://github.com/googleapis/google-api-python-client) | Apache 2.0 | `google_tool`：Gmail/Calendar/Drive |
| [notion-client](https://github.com/ramnes/notion-sdk-py) | MIT | `notion_tool`：Notion 读写 |
| [transformers](https://github.com/huggingface/transformers) | Apache 2.0 | `local_ai_tool`：本地模型 |
| [sentence-transformers](https://github.com/UKPLab/sentence-transformers) | Apache 2.0 | `local_ai_tool`：语义向量 |
| [stripe-python](https://github.com/stripe/stripe-python) | MIT | `membership_tool`：Stripe Billing 订阅管理 |
| [FlaskBB](https://github.com/flaskbb/flaskbb) | BSD-3 | `community/`：内嵌开源社区论坛 |
| [Flask-Admin](https://github.com/flask-admin/flask-admin) | BSD-3 | `admin/`：官方管理后台框架 |
| [PyInstaller](https://github.com/pyinstaller/pyinstaller) | GPL-2.0（含例外条款） | `installer/`：应用打包成独立 exe |
| [Inno Setup](https://github.com/jrsoftware/issrc) | Inno Setup License | `installer/`：Windows 安装向导生成 |
| [Ollama](https://github.com/ollama/ollama) | MIT | `installer/`：本地大模型引擎（一键静默安装） |
| [PyQt6-WebEngine](https://www.qt.io/) | LGPL | 浏览器壳（GUI 核心） |

安装：`pip install -r requirements.txt`（已锁定兼容版本）。

## 🖥️ 官方管理后台（admin/）

平台级维护（系统/功能/用户/会员/订单），由开源框架组装（Flask-Admin + Flask + SQLAlchemy）：

```bash
python -m admin.server --port 8766
# 浏览器访问 http://127.0.0.1:8766/admin/（默认 admin / admin123）
```

- 📊 数据看板：用户/付费会员/订单/收入统计、等级分布
- 👥 用户管理、🏷️ 会员管理、🧾 订单管理：增删改查 + 搜索过滤（Flask-Admin 自带）
- 🔌 系统信息：插件/工具清单、运行环境
- 📜 日志查看
- 数据自动从本地同步（用户/会员/订单），会员订单由 membership_tool 自动记录

首次使用说明：
- browser-use / Playwright 需安装浏览器：`python -m playwright install chromium`
- easyocr / whisper / chromadb 首次运行自动下载模型（需网络）
- pytesseract 需系统安装 tesseract-ocr

## 🌐 内嵌开源社区（community/）

社区论坛直接内嵌在浏览器标签页内（点工具栏「🌐 社区」按钮），不跳转外部网站：

```bash
python -m community.server
# 浏览器访问 http://127.0.0.1:8767（FlaskBB 开源论坛引擎组装）
```

- 内置公告 / 社区交流分类与板块，注册即可发帖（CSRF 保护）
- 主窗口已集成：工具栏「🌐 社区」自动探测服务并打开新标签页

## 🚀 一键安装与打包（installer/）

用户零命令行、零系统层操作：

| 文件 | 说明 |
|---|---|
| `setup_environment.py` | 一键环境搭建：自动装依赖 / Ollama（静默）/ 本地模型 / 浏览器内核。`--yes` 全自动，`--check` 只检测 |
| `ooa.spec` | PyInstaller 打包配置（含 WebEngine / 插件 / FlaskBB 隐藏模块） |
| `installer.iss` | Inno Setup 安装向导（中文界面、Ollama 可选勾选、快捷方式、卸载器） |

```bash
python -m pip install -r requirements.txt pyinstaller
python -m PyInstaller installer\ooa.spec --noconfirm   # 打包主程序
ISCC.exe installer\installer.iss                                 # 生成安装包
```

首次启动向导内置「环境检测 + 一键安装」页，自动补齐缺失组件。

## 使用示例（对 Agent 说）

```
帮我读取桌面上的 data.json
把这段文本保存到工作目录的 note.txt
搜索 Python 教程（百度）
提取当前页面的正文内容（自动去除广告）
用 browser-use 帮我登录微博并查看首页
用无头浏览器打开 https://example.com 并截图保存
下载 https://example.com/file.zip 到下载目录
把剪贴板内容粘贴到 #search 输入框
```

## 开发新插件

参考 `sdk/plugin_base.py`，在 `plugins/<type>/<name>/` 下创建 `plugin.json` + `main.py`：

```json
{
    "name": "my_tool",
    "version": "1.0.0",
    "type": "tool",
    "description": "我的工具",
    "entry_point": "main.py:MyTool"
}
```

```python
from sdk.plugin_base import ToolPlugin

class MyTool(ToolPlugin):
    def get_name(self): return "my_tool"
    def get_version(self): return "1.0.0"
    def get_description(self): return "工具描述（会出现在 Agent 提示词中）"
    def execute(self, page, **kwargs):
        return {"success": True, "message": "执行成功"}
```

重启应用（或调用 `PluginManager.load_plugin`）即可热加载。
