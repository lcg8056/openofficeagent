# 竞品「无界科技」技术路线调研与能力对照

> 调研日期：2026-12-08
> 调研对象：`D:\Program Files\super-employee\无界科技.exe`（VersionInfo 1.5.6 / kl_ybty / 约 162 MB）
> 调研方式：静态取证——解包 `app.asar`、读取 `package.json`、路由表、主进程源码、本地服务配置与数据库结构
> 边界声明：**未运行该程序、未抓包**。云端实际能力与界面宣称是否一致未核实。本文只描述代码证据能支撑的事实。
> 用途：供团队快速了解对方技术路线、判断可借鉴范围，以及解释安装包体积差异。

---

## 0. 一句话结论

无界科技是 **「Electron 桌面壳 + 可视化 RPA 编排 + 多平台账号矩阵 + AI 话术获客」** 的营销自动化工具。
它的**架构层**（节点注册表、画布编排、变量传递、接管分档、知识库兜底）值得我们借鉴；
它的**行为层**（微信 iPad 协议登录、企微 DLL 注入、群控多开、概率化群发、接口监听/模拟）与 OOA 宪法红线直接冲突，**禁止照搬**。

安装包体积差异不是"他们优化好、我们没优化"，而是**技术路线根本不同**：对方是 JS/Chromium 单栈，我们是 Python 科学计算全栈 + 双浏览器内核。

---

## 1. 无界科技技术路线

### 1.1 技术栈（`package.json` 实据）

| 类别 | 依赖 | 作用 |
|---|---|---|
| 桌面壳 | Electron（随 exe 内置 Chromium） | 单 exe 约 162 MB，安装目录约 200 MB |
| 前端 | Vue 2.7 + Element UI + ECharts + vuedraggable | 21 个功能菜单、数据罗盘 |
| 流程编排 | `@logicflow/core` 2.2.5 | 可视化工作流画布 |
| 执行器 | `playwright` 1.56.1 | 浏览器自动化 |
| 执行器 | `@nut-tree-fork/nut-js` 4.2.6 | 桌面级鼠标键盘自动化 |
| 本地存储 | `better-sqlite3` 9.6.0 + `electron-store` | 本地任务/配置持久化 |
| 通信 | `axios` + `ws` + `protobufjs` + `mqtt-packet` | 云端 API、WebSocket、协议消息 |
| 其他 | `electron-updater` / `electron-log` / `adm-zip` / `xlsx` / `jsencrypt` / `encryptlong` | 自动更新、日志、压缩、表格、加密 |

业务代码是 webpack 打包后的多 chunk（`main.js` 928 KB、`renderer.js` 2 MB、chunk 0~79），`app.asar` 28.5 MB。

### 1.2 架构分层

```
┌─ 表现层：Electron + Vue2 + Element UI + 21 个功能菜单 + 数据罗盘
├─ 编排层：LogicFlow 画布 + 43 个技能节点 + workflow.spawn / dispatchBatch + 断点 + 变量插值
├─ 执行层：Playwright（网页） + nut-js（桌面键鼠） + 崩页截图 reload 自愈
├─ 本地服务：Go 微信 iPad 协议服务(8099) + Redis + SQLite + 企微 Helper DLL
└─ 云端：api-m.minicps.com + AI 话术接口 + 授权/算力点计费 + 部门员工权限
```

### 1.3 技能节点系统（核心资产）

`main.js` 中注册了 **43 个节点**，分 10 类：

| 分类 | 节点 |
|---|---|
| 基础 | 开始 / 结束 / 等待 |
| 变量存储 | 存储变量 / 移除变量 |
| 脚本联动 | 异步调用脚本 / 批量派发脚本 |
| 流程控制 | 条件分支 |
| 浏览器 | 启动浏览器 / 打开页面 / 刷新页面 / 新建页面 / 切换页面 / 关闭浏览器 |
| 页面操作 | 等待元素 / 探测元素 / 点击元素 / 填写内容 / 聚焦元素 / 清空输入框 / 鼠标滚动 / 页面滚动 / 元素内滚动 / 鼠标移入 / 选择下拉项 / 上传文件 / 页面截图 |
| 键盘输入 | 元素内按键 / 全局按键 / 向焦点逐字输入 / 向焦点直接输入 |
| 数据提取 | 获取文本 / 获取元素属性 / 统计元素数量 / 获取页面信息 |
| 脚本注入 | 执行页面脚本 / 注册初始化脚本 |
| 网络接口 | 等待接口请求 / 等待接口响应 / 开始监听接口 / 等待监听结果 / 结束监听接口 / 模拟接口响应 |

