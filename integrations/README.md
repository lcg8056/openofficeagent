# OOA 开源项目集成层

## 核心原则

**不把开源项目源码 clone 进 OOA 仓库。** 理由：
1. 许可证冲突（MIT/Apache 可闭源商用，AGPL/自定义许可不可）
2. 依赖地狱（每个项目几百个包，版本互相冲突——已踩过 openai 2.16/3.60 的坑）
3. 升级困难（上游更新无法同步）

正确做法：**注册表 + 适配器 + 服务对接**。外部项目独立部署，OOA 通过统一接口调用。

## 许可证分级（2026-11-30 核实）

| 级别 | 项目 | 许可 | 处理方式 |
|---|---|---|---|
| ✅ 可商用集成 | QwenPaw / Langflow / AiToEarn / AIWriteX / xhs_ai_publisher / postiz-cheap / Easel / LiveTalking | MIT / Apache-2.0 | 可纳入，须保留版权声明 |
| ⚠️ 受限 | FastGPT / Mautic | NOASSERTION | 仅远程 API 调用，或买商业授权 |
| ❌ 排除 | n8n / Dify | Fair-code / 自定义 | 禁止用于对外多租户，已用 Langflow + 自研后台替代 |

**商用模式闸门**：`IntegrationRegistry(commercial_mode=True)` 会拒绝注册受限项目，调用时也会二次校验。

## 文件结构

```
integrations/
├── catalog.json          # 23 个项目清单（许可证/星标/用途/集成方式）
├── base.py               # 适配器基类 + 商用安全闸门
├── registry.py           # 注册中心（注册/调用/健康检查/统计）
├── service_adapters.py   # HTTP 服务适配器（AIWriteX / postiz-cheap，需外部部署）
├── plugin_adapters.py    # 轻量插件适配器（capcut-cli / MOSS-TTS-Nano，不常驻服务）
├── BATCH2_FINDINGS.md    # 第二批项目评估与上游许可证复核
└── README.md
```

## 用法

### A. 轻量能力（默认不装也能启动，推荐）

```python
from integrations.registry import IntegrationRegistry
from integrations.plugin_adapters import register_local_plugins

reg = IntegrationRegistry(commercial_mode=True)   # 对外卖钱模式
register_local_plugins(reg)                        # 注册剪映草稿 + 声音克隆

reg.health_all()   # 未安装时 available=False，如实回报，不虚报可用
reg.invoke("capcut_cli", "list_projects")
reg.invoke("moss_tts_nano", "register_voice",
           tenant_id="t001", voice_name="客服小美", source_wav="ref.wav")
reg.invoke("moss_tts_nano", "synthesize",
           tenant_id="t001", voice_name="客服小美", text="您好，请问有什么可以帮您？")
```

安装指引（租户侧，只在要用该功能时才装）：
- 剪映草稿：`pip install capcut`；或下载官方 `capcut-cli-v*-win-x64.zip` 便携包（无需 Node）。
  🔴必须锁 **>=0.18.0**，旧版有命令注入与设备标识泄漏。
- 声音克隆：上游仓库 `pip install -r requirements.txt && pip install -e .`，
  首次运行自动下载 ONNX 权重；`pynini/WeTextProcessing` 装不上时用 conda-forge 修复（见 BATCH2_FINDINGS.md）。

### B. 外部服务适配器（可选，需自行部署）

```python
from integrations.service_adapters import AIWriteXAdapter

reg.register(AIWriteXAdapter("aiwritex", {"base_url": "http://127.0.0.1:8766"}))
reg.invoke("aiwritex", "generate", topic="...")
```

## 浏览器匿名后端（可选增强）

`core/browser_backend.py` 统一了 Playwright 与 patchright：

```bash
python run_headless.py --check                    # 默认 Playwright
python run_headless.py --check --backend patchright
```

也可在 `config.json` 里设 `browser.backend = "patchright"` 永久切换。
patchright 无 license key、`navigator.webdriver=false`，代价是要额外下载专用 Chromium 内核
（`python -m patchright install chromium`）。**不做默认依赖**，保证"装了就能用"。

## 下一步

1. 多租户后台通过注册中心的开关控制每个租户可用哪些集成
2. 为 QwenPaw（备选大脑）、Langflow（工作流）补适配器
3. ~~把剪映草稿 + 声音克隆接进 GUI 的动作面板~~ ✅ 已完成（`ui/capability_panel.py`）
4. 每次调用走 DeepSeek 网关计量，按租户计费（本地模型/本地能力不计费）

## GUI 入口

主窗口标签栏的「🧰 能力工具」页（固定不可关闭）：
- **🎬 剪映草稿**：填项目名、可选源视频 / SRT、画面比例 → 生成可编辑剪映草稿。
- **🎙 声音克隆**：租户 ID 默认取当前会话名 → 参考音频登记音色 → 选音色、填文本 → 合成 wav。音色按租户隔离。
- 顶部显示能力可用状态；未安装依赖时给出安装指引，不影响主程序启动。
- 所有耗时调用在工作线程执行，界面不冻结。
