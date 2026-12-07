# 一键安装与环境搭建（维护者说明）

版本单一事实源是 `installer/version.json`，当前 **1.0.1**。

!!! note "发布状态（如实告知，2026-12-06 更新）"
    v1.0.1 便携 ZIP 已于 2026-12-06 20:08 本机构建完成（476.5MB / 5594 文件），
    `v1.0.1` tag 已打（指向 `638bda69`）、`verify_release_readiness.py` 已 **PASS**、
    Ed25519 验签与 SHA256 校验通过。**但尚未上传**：GitHub Releases / 官网下载入口都还没有，
    `SHA256SUMS.txt` 与 `.sig` 只在本机 `installer/Output/`，仅供内部测试。
    `OOA-Setup-*.exe` **不存在**：本机未安装 Inno Setup 6，无法生成 exe 安装包；
    但 `dist/setup_environment.exe`（环境搭建器）已构建，`installer.iss` 会在有 Inno Setup 时把它内置。
    便携 ZIP 不含 `setup_environment.exe`（`make_portable_zip.py` 只收主程序目录），
    所以便携版拿不到"一键补齐依赖/本地模型"工具——这是当前口径差异，见交付清单。

## 用户实际看到的流程

用户不需要接触命令行、不需要理解系统层。启动软件后按提示完成三步确认：
环境检测 → 后台模型确认 → 积分校验，**没有任何必填项**：不填接口地址、不填模型名、不填密钥。
模型与算力由账号服务统一下发；登录账号后即可使用官方云端。

若确认界面没有弹出（现有配置已带默认模型信息时会出现这种情况），用户可在设置中查看模型与算力。
本地 Ollama 是**可选增强**，由用户在"能力"页主动点按钮下载、安装并自行确认系统弹窗；
软件**绝不静默安装**。没有本地小模型也能正常使用。

!!! warning "真人助手边界"
    不做批量、不用接口替代界面操作、不碰风控对抗、不做无人值守循环；
    验证码、扫码、支付、实名必须由用户本人完成。

### 可选能力（剪映草稿 / 声音克隆）——设计目标，待正式出包

| 能力 | 计划开箱方式 | 说明 |
|------|---------|------|
| 🎬 剪映草稿 | 构建时预下载 capcut-cli 官方便携包（33MB）到 `tools/capcut-cli/`，随正式包分发 | MIT、免装 Node、SHA256 校验；适配器自动探测随包路径 |
| 🎙 声音克隆 | 能力面板点「安装声音引擎」引导 | MOSS-TTS-Nano，代码+权重均 Apache-2.0，ONNX 模型约 300-400MB，CPU 可跑 |

- 构建时网络不通导致便携包未内置时，能力面板显示「一键安装」按钮，
  由用户主动点击下载安装，**不阻断主程序**；该能力目前未随任何正式包分发。
- 环境搭建器提供 `--capcut` / `--tts` 精准安装参数，供界面调用；`--check` 报告两项能力状态。

---

## 拼装件