编排引擎支持：`workflow.spawn` 子流程、`workflow.dispatchBatch` 批量派发、断点（breakpoints）、变量插值（`config` / `inputVariables` / `extraVariables`）。
浏览器配置支持：独立浏览器程序路径、storageState 登录状态文件、自定义 UA、headless 开关、默认超时。
容错：检测到渲染进程崩溃 → 保存截图 → `page.reload()`；弹窗默认 `accept()`。

### 1.4 微信 / 企微本地服务

- `resources/wecom/`：`localhost_serve.exe`、`Loader.dll`、`Helper_4.1.39.6004.dll`、`config.ini` → 企微 PC 端增强/注入路线。
- `resources/wxipad/`：完整 Go 微信 iPad 协议服务。证据：
  - 日志 `wxconnectmgr.go:162` 记录"总链接数量 / 未登录 / 在线 / 离线"；
  - `assets/setting.json`：`port 8099`、`redisConfig`、`dbType sqlite`、`httpSyncMsg` / `wsSyncMsg`、消息同步 URI `http://127.0.0.1:8898/msg/receive/{0}`、`workerpoolsize 500`；
  - `assets/meta-inf.yaml`：`service: wechat`、`build_version: 588`；
  - `data/wechat.db`：`user_info_entity` / `device_info_entity` / `license_key` / `command`（A101/A111 等命令码）/ `mod_contact_db` / `add_msg_db`；
  - 自带 Swagger 文档、Redis for Windows、CA 证书目录。
- 云端：`config.conf → baseURL: https://api-m.minicps.com`；`/api/sale/deepchat`、`/api/sale/openai`、`/api/sale/chat_stream`、`/api/commercial/rights/batch/get`。

### 1.5 功能菜单全景（21 项路由）

`AI创作` / `短视频矩阵` / `数字人短视频` / `Sora2` / `AI拓客` / `AI个微` / `聊天任务` / `好友任务` / `朋友圈任务` / `通讯记录` / `AI企微` / `AI人事` / `AI法务` / `企业智库` / `账号激活码` / `企业管理` / `数据罗盘` / `培训内容` / `更新记录` / `首页` / `法务检索`。

获客侧细节（chunk 高频词与源码证据）：抖音 / 快手 / 小红书 / 视频号的内容采集、私信、评论、关注、点赞；私信/关注间隔随机化、"防风控处理"；SOP 精准群发、朋友圈任务、群发引擎、加好友引擎；公共/私有话术、知识库问答、AI 接管四档（AI接管 / 人工 / AI辅助 / 仅关键词）、无答案时话术回归、禁止模糊回复；算力点计费、部门员工权限、账号激活码。

---

## 2. OOA（智办）能力现状

### 2.1 技术栈

Python 3.12（`.venv` 唯一）+ PyQt6（含 WebEngine 内嵌浏览器）+ PyInstaller 打包 + Inno Setup 封装。
核心真源：`core/agent_constitution.py`（宪法 S1-S7 + 六类）、`core/agent_sop.py`（作业标准 P1-P8）、`core/browser_engine.py`、`core/page_adapter.py`（唯一观察层）、`core/browser_task_state.py`（一句话→一路执行账本）、`core/commander_risk.py`、`core/board_executor.py`。

### 2.2 已有能力（与对方对照）

