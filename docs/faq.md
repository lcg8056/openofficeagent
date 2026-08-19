# FAQ

## 安装与运行

### Q：需要安装 Python 吗？
不需要。正式安装包（`OpenOfficeAgent-Setup-*.exe`）用 PyInstaller 打包，自带 Python 运行时。从源码运行才需要 Python 3.10+。

### Q：安装时"本地 AI 引擎 Ollama"是什么？必须装吗？
Ollama 是本地大模型引擎（[ollama/ollama](https://github.com/ollama/ollama)），装了之后可以**完全离线**使用 AI，无需云端 API、数据不出本机。可选：不勾选则用云端 Provider（OpenAI / DeepSeek / Claude）。

### Q：一键安装要下载多少东西？
Ollama 约 700 MB + 默认模型 `qwen2.5:1.5b` 约 1 GB + Chromium 内核约 160 MB，共约 2 GB。**一次下载，永久离线可用**。

### Q：安装完成后打不开 / 闪退？
1. 先跑一次环境检测：`python installer\setup_environment.py --check`
2. 查看日志（安装目录 `logs/` 或 `~/.openofficeagent/logs/`）
3. 确认显卡驱动与 [VC 运行库](https://learn.microsoft.com/zh-cn/cpp/windows/latest-supported-vc-redist) 正常
4. 到 [GitHub Issues](https://github.com/openofficeagent/ooa/issues) 提交 Bug 报告（附日志）

## LLM 配置

### Q：Ollama 已装，但 Agent 说连不上？
Ollama 默认监听 `http://localhost:11434`。检查：
1. Ollama 服务是否在运行（托盘图标）
2. 设置 → LLM → Provider 选 Ollama，Base URL 是否为 `http://localhost:11434`
3. `ollama list` 确认模型已拉取

### Q：推荐什么模型？
- 轻量离线：`qwen2.5:1.5b`（默认，2 GB 内存可跑）
- 更聪明：`qwen2.5:7b` / `llama3.1:8b`（需 8 GB+ 内存）
- 云端：DeepSeek（性价比高）/ OpenAI GPT-4o / Claude

### Q：可以同时配多个 LLM 吗？
可以。配置里保存多个 Provider，随时切换默认 Provider。

## 功能使用

### Q：Agent 能操作哪些网站？
浏览器内核（PyQt6 WebEngine + Playwright）驱动的任何网站。登录类网站建议配合 `credential_tool` 安全保存凭据。

### Q：文件保存在哪里？
- Agent 默认工作目录：安装目录 `work/`（可设置）
- 用户数据：`~/.openofficeagent/users/<用户名>/`（偏好 / 凭据 / 记忆 / 文件）
- 下载目录：系统"下载"文件夹

### Q：知识库（RAG）怎么用？
对 Agent 说"把 XX 文档加入知识库"，之后提问会自动关联。数据存本地 chromadb，不联网。

### Q：定时任务不触发？
`scheduler_tool`（schedule 库）需应用运行中；`cron_tool`（apscheduler）支持到秒级。检查任务列表与日志。

### Q：跨设备同步怎么配置？
设置 → 同步：填 Git 仓库地址，偏好/记忆自动推送（凭据目录默认排除）。

## 插件

### Q：怎么装第三方插件？
🛒 插件市场 → 搜索 → 一键安装。市场支持上传、审核、下载统计与评分。

### Q：我自己写的插件怎么上传？
见 [插件市场](market.md)：打包 zip 上传，管理员审核通过后对外可见。

### Q：插件加载失败？
查看日志中 `PluginManager` 报错；确认 `plugin.json` 的 `entry_point` 路径与类名正确；确认依赖已安装。

## 社区与管理

### Q：社区是什么？要联网吗？
内嵌论坛（FlaskBB），运行在本地 `127.0.0.1:8767`。点工具栏 🌐 打开，不跳外部网站。

### Q：官方管理后台怎么登录？
`python -m admin.server --port 8766` → 访问 `http://127.0.0.1:8766/admin/`，默认 `admin / admin123`（请立即修改）。

## 其他

### Q：会员等级有什么用？
免费 / 基础 / 专业 / 企业四级，高级权益（更多 Agent 并发、高级工具、优先支持等）由 `membership_tool` 自动检查。订阅走 Stripe Billing。

### Q：数据安全吗？
- 凭据：系统密钥链（Windows Credential Manager / macOS Keychain）+ Fernet 加密
- 记忆/知识库：本地存储，不联网
- 多用户：数据目录相互隔离

### Q：如何更新到新版本？
下载新安装包覆盖安装即可，用户数据（`~/.openofficeagent/`）保留。

### Q：如何卸载？
控制面板 → 卸载程序 → Open Office Agent（安装包自带卸载器，用户数据默认保留）。