| 组件 | 开源项目 | 作用 |
|------|---------|------|
| PyInstaller | [pyinstaller/pyinstaller](https://github.com/pyinstaller/pyinstaller) | 把 Python 应用与依赖打包成独立 exe，用户**无需安装 Python** |
| Inno Setup | [jrsoftware/issrc](https://github.com/jrsoftware/issrc) | 生成标准 Windows 安装向导（下一步→安装→完成），自动建快捷方式、卸载器；**本机尚未安装 6.x，产物未生成** |
| Ollama 官方安装器 | [ollama/ollama](https://github.com/ollama/ollama) | 可选本地引擎；由用户主动下载、运行并确认系统弹窗，软件不静默安装、不覆盖已有安装 |

浏览器内核使用 [microsoft/playwright](https://github.com/microsoft/playwright) 官方
安装命令 `playwright install chromium`，由脚本在源码环境补齐。

---

## 目录内容

| 文件 | 说明 |
|------|------|
| `setup_environment.py` | 源码环境搭建器：检测并补齐依赖/浏览器内核；`--capcut`/`--tts` 精准安装两项可选能力。本地引擎与模型由用户主动确认 |
| `fetch_optional_tools.py` | 构建前预下载 capcut-cli 便携包到 `tools/`，带 SHA256 校验，失败不阻断构建 |
| `ooa.spec` | PyInstaller 打包配置（含 WebEngine 资源、动态插件、FlaskBB 隐藏模块） |
| `installer.iss` | Inno Setup 安装向导脚本（中文界面、快捷方式、卸载器）；本地模型不再预设静默勾选 |
| `make_checksums.py` | 发布产物 SHA256 校验和生成器（默认扫描 installer/Output 与 dist） |
| `README.md` | 本文档 |

## 一键构建（推荐，当前受前置条件阻塞）

在 Windows 上双击 `build.bat`（或命令行 `build.bat`）可自动完成：
PyInstaller 打包 → Inno Setup 编译 → SHA256 校验和。**当前本机缺少 Inno Setup 6，
只会产出便携 ZIP，`installer\Output\OOA-Setup-1.0.1.exe` 不会生成**。

前置条件：
- 项目级虚拟环境 `.venv`（`py -3.12 -m venv .venv` + `.venv\Scripts\python.exe -m pip install -r requirements.txt pyinstaller`）
- Inno Setup 6（[官网下载](https://jrsoftware.org/isinfo.php)）+ [中文语言包](https://github.com/kira-96/Inno-Setup-Chinese-Simplified-Translation)
- 发布前 `tools/smoke/verify_release_readiness.py` 必须 PASS（工作区干净、`v1.0.1` tag 指向 HEAD）

## 开发者构建流程（手动）

```bat
:: 1) 先保证依赖装好
.venv\Scripts\python.exe -m pip install -r requirements.txt pyinstaller

:: 2) 打包主程序（产物在 dist\OpenOfficeAgent\）
.venv\Scripts\python.exe -m PyInstaller installer\ooa.spec --noconfirm

:: 3) 仅当本机已装 ISCC.exe 时，才会生成安装包（当前本机没有，跳过）
ISCC.exe installer\installer.iss
:: 预期产物: installer\Output\OOA-Setup-1.0.1.exe（当前不存在）

:: 4) 生成 SHA256 校验和
.venv\Scripts\python.exe installer\make_checksums.py
:: 产物: installer\Output\SHA256SUMS.txt
```

> 注意：Inno Setup 官方安装包不含中文语言文件，需从
> [Inno-Setup-Chinese-Simplified-Translation](https://github.com/kira-96/Inno-Setup-Chinese-Simplified-Translation)
> 下载 `ChineseSimplified.isl` 放入 `<Inno Setup 安装目录>\Languages\`。

## 环境搭建器用法（开发者）

```bat
.venv\Scripts\python.exe installer\setup_environment.py            :: 交互式，每步只需回车
.venv\Scripts\python.exe installer\setup_environment.py --yes     :: 全自动（维护者自测用）
.venv\Scripts\python.exe installer\setup_environment.py --check   :: 只检测不安装
.venv\Scripts\python.exe installer\setup_environment.py --capcut --yes  :: 只装剪映草稿能力
.venv\Scripts\python.exe installer\setup_environment.py --tts --yes     :: 只引导声音克隆能力
```

脚本负责：
1. **依赖包**：`pip install -r requirements.txt`（自动优先使用项目 `.venv`）
2. **浏览器内核**：`python -m playwright install chromium`（约 160 MB）
3. **Git**（可选检测）

本地引擎与模型不在脚本里静默安装：由用户在软件"能力"页主动下载、确认系统弹窗、启动服务并拉取模型；
检测到已装 Ollama 时只做启动服务 / 拉模型，不覆盖。没有本地模型时登录账号后走官方云端。