| 能力域 | OOA 现状 |
|---|---|
| 任务入口 | 左侧对话 → `CommanderPage.submit_intent()` → 风险判定 → 场景派发；禁止直接 `emit(page.submit_request)` |
| 浏览器代理 | 真人式逐步操作（一页页翻 / 逐条读 / 逐处填 / 逐次点）；`page_adapter` 唯一观察层；站点档案 `site_profiles`；任务账本 `browser_task_state` 逐项核验 done |
| 桌面代理 | 焦点交接链式真源（input_focus_requested → 主线程 → hand_off_focus_to_agent）；敏感动作逐项批准、60s 令牌、fail-closed |
| 微信个人号 | 30s/轮下限、1 条/轮、好友≤200、历史≤40 屏、`reserve_send→commit/cancel`、who\|when\|text 去重、假成功零容忍；只草拟/确认 |
| 智聊 | 独立自动聊天 Agent，发送需 `im_risk_policy` 授权 + `agent_delivery_gate` 四查；对外明示 Agent 代发 |
| 电商代运营 | 浏览器 + 桌面 + 微信协同；逐次确认；不代付款/法律意思表示/批量骚扰 |
| 外部渠道 | `ChannelAdapterV2` + `channel_gateway` + 企微加密 + DPAPI 草稿→脱敏确认卡→用户拍板，`external_send_ready=false` |
| 身份与数据 | `jkgj:<uid>` 账号域、未登录 fail-closed、JWT sub 隔离、AES-GCM 字段级加密、微信个人号正文永不上云 |
| 社区 | 服务端权威的内部论坛（`routes/ooa_community.py`） |
| 可视化编排 | **缺**（纯文本对话 + 场景页栈，无节点画布） |
| 多平台账号矩阵 | **缺，且按红线不做** |
| 数字人 / 短视频生成 | **缺，不在定位内** |

### 2.3 不可协商的红线（对照时务必守住）

- 浏览器代理 = 模拟真人逐步操作；**禁接口请求、私有 API、一次拿全量、批量并发**。
- 单一真源：宪法 `core/agent_constitution.py` + 作业标准 `core/agent_sop.py`，宿主不手抄。
- 微信个人号只草拟/确认，不放宽；对外发送 / 资金 / 不可逆 / 发布 / 敏感动作一律 confirm。
- 写操作统一走 `core/board_executor.py`；接口成功 ≠ 送达。
- 开机自启恒禁；产品图标唯一 `ui/icons/oab.ico`；账号域 `jkgj:<uid>`。

---

## 3. 能力对照矩阵

| 维度 | 无界科技 | OOA | 判断 |
|---|---|---|---|
| 产品定位 | 私域获客营销自动化 | 真人式个人网页/办公效率 Agent | 根本不同，不做对标 |
| 编排方式 | LogicFlow 画布 + 43 节点 | 文本对话 + 任务账本 | **OOA 缺画布层** |
| 浏览器执行 | Playwright 直接驱动 | Playwright/Edge + page_adapter 观察层 | 双方都强，OOA 约束更严 |
| 桌面执行 | nut-js 键鼠 | 自研焦点交接 + 敏感令牌 | 各有千秋 |
| 微信路线 | iPad 协议 + 群控 | 官方能力 + 逐次确认 + 正文不上云 | **OOA 走合规路线** |
| 企微路线 | Helper DLL 注入 | 官方 API + 加密 + 用户拍板 | **OOA 走合规路线** |
| AI 话术 | prompt + 知识库 + 四档接管 | 多 LLM 网关 / 智聊 / 人格化 | 对方的话术兜底结构可借鉴 |
| 账号矩阵 | 多设备多账号 | 单账号域 `jkgj:<uid>` | **红线，不借鉴** |
| 风控对抗 | 随机间隔 / 防风控 | 不做批量、不做对抗 | **红线，不借鉴** |
| 计费 | 算力点 / 激活码 | 会员订阅设计（未接） | 可参考计量思路 |
| 数据分析 | 数据罗盘 | 有统计但无统一看板 | 可借鉴 |
| 安装包 | 约 200 MB | 484~711 MB zip | 见第 5 节 |

---

## 4. 可借鉴点与禁区

### 4.1 建议借鉴（架构层，逐项推进）

