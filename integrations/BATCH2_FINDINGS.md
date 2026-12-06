# 第二批开源项目评估（2026-11-30）

筛选标准（用户定调）：纯本地能跑 / 用户装了就能用 / 不多装服务 / 不多用外部 API / 可商用。

## 一、实测发现的关键陷阱

### CloakBrowser（34.5k star, MIT）— 从"必选"降为"可选"
- 代码是 MIT，但**运行时需要 license key**（`CloakBrowserLicenseError`）
- 免费档要去官网注册领取、只给 1 并发会话
- **违反"用户装了就能用"原则**：租户不该为我们的软件去注册第三方账号
- 结论：不做默认依赖。它过反爬的能力确实强（源码级 C++ 指纹修改，30+ 检测全过），但只能作为高级用户的可选增强
- 零门槛替代：**patchright-python**（Apache-2.0，无 license key，Playwright API 直接兼容），代价是要多下载一个专用 Chromium 内核

## 二、强烈推荐（可商用 + 零部署 + 补当前缺口）

| 项目 | 许可 | 补什么缺口 | 集成方式 |
|---|---|---|---|
| capcut-cli | MIT | 直接读写剪映草稿 JSON（字幕/时间轴/模板/长转短），纯本地文件操作，国内创作者刚需 | 插件适配器 |
| MOSS-TTS-Nano | Apache-2.0 | 0.1B 声音克隆，4 核 CPU 实时，代码+权重都可商用，中文支持 | 插件适配器 |
| ddddocr | MIT | 轻量验证码识别，纯本地 | 插件适配器 |
| patchright | Apache-2.0 | 匿名浏览器，无 license key，Playwright 代码零改动 | 可选内核替换 |

## 三、仅作参考或受限制

- **NarratoAI**（MIT, 12k）/ **OpenShorts**（MIT, 10k）：AI 视频剪辑管线设计优秀，但自托管走 Docker/WebUI，我们只提炼 ffmpeg 管线思路，不整套引入
- **ComfyUI / Fooocus**（GPL-3.0）：不能嵌进闭源安装包，只能外部 HTTP API 调用
- **IndexTTS**（NOASSERTION）：商用条款不明，优先用 MOSS-TTS-Nano
- **GPT-SoVITS**（MIT）：star 数据异常（疑似迁移），且每个音色要训练，规模化成本高

## 四、许可证铁律（再次确认）

TTS 领域普遍存在"代码 Apache/MIT、权重 CC-BY-NC（禁商用）"的组合。
**MOSS-TTS-Nano 是少数代码和权重都 Apache-2.0 的**，这是它能进安装包的关键。
每次引入模型类项目，必须同时核实代码许可和权重许可。

## 五、结论

本轮真正值得动手接入的只有 3 个：**capcut-cli（剪映草稿）、MOSS-TTS-Nano（声音克隆）、patchright（可选匿名内核）**。
其余要么有 license 陷阱，要么要求 Docker，要么许可证受限，全部按目录分级处理。

## 六、接入完成与上游复核（2026-11-30）

三个项目均已写入适配层，未安装依赖也能注册，健康检查如实报 `available=False`，不影响主程序。

| 项目 | 落点 | 复核结论 |
|---|---|---|
| patchright | `core/browser_backend.py` | 实测内核启动 PASS，`navigator.webdriver=False`；`config.json → browser.backend` 可切换；真实 LLM 闭环 navigate→click→done PASS（答案："按钮已点击"）。默认仍走标准 Playwright，不动已验证路径。 |
| capcut-cli | `integrations/plugin_adapters.py::CapCutCLIAdapter` | 上游 API 复核：默认分支是 **master**（main 为 404）；`npm install -g capcut-cli` 或 **Windows 免 Node 便携包**；Python 包装器 `pip install capcut` → `capcut.run("quickstart", name, video=..., srt=...)`。MIT。🔴必须锁 **>=0.18.0**（0.17.2 及更早有设备标识泄漏，0.17.0 及更早有命令/过滤注入）。 |
| MOSS-TTS-Nano | `integrations/plugin_adapters.py::MossTTSNanoAdapter` | 上游许可证复核：仓库根 `LICENSE` 确为 **Apache License 2.0**；README 里"未发布前不可再分发"是过时模板文字。权重页 `OpenMOSS-Team/MOSS-TTS-Nano-100M` 元数据 `license: apache-2.0`，多个独立镜像/转换项目交叉确认。CLI 为 `moss-tts-nano generate --backend onnx --prompt-speech ref.wav --text ...`，默认 ONNX CPU 后端，无需显卡。音色按租户目录隔离。 |

### 安全设计（适配层）
- 所有外部命令走 `subprocess` 参数列表，`shell=False`，动作名白名单，名称正则 `_safe_name` 防路径穿越。
- `check_commercial_safety()` 在每个 `invoke()` 入口调用；`commercial_mode=True` 时注册阶段即拒绝受限许可证。
- 参考音频限制 .wav / ≤50MB，合成文本 ≤2000 字，避免租户滥用拖垮本地 CPU。
