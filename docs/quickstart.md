# 快速开始

三步上手 OOA：**获取软件 → 启动 → 首次确认环境**。

!!! note "下载状态（如实告知）"
    OOA 的版本单一事实源是 `installer/version.json`，当前为 **1.0.1**。
    截至目前，**GitHub Releases 没有已发布的正式安装包，官网也没有下载入口**。
    本机 `installer/Output/` 里只有尚未上传、尚未打 tag 的免安装便携 ZIP，
    以及签名与校验和文件——这些**仅供内部测试，不是正式发布产物**。

    | 本机已有文件 | 说明 | 状态 |
    |---|---|---|
    | `OpenOfficeAgent-Win64-1.0.0.zip` / `OpenOfficeAgent-Win64-1.0.1.zip` | 免安装便携版，解压即用 | 未上传、未打 tag |
    | `SHA256SUMS.txt`、`*.zip.sig` | 校验和与签名 | 同上，仅内部测试 |

    Windows 安装向导 `OOA-Setup-*.exe` **目前不存在**：本机没有安装 Inno Setup 6，无法生成该产物。
    `tools/smoke/verify_release_readiness.py` 当前 **FAIL**（工作树不干净、缺少 tag `v1.0.1`），
    发布准入闸门尚未通过。

    也就是说：**现在没有可下载的正式安装包**。普通用户请等待正式发布，不要从第三方站点获取来路不明的程序。

!!! tip "校验文件完整性"
    拿到内部测试包后，可用 PowerShell 核对校验和：

    ```powershell
    Get-FileHash .\OpenOfficeAgent-Win64-1.0.1.zip -Algorithm SHA256
    # 与 SHA256SUMS.txt 中对应行的值一致即完整
    ```

## 1. 获取软件

当前可运行的方式是**从源码运行**（见下方"从源码运行（开发者）"），或使用上面列出的内部测试便携 ZIP。
正式安装包发布后，以官方 Releases 页面提供的文件为准。

## 2. 启动

便携 ZIP 解压后运行 `OpenOfficeAgent.exe` 即可；从源码运行则用项目虚拟环境的 Python 启动 `main.py`。
用户不需要配置模型接口、接口地址或密钥——模型与算力由 OOA 的账号服务统一提供，登录账号后即可使用。

!!! note "本地小模型是可选增强"
    本地 Ollama 由**用户自己**决定是否安装、启动和下载小模型，软件**绝不静默安装**。
    没有本地小模型也能正常使用：登录账号后任务自动走官方云端。
    需要本地运行时，在软件的"能力"页按提示操作，并由用户本人确认系统弹窗。
    想离线使用，需要用户本人先装好本地服务并下载模型，软件不会替用户完成这些步骤。

## 3. 首次进入软件

首次进入软件后，可按提示完成三步环境确认：

1. **环境检测**：查看运行依赖与浏览器内核是否就绪，可点"重新检测"
2. **后台模型确认**：可用模型、消耗倍率由 OOA 账号服务下发，无需用户填写
3. **积分校验**：从账号服务读取可用模型与积分余额

整个过程**没有任何必填项**：不用填接口地址、不用填模型名称、也不用填自己的密钥。
用户不能自建模型接口，用户端不持有明文密钥。

!!! note "首次引导只出现一次"
    软件用 `onboarding_completed` 判断是否首次使用：完成后写入标记，后续启动不再弹出。
    需要核对时可在顶部"选择场景包"或设置中查看模型与算力，不影响正常使用。

!!! warning "真人助手边界"
    OOA 只代替真人完成一次操作：**不做批量、不用接口替代界面操作、不碰风控对抗、不做无人值守循环**。
    验证码、扫码、支付、实名等真人专属环节，必须由用户本人完成。

启动后先从顶部"选择场景包"进入：

- **办公效率包**：网页查找、表单填写、文件上传、资料整理
- **营销获客包**：文案适配、发布排期、数据回填、线索承接
- **接单成交包**：撮合与订单、咨询接待、报价准备、接单确认
- **生活便利包**：文件归档、日程提醒、日常沟通话术

进入场景包后，在对话框直接说要做什么；Agent 会实时显示过程，关键动作会逐条请你确认。

## 从源码运行（开发者）

```bash
git clone https://github.com/lcg8056/openofficeagent.git
cd openofficeagent
py -3.12 -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements.txt
.venv\Scripts\python.exe -m playwright install chromium
.venv\Scripts\python.exe main.py
```

!!! warning "虚拟环境口径唯一"
    项目唯一入口是 `.venv`（Python 3.12），不要用系统 Python，也不要用旧版的 `venv` 目录名。
    README、本页、`build.bat` 已统一为 `.venv`；环境变量路径一律写 `.venv\Scripts\python.exe`。

## 企业部署（管理员，技术文档）

如果是在企业环境部署、需要按终端生成安装指引或走远程升级流程，见
[商业化部署能力](DEPLOYMENT-COMMERCIAL.md)。管理员可先运行
`.venv\Scripts\python.exe tools/deployment.py detect` 查看本机适配档位，再运行
`tools/deployment.py guide` 获取按本机探测结果生成的安装指引。

## 下一步

- 想看它都能干什么 → [功能演示](features.md)
- 想核对首次配置 → [首次进入软件](quickstart/first-run.md)
- 想了解环境准备与打包状态 → [环境准备说明](quickstart/one-click-install.md)
- 想开发扩展能力 → [能力开发指南（开发者）](plugin-development.md)
- 遇到问题 → [FAQ](faq.md)