| 优先级 | 借鉴点 | 落地方式 | 红线检查 |
|---|---|---|---|
| P0 | 节点注册表 + 画布编排 + 变量/子流程 | 新建 `core/agent_nodes.py` 定义节点 schema 与注册表，接 `browser_task_state` 账本；**不碰**接口监听/模拟节点 | 只包装现有 `page_adapter` 观察动作，不绕确认 |
| P1 | 崩页截图 + reload 自愈、断点续跑 | 在浏览器主循环加崩溃检测与断点检查点 | 不自动重放已确认的写操作 |
| P1 | AI 接管四档模型 | 把"AI接管/人工/AI辅助/仅关键词"做成显式档位，与确认卡对齐 | 人工档与敏感令牌优先 |
| P2 | 无答案→话术回归→禁模糊回复 | 智聊知识库 prompt 结构复用 | 对外发送仍走四查 |
| P2 | 数据罗盘统计维度 | 执行量 / 成功率 / 人工接管率看板 | 只留摘要，不写 PII |

### 4.2 禁止照搬（行为层）

- 微信 iPad 协议登录、企微 DLL 注入、群控多开、设备矩阵 → 违反平台合规、封号风险、与"官方能力 + 逐次确认"路线冲突。
- 概率化私信/关注、"防风控处理"、批量骚扰 → 违反"不做批量、不做风控对抗"红线。
- 接口监听 / 模拟响应 / 执行页面脚本节点 → 与"page_adapter 唯一观察层、禁接口请求、禁私有 API"直接冲突。
- 数字人换脸 / 音色克隆 → 合规风险，且不在 OOA 定位内。

---

## 5. 安装包体积差异分析

### 5.1 实测数据

| 对象 | 主 exe | 安装/压缩包 | 说明 |
|---|---|---|---|
| 无界科技 | 162 MB（单 exe，Electron + Chromium） | 约 200 MB | `app.asar` 仅 28.5 MB；Chromium 运行时随 exe |
| OOA 1.0.2 | 智办.exe 52 MB | `智办-Win64-1.0.2.zip` 484 MB | `_internal` 未压缩 1.1 GB |
| OOA 1.0.1 | 52 MB | `OpenOfficeAgent-Win64-1.0.1.zip` 477 MB | 同上 |
| OOA 1.0.0 | 52 MB | `OpenOfficeAgent-Win64-1.0.0.zip` 711 MB | 历史包，已激进瘦身 |

> 注：`installer/Output/` 下还有 `_POLLUTED_1.0.1_corrupt.zip`（2.0 GB）等废弃产物，是历史污染文件，不是当前交付件。

### 5.2 OOA 体积大头（`dist/OpenOfficeAgent/_internal` 实测）

| 组件 | 体积 | 来源 |
|---|---:|---|
| PyQt6 | 502 MB | `Qt6WebEngineCore.dll` 204 MB + `qtwebengine_devtools_resources.debug.pak` 75 MB + `devtools_resources.pak` 11.6 MB + Qt6Core/Gui/Qml/Quick 等 |
| cv2 | 126 MB | `cv2.pyd` 90 MB + `opencv_videoio_ffmpeg510_64.dll` 41 MB |
| playwright | 110 MB | 自带 `node.exe` 100 MB |
| tools | 86 MB | `capcut-cli/runtime/node.exe` 87 MB（**第二份 Node 运行时**） |
| onnxruntime | 45 MB | CPU 推理运行时 |
| `_duckdb.pyd` | 44 MB | 分析型 DB |
| rapidocr | 31 MB | 两个 ONNX 模型 21 MB + 9.9 MB |
| numpy.libs | 21 MB | OpenBLAS |
| matplotlib / grpc / PIL | 15 / 13 / 13 MB | 图表、RPC、图像 |

### 5.3 差异根因

1. **技术栈不同**：对方 JS/Chromium 单栈，Chromium 装在 exe 里且压缩率高；我们是 Python 科学计算全栈，`.pyd` 与 `.dll` 压缩收益低。
2. **双浏览器内核**：PyQt6 WebEngine（502 MB）本身就是一套 Chromium；又带 Playwright 的 `node.exe`（100 MB）+ 浏览器驱动，等于两套。
3. **两份 Node 运行时**：Playwright 一份 100 MB + capcut-cli 一份 87 MB。
4. **OCR/视觉栈**：cv2 126 MB + onnxruntime 45 MB + rapidocr 31 MB，对方无对应能力。
5. **可选能力全打包**：duckdb 44 MB、matplotlib 15 MB、grpc 13 MB 等属于可选依赖，按"装了就收"进了包。
6. **spec 已做过激进瘦身**：`installer/ooa.spec` 显式 excludes `torch/torchvision/torchaudio/transformers` 等，省约 600 MB；1.0.0 的 711 MB 是瘦身前。

