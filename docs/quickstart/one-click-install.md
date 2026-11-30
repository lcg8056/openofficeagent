# 一键安装（傻瓜式）

Open Office Agent 的安装面向"傻瓜式"体验：**用户全程只需要点确认按钮，不需要接触命令行，不需要进入系统层执行命令**。

## 一键环境搭建器

安装包内置 `setup_environment.exe`（开源编排：Ollama 官方安装器静默安装 + Playwright 官方安装命令 + pip），自动完成 4 件事：

| # | 步骤 | 开源组件 | 下载量 |
|---|---|---|---|
| 1 | 安装 Python 依赖 | pip（`requirements.txt` 锁定版本） | — |
| 2 | 安装本地 AI 引擎 Ollama | [ollama/ollama](https://github.com/ollama/ollama) 官方 `OllamaSetup.exe /S` 静默安装 | 约 700 MB |
| 3 | 拉取本地模型 `qwen2.5:1.5b` | `ollama pull` | 约 1 GB |
| 4 | 安装浏览器内核 Chromium | [microsoft/playwright](https://github.com/microsoft/playwright) `playwright install chromium` | 约 160 MB |

!!! info "一键流程"
    双击安装包 → 勾选"安装本地 AI 引擎 Ollama"（默认勾选）→ 下一步 → 安装 → 完成。
    安装完成后自动运行一键环境搭建，进度实时显示，全程零命令行。

## 从源码使用一键搭建器

```bash
python installer\setup_environment.py            # 交互式，每步只需回车
python installer\setup_environment.py --yes     # 全自动（安装包内调用）
python installer\setup_environment.py --check   # 只检测不安装
```

输出示例：

```
===== Open Office Agent 环境检测报告 =====
  Python        : C:\...\venv\Scripts\python.exe
  依赖包         : 齐全
  Ollama        : C:\Users\...\Ollama\ollama.EXE
  已装模型       : qwen2.5:1.5b
  Playwright    : 已就绪
  Git（可选）    : C:\Program Files\Git\cmd\git.EXE
```

缺失项会自动补齐，全部完成后直接 `python main.py` 即可使用。

## 打包发布（面向维护者）

- **PyInstaller**（[pyinstaller/pyinstaller](https://github.com/pyinstaller/pyinstaller)）把应用 + 全部依赖打包成独立 exe，用户无需安装 Python：

    ```bash
    python -m pip install -r requirements.txt pyinstaller
    python -m PyInstaller installer\ooa.spec --noconfirm
    ```

- **Inno Setup**（[jrsoftware/issrc](https://github.com/jrsoftware/issrc)）生成标准 Windows 安装向导：

    ```bash
    ISCC.exe installer\installer.iss
    # 产物: installer\Output\OpenOfficeAgent-Setup-x.x.x.exe
    ```

- 校验和：

    ```bash
    Get-FileHash .\OpenOfficeAgent-Setup-x.x.x.exe -Algorithm SHA256
    ```

