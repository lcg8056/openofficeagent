# 快速开始

三步上手 Agent Browser：**下载 → 安装 → 首次启动**。

## 1. 下载

从 [GitHub Releases](https://github.com/agentbrowser/agentbrowser/releases) 下载最新安装包：

| 文件 | 说明 |
|---|---|
| `AgentBrowser-Setup-x.x.x.exe` | Windows 一键安装包（推荐） |
| `AgentBrowser-Win64-x.x.x.zip` | 免安装便携版（解压即用） |
| `SHA256SUMS.txt` | 校验和文件（安全校验用） |

!!! tip "校验下载完整性"
    下载后建议用 PowerShell 校验：

    ```powershell
    Get-FileHash .\AgentBrowser-Setup-x.x.x.exe -Algorithm SHA256
    # 与 SHA256SUMS.txt 中对应行的值一致即完整
    ```

## 2. 安装

双击 `AgentBrowser-Setup-x.x.x.exe`，一路 **下一步 → 下一步 → 安装 → 完成**：

![安装向导](assets/screenshots/installer.png){ loading=lazy }

- 安装位置默认即可，也可自选
- 勾选"安装本地 AI 引擎 Ollama"（默认勾选）→ 安装完成后自动静默安装本地大模型
- 桌面/开始菜单快捷方式自动创建，含卸载器

!!! tip "想完全离线？"
    安装时勾选 Ollama 后，应用会自动拉取 `qwen2.5:1.5b` 轻量模型（约 1 GB）。
    下载完成后即可**完全离线**使用，无需任何云端 API。

## 3. 首次启动

安装完成后应用自动启动，进入**首次配置向导**：

1. **环境检测**：自动检测依赖 / Ollama / 模型 / 浏览器内核，缺失项一键补齐
2. **选择 LLM**：本地 Ollama（免费）/ OpenAI / DeepSeek / Claude
3. **测试连接**：验证配置可用，完成

![首次启动向导](assets/screenshots/setup-wizard.png){ loading=lazy }

启动后界面就是熟悉的浏览器布局：

- **地址栏**：输入网址浏览网页，或直接输入自然语言任务（"帮我查…"）
- **Agent 面板**：实时显示 AI 的思考过程与每一步操作
- **工具栏**：历史、插件市场、社区、设置、用户中心

## 从源码运行（开发者）

```bash
git clone https://github.com/agentbrowser/agentbrowser.git
cd agentbrowser
python -m venv venv
venv\Scripts\activate            # Windows
pip install -r requirements.txt
python main.py
```

!!! warning "Windows 提示"
    建议使用 Python 3.10+。首次运行 `python main.py` 前先执行
    `python -m playwright install chromium` 安装浏览器内核。

## 下一步

- 想看它都能干什么 → [功能演示](features.md)
- 想配置更多 → [首次启动配置](quickstart/first-run.md)
- 想开发插件 → [插件开发指南](plugin-development.md)
- 遇到问题 → [FAQ](faq.md)