### 5.4 后续瘦身空间（按收益排序，需用户拍板）

| 措施 | 预估收益 | 风险 / 前提 |
|---|---:|---|
| 去掉 `qtwebengine_devtools_resources.debug.pak`（75 MB 调试资源） | ~75 MB | 低，需验证 H264 与开发者工具不受影响 |
| capcut-cli 复用 Playwright 的 Node 或改系统 Node | ~87 MB | 中，需确认 CLI 兼容性 |
| cv2 改用精简构建 / 延迟外挂下载 | ~90 MB | 中，需确认图像功能路径 |
| matplotlib / duckdb / grpc 改可选插件按需下载 | ~70 MB | 中，需保证懒加载兜底 |
| WebEngine 改系统 WebView2（已有 POC，未启用） | ~300 MB+ | 高，需真机目视全链路 |

> 客观提醒：体积不是纯技术指标，是功能集合的映射。对方不做 OCR、不做本地 LLM、不做桌面键鼠、不做 Python 科学计算，体积天然小。不要为了数字好看牺牲已交付能力。

---

## 6. 推进计划（已按"核心逻辑与界面不变"边界修正）

**边界（2026-12-08 用户拍板）**：可以借鉴对方优秀之处（含插件），但**核心运作逻辑和界面不能变**。
因此所有借鉴点只能落在 `plugins/` 外围，不新增 core 模块、不改 UI、不改主链路。

1. **已完成**：静态调研与本文；确认 OOA 已有 `workflow_tool` + `core/workflow.py`
   （六要素工作单：目标/输入/步骤/逻辑/验收/汇报，支持步骤依赖、模板 save/load）。
2. **已撤销**：曾尝试的 `core/agent_nodes.py` 节点注册表 PoC，与现有 `workflow_tool` 职责重叠，
   已删除并从 git 暂存移除，**不进交付**。避免仓库里出现两套编排描述。
3. **已落地（均在插件层，2026-12-08）**：
   - `plugins/tools/reply_fallback_template/`：借鉴对方"无答案→话术回归→禁模糊回复"
     的 prompt 结构，产出 `fallback_prompt` / `draft_reply`（**仅草案，标"需人工确认"**），
     并复用 `core.workflow` 的 save/load/list 做工作单模板库；零核心改动、不发送。
   - `plugins/tools/ops_metrics/`：数据罗盘，从 `browser_task_state.summary()` 的
     脱敏摘要生成执行量 / 完成率 / 人工接管率 / 失败数报告（Markdown 文件），不改界面。
   - 自检 `tools/smoke/verify_borrowed_plugins_1208.py`：**28 PASS / 0 FAIL**；
     `PluginManager` 实测能发现两个新插件。
4. **待用户拍板**：两个新插件**默认不在商业白名单**（`core/plugin_commercial_whitelist.py`
   返回 False），这是"未审核插件不进商业交付"的安全设计。如需随商业构建交付，
   需人工审核后显式加入白名单——本次未擅自修改。
5. **后续**：体积瘦身按第 5.4 节逐项评估、逐项用户拍板。
6. **禁止**：任何涉及协议登录、群控、接口监听/模拟、批量群发的实现；任何 core / UI 改动。

---

## 附录：取证方法（便于复核）

`app.asar` 头结构非标准：offset 0 = u32(4)，offset 4 = u32(含对齐头长 3804828)，offset 12 = u32(JSON 长 3804818)，JSON 自 offset 16 起，**数据区 = 8 + u32@4 = 3804836**（比 `16 + jsonlen` 多 2 字节对齐）。
解包脚本：`C:\Users\Administrator\AppData\Local\Temp\ooa_asar_tool.py`（list / cat / grep / extract），源码解包到 `C:\Users\Administrator\AppData\Local\Temp\wujie_dist`。
以上临时文件均在项目外，不进仓库。

**相关文档**：[不可协商的红线](COMPLIANCE-REDLINES.md) · [浏览器自动化套件](browser-automation-kit.md) · [架构审查](ARCH-REVIEW-20261207.md) · [成本优化](cost-optimization.md)
