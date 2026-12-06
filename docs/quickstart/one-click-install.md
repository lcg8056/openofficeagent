# 环境准备与安装说明

!!! note "当前没有可下载的正式安装包"
    OOA 版本单一事实源为 `installer/version.json` 的 **1.0.1**。
    GitHub Releases 尚无已发布安装包，官网也没有下载入口。本机 `installer/Output/` 里只有
    未上传、未打 tag 的便携 ZIP（1.0.0 / 1.0.1）与签名、校验和文件，仅供内部测试。
    `OOA-Setup-*.exe` **不存在**——本机未安装 Inno Setup 6，无法生成该产物；
    `tools/smoke/verify_release_readiness.py` 当前 **FAIL**（工作树不干净、缺少 tag `v1.0.1`）。
    下文凡提到"安装包"，均指设计流程，**不代表已经有可下载的正式产物**。

## 用户实际体验

OOA 面向"傻瓜式"体验：用户不需要接触命令行，也不需要理解系统层。
启动软件后按提示完成环境确认即可；模型与算力由账号服务统一提供，
用户**不用填接口地址、模型名或密钥**。

## 本地小模型（可选增强，绝不静默安装）

本地 Ollama 是给愿意在本机跑模型的用户准备的可选能力：

- 由**用户主动**在软件的"能力"页点按钮下载安装包、运行安装程序，并由用户本人确认系统弹窗；
  软件不会替用户点击确认，也不会静默安装。
- 检测到用户已装 Ollama 时，只做启动服务 / 拉取模型，不会覆盖已有安装。
- **没有本地小模型也能正常使用**：登录账号后任务自动走官方云端。
- 想离线使用，需要用户本人先装好本地服务并下载模型；软件不会自动拉取模型，
  也不会承诺"装完即完全离线"。

!!! warning "真人助手边界"
    OOA 不做批量、不用接口替代界面操作、不碰风控对抗、不做无人值守循环。
    验证码、扫码、支付、实名必须由用户本人完成。

## 源码环境下的环境搭建器（开发者）

`installer/setup_environment.py` 是给开发者 / 维护者在源码环境使用的脚本，
**不是随用户安装包运行的东西**。需在项目虚拟环境中执行：

```bash
.venv\Scripts\python.exe installer\setup_environment.py            # 交互式，每步只需回车
.venv\Scripts\python.exe installer\setup_environment.py --yes     # 全自动（维护者自测用）
.venv\Scripts\python.exe installer\setup_environment.py --check   # 只检测不安装
```

输出示例：

```
===== Open Office Agent 环境检测报告 =====
  Python        : C:\...\.venv\Scripts\python.exe
  依赖包         : 齐全
  Ollama        : C:\Users\...\Ollama\ollama.EXE
  已装模型       : qwen2.5:1.5b
  Playwright    : 已就绪
  Git（可选）    : C:\Program Files\Git\cmd\git.EXE
```

缺失的依赖与浏览器内核可在脚本中补齐；本地引擎与模型仍由用户按上述"可选增强"流程自行决定。

## 打包发布（面向维护者，当前未完成）

- **PyInstaller**（[pyinstaller/pyinstaller](https://github.com/pyinstaller/pyinstaller)）把应用与依赖打包：
    ```bash
    .venv\Scripts\python.exe -m pip install -r requirements.txt pyinstaller
    .venv\Scripts\python.exe -m PyInstaller installer\ooa.spec --noconfirm
    ```

- **Inno Setup**（[jrsoftware/issrc](https://github.com/jrsoftware/issrc)）用于生成 Windows 安装向导，
  但**本机尚未安装 Inno Setup 6，因此 `OOA-Setup-*.exe` 目前不会产出**，不要把它写成已有产物。

- 正式发布前还需：工作区干净、`v1.0.1` tag 指向当前 HEAD、`verify_release_readiness.py` 返回 PASS，
  并由维护者把产物上传到 Releases 附 `SHA256SUMS.txt`。在此之前**没有可下载的正式版**。

- 校验和（内部测试包）：
    ```bash
    Get-FileHash .\OpenOfficeAgent-Win64-1.0.1.zip -Algorithm SHA256
    # 与 SHA256SUMS.txt 中对应行的值一致即完整
    ```
