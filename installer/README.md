# 一键安装与环境搭建

Agent Browser 面向"傻瓜式安装"：**用户不需要接触命令行、不需要理解系统层**。
全部采用成熟的开源项目拼装，本目录只是把它们编排起来。

## 用户看到的安装流程（全部"下一步/确认"按钮）

```
双击 AgentBrowser-Setup-1.0.0.exe
   ↓
欢迎页 → 下一步
   ↓
选择安装位置 → 下一步（默认即可）
   ↓
勾选"安装本地 AI 引擎 Ollama"（默认已勾选）→ 下一步
   ↓
安装 → 完成（自动启动）
   ↓
首次启动：一键环境搭建工具自动补齐依赖与本地模型
   ↓
开始使用 🎉
```

全程零命令行、零系统层操作。

---

## 三个开源拼装件

| 组件 | 开源项目 | 作用 |
|------|---------|------|
| PyInstaller | [pyinstaller/pyinstaller](https://github.com/pyinstaller/pyinstaller) | 把 Python 应用+全部依赖打包成独立 exe，用户**无需安装 Python** |
| Inno Setup | [jrsoftware/issrc](https://github.com/jrsoftware/issrc) | 生成标准 Windows 安装向导（下一步→安装→完成），自动建快捷方式、卸载器 |
| Ollama 官方安装器 | [ollama/ollama](https://github.com/ollama/ollama) | 静默安装本地大模型引擎（`/S` 参数，无界面无交互），模型可完全离线 |

浏览器内核使用 [microsoft/playwright](https://github.com/microsoft/playwright) 官方
安装命令 `playwright install chromium`，同样由脚本自动执行。

---

## 目录内容

| 文件 | 说明 |
|------|------|
| `setup_environment.py` | **一键环境搭建器**：检测+自动安装依赖/Ollama/模型/浏览器内核。双击或 `python setup_environment.py --yes` |
| `agentbrowser.spec` | PyInstaller 打包配置（含 WebEngine 资源、动态插件、FlaskBB 隐藏模块） |
| `installer.iss` | Inno Setup 安装向导脚本（中文界面、Ollama 可选勾选、快捷方式、卸载器） |
| `make_checksums.py` | 发布产物 SHA256 校验和生成器（默认扫描 installer/Output 与 dist） |
| `README.md` | 本文档 |

## 开发者构建流程

```bat
:: 1) 先保证依赖装好
python -m pip install -r requirements.txt pyinstaller

:: 2) 打包主程序（产物在 dist\AgentBrowser\）
python -m PyInstaller installer\agentbrowser.spec --noconfirm

:: 3) 用 Inno Setup 生成安装包（需先安装 ISCC.exe）
ISCC.exe installer\installer.iss
:: 产物: installer\Output\AgentBrowser-Setup-1.0.0.exe

:: 4) 生成 SHA256 校验和
python installer\make_checksums.py
:: 产物: installer\Output\SHA256SUMS.txt
```

> 注意：Inno Setup 官方安装包不含中文语言文件，需从
> [Inno-Setup-Chinese-Simplified-Translation](https://github.com/kira-96/Inno-Setup-Chinese-Simplified-Translation)
> 下载 `ChineseSimplified.isl` 放入 `<Inno Setup 安装目录>\Languages\`。

## 一键环境搭建器用法

```bat
python installer\setup_environment.py            :: 交互式，每步只需回车
python installer\setup_environment.py --yes     :: 全自动（安装包内调用）
python installer\setup_environment.py --check   :: 只检测不安装
```

脚本自动完成：
1. **依赖包**：`pip install -r requirements.txt`（自动优先使用项目 venv）
2. **Ollama**：检测不到时自动下载官方 `OllamaSetup.exe` 并 `/S` 静默安装
3. **本地模型**：`ollama pull qwen2.5:1.5b`（约 1 GB，离线可用；可在设置中换更大的模型）
4. **浏览器内核**：`python -m playwright install chromium`（约 160 MB）
5. **Git**（可选检测，用于市场插件管理）

> 说明：第 2~4 步均需联网下载，总下载量约 2 GB；安装后完全离线可用。
