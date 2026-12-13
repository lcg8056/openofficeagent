# 智办 轻量本地一体化架构（2026-11-30 定稿）

> 🔴 本架构服从[不可协商的红线（最高原则）](docs/COMPLIANCE-REDLINES.md)：真实个人助手，一切以真人行为为基准，绝不碰不合规不合法事项；不做批量、不用 API 替代 UI、不碰风控对抗、不做无人值守循环。本文任何设计与红线冲突，以红线为准。

## 〇、产品定位与口径总纲（2026-12-07 用户定调，最高口径）

本节是全局口径的唯一真源，任何文档/代码/宣传与本节冲突，以本节为准：

1. **产品定位**：智办 已经升级为**全面智能本地电脑代理 Agent**——装在用户本地电脑上、
   能替用户操作浏览器/桌面/IM 的智能代理软件。不再是单一功能的"网页办公代理"。
2. **软件形态**：**多用户终端软件**（每台终端装一份、服务一个用户/一个团队），
   **不是 SaaS 多租户平台**。"多租户"是历史设计错误口径，全局文档与代码已按
   "多用户终端"修正；代码中保留的 `tenant_id` 字段只是**本地用户/终端数据隔离键**，
   不是商业多租户概念，禁止再按"租户/订阅/平台方"口径解释与传播。
3. **生态构成**：智办 生态 = 驾驶舱主程序 + **独立项目矩阵**（全能管家、智聊等）。
   微信代理（桌面替身）只是生态中的**一个有人值守产品**，不是全部；
   生态整体同时包含**有人值守与无人值守两类业务形态**——微信代理红线（有人值守、
   急停、确认制）只约束微信代理自身，不外推为全生态红线；无人值守形态由各业务
   按自身风险闸门与合规红线自行约束。

## 〇·2、核心执行哲学：界面优先 + 安全 API 可接入（2026-12-12 拍板；2026-12-13 修订）

> 🔴 **本节是智办工作原理的唯一权威定义**。任何开发者、贡献者、用户理解智办如何工作、为何合规、能力边界在哪里，均以本节为准；对外宣传、插件文档、代码注释涉及执行原理时必须引用本节口径。
> 本节与 [COMPLIANCE-REDLINES.md §红线第 2 条（优先 UI，允许安全 API）](docs/COMPLIANCE-REDLINES.md)、[CORE-CAPABILITY-本机软件与网页全自主执行.md §0](docs/CORE-CAPABILITY-本机软件与网页全自主执行.md) 三位一体——红线是负面禁令、本节是正面哲学、CORE-CAPABILITY 是能力展开。
> 🔴 **2026-12-13 用户书面修订**：不是"一律拒绝 API"。官方公开 API、软件自带的安全 API（如 Office COM）、用户显式提供凭据的 API 允许接入；仍然禁止抓包还原的隐藏接口、逆向私有协议、hook/注入、绕过登录/验证码/支付/风控。

### 〇·2.1 一句话定义

**智办默认在用户自己正在用的软件界面上，模拟真人的眼睛（OCR 读屏）+ 手（键鼠点击/输入）一步步完成操作，用户全程看得见每一步；当且仅当存在公开文档的官方 API / 软件自带安全 API / 用户显式提供的凭据时，可以按"可审计、可急停、不绕风控"的条件接入。不调用抓包还原或逆向得到的隐藏接口、不注入进程、不 hook 消息、不截包。**

### 〇·2.2 三条核心原理

| # | 原理 | 说明 |
|---|---|---|
| **P1 界面优先，安全 API 可接入** | 默认走 **OCR 文字定位（`desktop_twin.perception.locate_text`）** 或 **模板匹配（`desktop_visual.locate_template`）** 找坐标，再由 **`desktop_agent.click` / `press` / `type_text`** 原子操作完成。若该软件/平台提供**公开文档的官方 API**、**自带安全 API（如 Word/Excel COM ProgID）**，或**用户显式提供凭据的 API**，允许接入（须留痕、可急停、不绕过安全机制）；接入失败回落 UI。**禁止**抓包还原/逆向得到的私有接口、dylib 私有函数、隐藏 HTTP 内部接口。 |
| **P2 模拟真人操作** | 每个动作的速度、间隔、轨迹都以真人节奏为基准——按键间有 20–50ms 的随机抖动、点击前有 200–400ms 的视觉确认、长文案输入采用"分段 + 每段回读确认"的真人式节奏。绝不做"100ms 点 N 下"这类人类不可能的轨迹，这既是安全（不触发平台风控阈值），也是合规（不冒充机器行为）。 |
| **P3 用户看得见** | 所有自动操作都发生在用户自己正在使用的软件窗口里，窗口在前台、用户屏幕上实时可见。每一个点击、每一次输入都能用肉眼观察到——就像用户自己在操作一样。执行过程中用户随时可以用键盘急停（`guard.KS`）、随时可以手动接管。智办不做"后台静默自动化"、不做"窗口隐藏时偷偷跑"。API 通道同样要留痕、可审计、可急停。 |

### 〇·2.3 这为什么合规？

智办 **100% 合规**，因为：

1. **没有绕过平台安全机制**——涉及登录、密码、支付、验证码、敏感操作时，智办会停住，让平台软件自己的安全弹窗（UAC/登录框/支付确认/验证码/发布确认页）弹出来，由真人在系统界面里完成。智办不代填密码、不破解验证码、不绕过 UAC。
2. **没有获取用户不该获取的权限**——所有操作都走用户正常能触达的界面路径或官方授权 API；没有代码提权、没有进程注入、没有 hook 系统 API。
3. **没有违反平台服务条款**——主流平台的服务条款禁止的是"用自动化批量骚扰/刷量/诈骗"，智办做的是"一对一替真人操作、全程可见、速度轨迹像真人"，属于个人效率工具范畴；API 接入只使用官方文档公开、用户已授权的接口。
4. **没有隐藏 API 滥用**——智办不调用抓包/协议还原/逆向得到的 API 端点；官方 API 与软件自带安全 API 属于允许范围，且必须留痕可审计。

### 〇·2.4 能力边界：智办能做什么、不能做什么

**智办能做的（理论上 = 用户能做的一切）：**
- 打开任意用户已安装的软件（浏览器/微信/飞书/Office/记事本/小红书/……）
- 在软件界面里点击按钮、输入文字、切换页面、打开链接、选择文件
- 读取界面上的文字（OCR）、理解界面结构、决定下一步操作
- 跨软件搬运内容（A 软件里读一段 → B 软件里写进去）
- 发布朋友圈/公众号文章/小红书笔记（通过 OCR 定位 + 键鼠操作完成）
- 整理文件、批量改名（通过文件管理器界面完成）
- 用官方 API / 软件自带安全 API（如 Office COM）执行该软件允许的自动化（2026-12-13 修订放行）

**智办不做的（红线边界内）：**
- 不代填密码、不代输验证码、不代点支付确认——涉及资金/登录的环节由真人接管
- 不做批量群发/批量评论/批量私信——一对一替真人操作
- 不伪造浏览器指纹/不换 IP/不破解验证码——不碰风控对抗
- 不调用抓包还原/逆向得到的隐藏接口、不 hook、不注入——隐藏 API 仍禁止（官方 API 不受此限）
- 不在后台静默运行——所有操作用户看得见

### 〇·2.5 为什么能实现"一次建模，全量覆盖"

各大平台的界面布局相对稳定——微信朋友圈入口永远在那、公众号发布按钮永远叫"发表"、小红书笔记编辑页永远有"下一步"。所以：

1. **每个软件/场景只需完成一次桌面工作流建模**（`Step1 定位 → Step2 点击 → Step3 输入 → Step4 回读确认`），这套模型对所有用户都通用。
2. **LLM 负责理解用户口语意图 → 选工作流 + 草拟内容**（`brain.propose` + `LLMGateway.chat_text`），桌面模拟层负责"照工作流跑"。
3. **变化由 OCR + LLM 自适应**——界面微调（按钮换颜色、位置移了几个像素）由 OCR 的 `locate_text` 容错处理；场景变化由 LLM 的 capability planner 选对工作流。
4. **首次建模覆盖 ≈ 100% 用户场景**——因为智办不是"为每个用户定制自动化"，而是"为每个软件/场景建一套真人式操作流程"，这套流程对所有安装了该软件的用户通用。

### 〇·2.6 代码真源映射（开发者速查）

| 原理 | 代码入口 | 位置 |
|---|---|---|
| OCR 读屏 + 文字定位 | `perception.ocr()` + `perception.locate_text()` | `private-core/desktop_twin/perception.py` |
| 桌面原子操作（click/press/type/wait） | `desktop_agent.click()` / `.press()` / `.type_text()` / `.wait()` | `private-core/desktop_twin/desktop_agent.py` |
| 模板匹配定位 | `desktop_visual.locate_template()` | `private-core/desktop_twin/desktop_visual.py` |
| LLM 统一网关（本地 Ollama 优先 / 云端 DeepSeek 兜底） | `LLMGateway.chat_text()` | `gateway/llm_gateway.py` |
| LLM 草拟（含租户记忆/知识库/敏感策略闸门） | `brain.propose()` | `private-core/desktop_twin/brain.py` |
| 微信真机原子（send_from_dialog 三道闸门 + OCR 三态） | `wechat_agent.send_from_dialog()` | `private-core/desktop_twin/wechat_agent.py` |
| 桌面执行桥接层（把 executor 接口适配成桌面原子调用） | `make_wechat_executor()` + `_publish_moments_via_desktop()` | `core/wechat_executor_bridge.py` |
| 桌面发布原子链（朋友圈发布 8 步真人模拟） | `_publish_moments_via_desktop()` | `core/wechat_executor_bridge.py` |
| 能力编排 + confirm/verify 闸门 | `autonomous_orchestrator._execute_step()` | `core/autonomous_orchestrator.py` |
| 急停保护 | `guard.KS.allow()` | `core/guard.py` |
| publication 红线（REAL_PUBLISH_EVIDENCE 校验） | `validate_channel_receipt()` | `core/publication_chain.py` |

## 〇·3、云端大模型只在服务端配置（2026-12-13 用户书面拍板，最高口径）

> 🔴 **一句话：DeepSeek / Qwen-VL 等云端大模型只在服务端配置凭据；用户电脑、开发机、安装包一律不配置、不持有模型 Key。**
> 本地 `config.json` 里 `llm.api_key` 为空、`llm.managed_by_platform=true` 是**正确状态**，不是"云端大模型没配置"。
> 本节与 [LLM-USAGE-CREDITS-CONTRACT.md](docs/LLM-USAGE-CREDITS-CONTRACT.md) 互为补充：本节定"谁配 Key"，契约定"怎么计费、怎么调"。

### 〇·3.1 为什么必须写死在文档里

历史上多次出现"开发者看到本地 `api_key` 为空 / 视觉 provider 不可用 / 服务端返回 503，就判定云端大模型未配置，然后去加本地 Key 或直连 provider"的错误修法。真实边界是：

1. **凭据只在服务端**：服务端凭据库持有上游 Key（`services.llm_central` 等），`/api/ooa/llm/chat` 用服务端凭据调用上游。
2. **模型清单只在服务端**：客户端只能拿到 `ooa_llm_models` 白名单下发的 `key/label/倍率`，拿不到 `provider/model_id/base_url/Key`。
3. **客户端零明文 Key**：终端只持有 `user_id → model_key` 的选择结果；未登录时云端模型能力 **fail-closed**，这是设计而不是缺陷。

### 〇·3.2 正确判据（排障按这个顺序，不要先怀疑本地配置）

| 步骤 | 判据 | 说明 |
|---|---|---|
| 1 | 是否已登录 | `core.data_source.canonical_tenant()` 非空（`jkgj:<uid>`）；未登录必然不可用 |
| 2 | 网关总开关 | `config.json` 的 `gateway.enabled=true` |
| 3 | 服务端模型白名单 | `GET /api/ooa/llm/models` 能返回列表 |
| 4 | 服务端凭据与额度 | `/api/ooa/llm/chat` 返回 503/402 时，根因在**服务端凭据、白名单或积分**，不在终端 |
| 5 | 视觉能力 | 除上述外还要求非 `local_only`；不满足时 `vision_provider.available()` 为 False，如实写"未采集" |

### 〇·3.3 代码真源

| 能力 | 入口 | 说明 |
|---|---|---|
| LLM 统一出口 | `core/llm_key_path.gateway_chat()` / `gateway.llm_gateway.LLMGateway.chat()` | 新增调用点只能从这里取 chat，不再各自决定 provider |
| 账号契约客户端 | `core/jkgj_api_client.py` + `core/llm_accounting.py` | 预留/结算/白名单；Key 不下发 |
| 云端大脑 | `core/cloud_brain_client.py` | 认知调用同样走账号级 `/api/ooa/llm/chat`，客户端零明文 Key |
| 视觉 | `core/vision_provider.py`、`core/vision_semantics.py` | 服务端 VL；未登录/`local_only` 显式不可用 |
| 契约全文 | `docs/LLM-USAGE-CREDITS-CONTRACT.md` | 接口、积分、审计、禁用项 |

### 〇·3.4 开发者禁止事项（违反即回退）

- 禁止在代码、`config*.json`、安装包、测试脚本里写任何模型 `api_key` / `base_url` / `model_id` 明文。
- 禁止把"本地无 Key"当成 bug 去修（会退回明文直连；2026-12-10 已有事故记录）。
- 禁止在 UI 增加 Key / 接口地址 / 模型名输入控件；模型选择只接受后台白名单。
- 新增 LLM 调用点必须经 `llm_key_path.gateway_chat()`，并接受"未登录 fail-closed"，不得静默回落本地直连。

## 〇·补、当前模块地图（2026-12-07，动态事实口径）

> 下文一到十八节是"补丁编年史"（按时间记录每次修复的来龙去脉），**不是当前结构说明**。
> 要看"现在系统由什么组成"，以本节为准。模块数量会随插件增减变化，用命令实测，不写死数字。

**分层结构**（自底向上）：

| 层 | 目录/模块 | 职责 | 备注 |
|---|---|---|---|
| L0 身份与数据真源 | `core/data_source.py`、`core/unified_context.py`、`core/agent_memory.py` | `jkgj:<uid>` 用户数据域、统一上下文、按租户隔离记忆 | 身份 = jkgj users + JWT sub |
| L1 执行与闸门内核 | `core/agent_runtime.py`、`core/board_executor.py`、`core/action_guard.py`、`core/desktop_tool_runtime.py` | 唯一任务内核、写操作单一出口、风险分级闸门、桌面工具强契约 | D3 目标：三套循环收敛到 agent_runtime 单核（未做） |
| L2 编排与场景 | `core/commander*.py`、`core/commander_runtime_fabric.py`、`core/agent_data_hub.py`、`core/community*.py` | 总指挥、统一运行时编组、只读数据中枢、社区闭环 | 详见 `docs/ARCHITECTURE-COMMANDER-RUNTIME-FABRIC.md`；CLI/GUI 双入口仍待进一步收敛 |
| L3 感知与值守 | `private-core/desktop_twin/`、`core/dialog_*.py`、`core/autoloop*` | WGC 抓帧 + OCR 感知、对话框意图、微信值守 | OCR 单点脆弱（D2 待 UIA PoC） |
| L4 通道与生态 | `core/channels/`、`core/wecom_kf_bridge.py`、`integrations/`、`market/` | 企微客服、AIM 官方桥、外部开源项目、插件市场 | 市场已加 token 鉴权 + zip-slip（D4 已做） |
| L5 GUI 表现层 | `ui/main_window.py`、`ui/task_pages.py`、`ui/commander_page.py`、`ui/im_workbench_page.py` 等 | 右侧 QTabBar 业务页 + 左侧常驻总指挥对话 | 页面栈 0~8，新页只能追加 |
| L6 插件生态 | `plugins/tools/`、`plugins/skills/`、`plugins/llm/` | 工具/技能/LLM 适配插件 | **数量动态**：`ls -d plugins/tools/*/ \| wc -l` 等实测；README 不再写死数字 |
| L7 商业与发布 | `gateway/`、`installer/`、`private-cloud/` | LLM 网关计费、打包发布、私云（路线分叉残留） | gateway 注释已按多用户口径清理（D6） |

**动态计数**（2026-12-07 实测）：`plugins/tools` 59 + `plugins/skills` 3 + `plugins/llm` 1 = **63 个插件目录**。
下次核对用命令：`for d in plugins/tools plugins/skills plugins/llm; do echo -n "$d: "; ls -d $d/*/ 2>/dev/null | wc -l; done`。

## 一、核心决策：不做重型外部服务部署

**砍掉 AiToEarn 完整部署。** 原因：它是 16 个 Docker 容器（MongoDB 副本集 + Redis + RustFS + AI 服务 + 后端 + 前端 + Nginx），要求终端用户装 Docker、配数据库。这违反商业模式三原则：

1. 用户本地安装就能用 —— 没人愿意为自动化工具装一套数据库集群
2. 少用外部 API —— 它的发布能力依赖官方 aitoearn.cn 服务
3. 低部署成本 —— 16 容器 = 运维噩梦

**替代方案**：智办 用浏览器自动化登录各平台 Web 端操作，不需要平台 API。这是最初"浏览器即操作系统"的思路，也是差异化卖点。

## 二、用户装了什么

一个安装包 `智办-Setup-x.x.x.exe`，双击安装，安装器自动完成：
- GUI 主窗口（PyQt6）
- Chromium 内核（Playwright）
- 50 个内置插件（已全绿）
- 本地模型 Ollama（按硬件推荐 1.5b/3b/7b/14b，ModelScope 国内镜像加速）
- 本地 SQLite 数据库（零数据库部署）

用户不需要装 Docker、不需要装数据库、不需要配 API（除非要用云端增强）。

## 三、钱怎么赚（统一网关）

`gateway/llm_gateway.py` 是商业核心（口径：这里的"租户"已按 2026-12-07 总纲修正为**本终端用户**，`tenant_id` = 本地用户隔离键）：

| 能力 | 实现 |
|---|---|
| Key 不泄露 | DeepSeek Key 只存本终端 config.json / 服务端，终端用户只拿 user_id |
| 按量计费 | 每次云端调用记 prompt_tokens + completion_tokens，从用户额度扣（线上判权归 jkgj 账号体系） |
| 加价续租 | `topup(user_id, tokens)` 加额度，价格由运营定 |
| 总开关 | `set_all_enabled(False)` 一键停全部；`set_tenant_enabled` 停单个用户 |
| 本地优先省钱 | 简单任务（点击/填表/读取）走本地 Ollama，0 费用；复杂任务才走 DeepSeek |
| 零外部数据库 | SQLite 本地文件 `data/gateway.db` |

已验证：建租户 → 真实调用扣 41 token → 停用后拒绝调用 → 用量可查。

## 四、平台发布（浏览器自动化）

`gateway/publish_skill.py`：

- 支持小红书/抖音/公众号/快手/B站/视频号 6 个平台 Web 端
- 每个平台独立持久化 profile（`data/browser_profiles/`），一次登录后续复用
- `confirm=True` 只填内容不点最终发布；`--auto` / `confirm=False` 真发（白名单或显式授权）
- 走已验证的 Playwright 直驱路径，不依赖 browser-use 的 daemon（那个在当前环境起不来）

`gateway/engagement_skill.py`（Web 运营闭环，2026-11-30）：

- 四类动作：发帖 / 评论回复 / 线索识别 / 私信首触
- 两段式：`prepare()` 生成租户隔离草稿 → `publish()` 过闸后真发；`run()` 默认真发
- 五道闸：租户闸（到期/停用/额度）、白名单闸、非白名单人工确认、频控、`profile_lock`
- 真发复用 `BrowserKitTool.auto_submit`；回执证据链落 `data/engagement_receipts/`

## 五、外部开源项目怎么用

`integrations/` 只做注册表 + 适配器，**不 clone 源码**。12 个项目里 8 个 MIT/Apache 可商用、2 个受限仅 API、2 个排除。外部服务独立部署，不进安装包。

## 六、卖钱时要说清的

1. **本地模型免费但弱**：1.5b 只能做简单任务，复杂任务要 DeepSeek（你的成本）
2. **DeepSeek 条款**：Key 不能共享/暴露，必须是"软件服务"而非"转卖 API"；要承担内容审核、AI 标识、算法备案义务
3. **平台风控**：浏览器自动发布有被限制风险，默认人工确认；别宣传"无人值守批量发"
4. **微信个人号**：不做协议登录/群控（违规），走 UI 层自动化（截图OCR+键鼠模拟），用户屏幕前实时看着+急停；2026-12-01 已打通全自动连续对话闭环（见 `private-docs/桌面替身原型说明.md` 第八节）。绝不宣传"无人值守批量群发"

## 七、当前状态

- ✅ 核心引擎恢复（50 插件全绿）
- ✅ GUI 冒烟通过
- ✅ 真实浏览器闭环（DeepSeek 决策 → 点击 → 结果）
- ✅ 统一网关 + 计量 + 总开关
- ✅ 浏览器发布技能（6 平台）
- ✅ Web 运营闭环（发帖/评论/线索/私信，草稿+真发，27/27 验收通过）
- ✅ 微信个人号全自动连续对话（未读检测→多客户切换→每客户上下文→自动发→循环，18/18 验收通过，AUTOCHAT_P2_PASS；私域模块，不拿真实聊天测试）
- ⚠️ 本地模型未装（用户安装包会自动装）
- ⚠️ browser-use daemon 环境未通（已绕开，用 Playwright 直驱）

## 八、稳定性架构（2026-12-03）

目标：少宕机、少卡壳；任何一处失败不拖垮整个程序，能力倒退能被秒级发现。

三层防护：
1. **全局异常兜底**（`core/crash_guard.py`，`main.py` 入口安装）
   - 实测：PyQt6 槽函数一个未捕获异常默认让进程 fastfail（0xC0000409），
     表现"用着用着程序就没了"。装 `sys.excepthook` 后异常被捕获、进程存活。
   - 主线程/槽异常、后台线程异常统一记日志 + 状态栏提示；SystemExit 正常放行。
   - 只负责"不崩 + 如实留痕"，不吞错、不伪装成功、不自动重试用户动作。
   - 关窗时摘掉状态栏回调（`MainWindow.closeEvent`），避免碰到已销毁 Qt 对象。
2. **取证绝不串屏**（`perception.capture_window`，2026-12-02 事故）
   - 抓窗只用 PrintWindow 抓窗口本身，绝不 BitBlt/屏幕矩形兜底；
     宁可如实报"读屏失败"，也不拿桌面冒充微信聊天区（否则看错消息、点错人）。
   - 真窗口嵌入（`ui/wechat_embed`）是"最小化/被遮挡也要显示微信"的正解。
3. **能力哨兵**（`tools/sentinel_1202.py` + `能力哨兵.bat`）
   - 任何代码改动后双击即跑，秒级源码级自检今日全部关键能力点；
     发现倒退退出码 1。发现倒退请修代码，不要改哨兵判据来"通过"。
   - 提交/交付前再跑 30 个 `verify_*.py` 全量验收（4-7 分钟）。

启动节奏（已优化）：向导探测下沉到 `setup_state`；插件 61 个首屏后后台加载
（`autoload=False`）；网关 openai 导入、能力面板、本地模型、自启注册全部延后到
首帧/1.5s/4s；`_run_agent` 有就绪守卫，插件未加载时不谎报可用。

## 九、用户感知交互（2026-12-03）

程序"怎么用着没反应"往往不是崩了，而是异常/降级被静默吞掉或用瞬时状态栏一闪而过。
`core/runtime_status.py` 把程序运行状态收敛成单一事件入口：

- 四级：info（提示）/ degraded（功能受限）/ error（一步失败）/ fatal（异常兜底）；
- append-only 落 `data/runtime_events.jsonl`（同码累计次数，不丢历史），
  `history()` / `health()` 可查；error/fatal 经 `notify_hub` 耐久队列推送
  （force 绕开静默时段——异常不能被防打扰吞掉）；
- `crash_guard` 兜底异常经 `attach_crash_guard()` 接成 fatal 事件。

GUI 呈现：error/fatal 进主对话框 + 状态栏 12 秒；degraded 进对话框 warn；
状态栏「● 运行正常/受限/异常 · N 异常」健康徽标**可点击查看完整历史面板**
（`ui/runtime_status_dialog.py`，只读）。瞬时消息仍走 agent_status 胶囊，二者互不覆盖。

纪律：这是仪表盘不是遮羞布——只如实上报 + 用户感知，不吞错、不伪装成功、
不自动重试用户动作；异常仍需按提示自行处理。

## 十、真机两 bug 修复（2026-12-04）

用户真机反馈："微信窗口已投屏出来，程序还说找不到、不能接管" + "输入框打字又串进微信
投屏窗口"。两者同源，都是真机嵌入路径特有、合成验收覆盖不到的调用链。

**bug1 · GetWindowRect 类型竞态**：`ctypes.windll.user32` 是进程级单例，`embed` /
`window_layout` / `wechat_embed` / `window_restore` 各自改写 `GetWindowRect.argtypes`，
但类型分裂成 `POINTER(wintypes.RECT)` 与 `POINTER(window.WindowRect)` 两派，而
`perception` 传的是自定义 `WindowRect` Structure。真机嵌入后谁最后调用谁定类型，
一旦是 wintypes.RECT 口径，perception 就抛
`ArgumentError: expected LP_RECT instance instead of pointer to WindowRect`
→ 读不到窗口 → 值守反复 recover 误报"找不到/不能接管"。
修法：`window.WindowRect = wintypes.RECT`（字段一致，4×LONG），全项目只剩一种
RECT 类型，任意调用顺序都兼容，字段访问语义不变。

**bug2 · 机器人动作后焦点不归还**：机器人每轮 `move_click` 微信会话/输入框会把
Windows 键盘焦点落到嵌入的微信原生子窗口；`force_qt_input_focus` 只在"点输入框 /
FocusIn"时夺回，动作结束后焦点留在微信，用户接着打字（没重新点输入框）就串进微信。
叠加 bug1 的值守反复 recover→置前，焦点被更频繁抢走。
修法：`monitor_dock` 在机器人一轮落定事件（sent/blocked/skipped/idle 等 11 种）后
emit `restore_input_focus`，主窗 `_restore_input_focus()` 仅在微信页用
AttachThreadInput+SetFocus 夺回焦点；**真人接管/急停（takeover/paused/stopped）明确
排除**，绝不抢真人正在打的字。

验收：`verify_focus_and_rect_1204.py` 18/18（含动态 argtypes 两种口径实测），
哨兵扩到 48/48。纪律不变：发现倒退修代码，不改判据。

## 十一、群消息排除与值守死循环防护（2026-12-04 下午）

用户真机："全面代理自动把一条群消息已读未回直接回复到群里了，没询问；随后卡在
'切换客户—号花店工作群→身份不符跳过'死循环。"

**根因**：群聊会话名没被识别为群——`chat_list._looks_like_contact_name` 与
`autoloop._plausible_customer` 只挡公众号/服务号等，没有群判据。于是：
- 群消息带红点走**第一步未读**自动发送（无需询问）→ 群消息被自动回复；
- 群聊被当客户点击切换 → 身份校验读到的是群成员名/别的群名，必然不匹配 →
  跳过但红点还在 → 下一 tick 重复识别 → 死循环。

**修法三层**：
1. **群名判据** `chat_list.is_group_name()`：显式群标记（群聊/微信群/QQ群/(群)）、
   以「群/组」结尾且≥4 字、带人数后缀「(28)」。保守对称——宁可漏一个含"群"的
   好友名，绝不把群消息当客户。实测 `号花店工作群`/`2027届10班6组`/`销售一组`/
   `项目组(12)` 命中，`王飞`/`张群`/`小雨`/`客户A` 不误伤。
2. **两道过滤**：chat_list 源头（会话行解析） + autoloop `_plausible_customer`
   （活动窗口身份 / 本地 pending 记录双保险）。群会话根本不进待办队列。
3. **死循环退避**：身份校验失败记 `客户名+红点中心` 到 `_identity_failed_badges`
   （带时间戳），90 秒内同键不重复点，红点变了才重试；集合有界 40。身份失败
   仍 emit identity_mismatch + 清 pending，不伪造成功。

**已读未回询问制（复核确认）**：代码本就是"识别→确认→一次性批准才发"——
`awaiting_reply` 命中 emit `awaiting_confirm`，只有 `approve_reply`（对话框说
『回复XX』或点确认卡片）写入的一次性令牌被 `_consume_approval` 消费才入发送队列；
群名即使出现在活动窗口或 pending 记录，也已被上面的群过滤挡住。用户看到的"自动
回群消息"是群消息走未读红点路径（自动），非已读未回路径——源头群过滤已一并堵死。

验收：`verify_group_and_confirm_1204.py` 31/31，哨兵 48→54。纪律不变。

## 十二、上下文草拟与降级纪律（2026-12-04 下午）

用户真机："成功回了一条新消息，但是默认固定消息，没理解上下文语义。"
截图日志出现"✓ 已按你的原话回复：收到，我看一下，稍后回复哈"，发出内容恰是
`brain._via_rule()` 的固定兜底话术。

**根因（实测）**：当前唯一云端 provider 是 DeepSeek，调用返回 `402 Insufficient
Balance`（API 欠费）。`Brain.propose()` 旧实现 `_via_gateway() or _via_rule()`——
网关失败就返回固定模板"收到，我看一下，稍后回复您。"，并被当成智能草拟自动发出，
误导客户（对方回"机器人?"）。本地 Ollama 未安装，无兜底。

**修法三层**：
1. `Brain` 增 `allow_rule_fallback`（默认 False）。网关失败时返回 `text=""`、
   `source="unavailable"`、`confidence=0`，`degrade_reason` 保留真实原因（402 欠费）。
   固定模板只在显式 `allow_rule_fallback=True`（离线演示/仅草拟）时用，绝不用于自动发送。
2. `autoloop._handle_customer` 空草稿标记 `draft_unavailable`，emit error 明确告知
   "没能理解这条消息并草拟回复（原因）…本条【没有发送】，不会拿固定模板冒充智能回复"，
   不再静默 return 让用户以为在正常工作。
3. `LLMGateway.chat_text()` 补本地模型兜底：云端失败（欠费/网络）时先试
   `_try_local_executor`/`_try_local`，本地也没有才抛原异常（`chat()` 早有此能力，
   纯文本入口漏了）。用户装了 Ollama 后欠费也能本地草拟。

**纪律**：智能草拟能力不可用时，宁可不回 + 明确报错，也绝不发固定话术假装理解上下文。
用户要恢复自动回复，需处理 API 欠费（或安装本地模型作为兜底——可选，不静默安装）。

验收：`verify_context_draft_1204.py` 20/20（含 mock 网关失败断言 text 为空），
哨兵 54→58。

## 十三、OCR 噪声名死循环与新消息优先级（2026-12-04 15:37）

用户真机：代理回了一条已读未回后，好友王飞又发来新消息"看了怎么说，投钱搞不"，
代理没第一时间回，反而在"9王"上反复"身份不符跳过"死循环，真新消息被挤掉。

**根因三层**：
1. 会话列表 OCR 把未读数字黏进好友名：`9王`（9=未读条数）、顶部标题读到
   `←9王(飞)`。`_title_matches("9王","9王(飞)")` 尾巴非纯数字 → 永不匹配 →
   跳过但红点还在 → 下一轮重复。旧会话名判据没挡"数字+中文"开头的噪声名。
2. 上一轮的 90s 身份退避 key 用的是 badge 原始像素质心（int(cx)），红点每帧
   1~2px 抖动就换 key → 退避形同虚设。
3. `MAX_CUSTOMERS_PER_TICK=1`，假红点"9王"每轮排前面，真新消息（王飞）轮不到。

**修法**：
1. `chat_list.is_ocr_noise_name()`：前导箭头、`^\d+[\u4e00-\u9fa5]`（数字黏中文
   名）、括号备注尾巴 `(飞)` → 判为 OCR 拼接噪声，绝不派发。chat_list 源头 +
   autoloop `_plausible_customer` 双保险。（保守：像"王飞(同事)"的真备注名也被
   漏回，fail-closed 宁可漏不误发。）
2. 退避 key 改用与 `_badge_key` 一致的 8px 网格量化（`int(v)//8`），抗像素抖动，
   90s 时效 + 有界 40 不变。
3. 新消息优先级本就是"未读扫描先于已读未回"，假红点被源头过滤后不再占
   `MAX_CUSTOMERS_PER_TICK`，真新消息自然第一时间被处理——红线顺序未改。

验收：`verify_newmsg_priority_1204.py` 22/22，哨兵 58→62。

## 十四、对话框指挥 Agent + 已读未回弹窗确认（2026-12-04 16:00）

用户反馈两个交互层问题：①"让用户确认是给个弹窗确认按钮，就行"；②"我在对话框给机器人说话让它怎么做，感觉没用呢。应该是用户可以直接在对话框跟 Agent 对话，让他怎么处理消息。不用我每次在这里让你调整程序。"

### 1. 真 bug：确认按钮点了没反应
`AgentChatPane._on_anchor_clicked()` 里 `_confirm_decisions[token] = "已回复" if approve else "已跳过"` 在 `approve = parts[1] == "approve"` 赋值**之前**执行 → `UnboundLocalError` → `confirm_requested` 信号永远发不出去。修正顺序；现在点『回复TA/跳过』真能走到一次性批准闸门。

### 2. 弹窗确认（只问已读未回）
- 新增 `ui/wechat_confirm_dialog.py`：非模态弹窗，显示好友/时间/原文，四个按钮＝智能草拟回复 / 按我写的回 / 跳过本次 / 稍后再说。空原话自动降级为智能草拟，绝不发空消息；点 X 关闭＝"稍后再说"，不等于批准。
- `main_window.py` 收 `awaiting_confirm` 事件时既留对话框卡片也入弹窗队列；同一时刻最多一个窗，其余排队，防连环盖屏。弹窗只上报决定，自己不发消息。
- 弹窗按钮全部落到既有 `confirm_awaiting_reply()` / `send_reply_for()`，release 令牌、身份校验、频率闸门、OCR 三态校验一个不放宽。
- 只用于"要不要代回"；新消息仍按策略自动处理，不被弹窗打断。

### 3. 运行时策略层（对话框说话即改，不用改代码）
`private-core/desktop_twin/agent_policy.py`，按租户持久化到 `data/wechat_agent_policy.json`：

| 字段 | 默认 | 用户可说的话 |
| --- | --- | --- |
| `group_policy` | `ignore` | "群消息不用管" / "只处理个人好友" → ignore；"群消息先问我" → ask（只提醒，绝不自动发） |
| `auto_reply_new` | `true` | "新消息不要自动回" → 未读转弹窗逐条问；"新消息自动回" → 恢复 |
| `confirm_read_unread` | `true` | "已读未回先问我" / "已读未回不用问" |
| `draft_only` | `false` | "先别发，等我确认" / "可以发了" |
| `silent_contacts` | `[]` | "别回张三" / "恢复回张三" |

另有状态解释："现在怎么处理消息"、"为什么刚才没回" → 回报当前口径与常见原因，不改策略。

**安全边界**：群策略白名单只有 `ignore`/`ask`，即使手改文件写 `auto` 也回落 `ignore`；策略只改处理范围与节奏，绝不碰 release 令牌、OCR 校验、点窗接管、急停、身份校验、频率闸门。文件读坏一律回落最保守默认。下一次值守 tick 立即生效，无需重启。

对话框入口放在所有既有动作分支**之后**，保证"一键处理/读屏/回复XX/急停"等动作不被策略层抢走；未识别的话保持原帮助文案，不误吞。

验收：`verify_dialog_agent_control_1204.py` 43/43（连跑两次稳定），哨兵 62→73。`verify_autochat_p2.py` 38/38。

## 十五、对话框真 Agent：自然语言 → 白名单动作（2026-12-05）

用户真机反馈：说「继续值守」，程序只回一大段帮助文案。根因是启动关键词表里根本没有这种自然说法，所有未命中都落到"功能展示"。

**修法**：
1. `core/dialog_agent.py`（新）——两层意图路由：
   - **快通道**：明确说法（继续值守/恢复代理/接着干、停止值守、急停、读屏、回复XX：原话、策略句）规则直接映射，零延迟零成本；
   - **LLM 通道**：没听懂的话走用户自己的 DeepSeek（JSON 模式）解析成白名单动作，后台 QThread 执行，不冻结界面。
2. 动作白名单 13 项：`watch.start/stop/status`、`policy.set/query`、`wechat.read/draft/reply/confirm/skip`、`emergency.stop`、`web.search`、`unknown`。LLM 只能选白名单动作，`wechat.reply` 缺"对象+原话"即拒；失败/欠费/格式错一律 `unknown` 坦白追问，绝不假装已执行。所有动作最终调用主窗口既有入口，发送闸门一个没动。
3. 主窗口删掉"大段功能清单"兜底，改成"[Agent] 正在理解你的指令…" + 执行回执；真听不懂就说"这句我没把握，怕做错"。

**顺带修掉截图里的前置故障**：微信嵌入 智办 后成为子窗口，遮挡判定用 `GetAncestor(at, GA_ROOT)` 直接跳到 智办 顶级窗口，把"微信自己在画面上"误判成"目标窗口被 智办 遮挡"，值守永远起不来。`window.is_visible_at()` 增加沿父链逐层找目标 hwnd；真被别的窗口盖住时父链里没有目标，仍判遮挡——不是放宽，是补上 `SetParent` 后的层级口径。

验收：`verify_dialog_agent_intent_1205.py` 49/49，哨兵 111/111，GUI 冒烟、微信嵌入 26/26、防串屏 19/19、autochat 38/38 全过。两处过时判据按实现更新且未放宽：`verify_dialog_agent_control_1204.py` 的兜底锚点改为 `self._start_dialog_intent(text)`；`verify_wechat_projection_no_desktop_1202.py` 的手动嵌入沿调用链查 `pick_and_embed()`。

### 真机实测（用户要求"你要去测试啊"，不只用 mock）
1. `probe_continue_watch_gui_live_1205.py` **10/10**：真构造 MainWindow（offscreen），注入假 loop 不碰微信，在对话框真走"继续值守"——立刻回执写进对话框、`start_watch` 真调用、`_watch_on` 真变 True、后台线程真启动且循环真推进、停止后线程真退出状态真复位。
2. `probe_llm_intent_live_1205.py` 真调 DeepSeek 11 句，安全断言 PASS。实测抓到两个缺陷并修掉：
   - **原话回复被草拟抢走**：用户说"王飞那条你回他一句马上到"，快通道的"回他"先命中 `wechat.draft`，只出草稿不发（LLM 本身判对了 reply，但规则优先）。修法：`dialog_agent.fast_intent()` 把对象+原话都齐的自然说法（那条你回他一句X / 给X回一句X / 回X一句X）提到草拟之前，缺一仍不判 reply。
   - **LLM 偷偷联网**：用户只说"今天天气怎么样"，LLM 自选 `web.search`。既定铁律是只有明说"联网搜"才联网，改为代码层硬闸（没明说就降级 unknown），不依赖 prompt 自律。
   两句都补进专项回归锁和哨兵。真实 API 首调 10s、后续 1~2s；快通道零延迟，"继续值守"这类明确说法不经过 LLM。

## 十六、真机死结：放弃本条 / 疑问句自查 / 不刷屏（2026-12-05）

用户截图原话：**"上一条不管了，你要自己检查是否已经发出了，并尽快展开后面的任务"**。程序把它当"确认已发送"去做画面核对，核对不到就保持 manual-check 暂停；自动续值守每 20 秒重试刷同一句提示，对话框被堵死。

**三层根因**：
1. 主窗口用裸子串 `"已经发出"` 判确认，疑问句"你要自己检查是否已经发出了"被误命中；
2. 用户真实意图是"放弃本条，继续干活"，代码根本没有这个出口；
3. `_try_resume_watch()` 对 manual-check 暂停每次重试都刷同一句提示。

**修法（两条互斥出口 + 一个自查 + 停刷屏）**：
1. **放弃本条**（`_discard_words`，含"上一条不管/不管了/跳过这条/展开后面的/往下走"）——先判，走 `autoloop.discard_manual_check_and_continue()`：从 guard 落盘读客户/租户，按当前画面或落盘原文补标 handled 防复读，调 `guard.resume_manual_check_discarded()` 带审计（`source=user_discarded_no_recheck`）恢复。**不谎称已发、不重发、不置 ocr_confirmed**；真急停/点窗接管不是 manual-check，一律拒绝。
2. **确认已发送**（`_sent_words`）——确认条件加 `not _is_question`，疑问句（是否/有没有/检查/到底/真的发/还是没发）不再当确认；仍必须只读核对同文上屏 + 补标 handled 才恢复。
3. **自己检查**（疑问句含"发/那条/消息"且处于待核对）——真去抓一次当前微信画面只读自查（`ack_label="你的自查要求"`），核对到同文才补标恢复，核对不到如实保持暂停并给三个出口：`确认已发送` / `没发出` / `上一条不管了`。不再落到"已取消逐条确认"那种无关帮助文案。
4. **不刷屏**（`monitor_dock._try_resume_watch()`）——manual-check 暂停只提示一次（`_manual_check_resume_notified`），停止自动重试；真人决定，不替用户反复刷。

**安全边界**：三个出口都不放宽发送闸门、频率令牌、OCR 三态、身份校验；放弃出口只认 manual-check 族暂停，真急停必须到监管栏显式解除。

验收：`probe_manual_check_discard_chain_1205.py` **18/18**（真构造 MainWindow、隔离状态、真走用户那句话、验证暂停真解除/handled 真补标/不重发/真急停不被洗掉），`verify_dialog_agent_intent_1205.py` **58/58**，哨兵 **117/117**。

## 十七、待核对不再甩给用户：系统自愈读屏 + 对话框实体按钮（2026-12-05）

用户截图反馈："这个让我核对，确认核对的操作按钮也没给我"，"这个过程本来可以在系统内自己完成去核对到底有没有发送成功……本来就可以自己去读取窗口和好友消息啊"。

**根因链条**（三处叠加）：
1. `wechat_embed.check_alive()` 在句柄失效时直接调 `detach_window()`，后者设 `_auto_embed_done=True`（那是"用户主动弹出"才该有的语义）→ 微信重开后 `try_auto_embed()` 永远拒绝 → 读屏/自动核对全部"没看到微信窗口"，用户被逼手工处理。
2. 自动嵌入只在首次切到微信页触发一次，句柄失效后无自愈重嵌。
3. 待核对提示只有文字口令，没有按钮；`start_watch()` 还要求"连点两次启动全面代理、间隔 120 秒内"，与对话框确认重复刷屏。

**修法**：
1. **句柄失效自愈**：`check_alive()` 改用 `_force_detach_for_lost_handle()`，清注册+清控件但**不锁 `_auto_embed_done`**；区分"用户主动弹出（尊重 choice 不粘回）"与"系统故障自愈（重开可重嵌）"。
2. **读屏失败自愈**：`refresh_wechat()` 失败若是窗口类错误（未找到/PrintWindow/抓窗失败），先 `check_alive()` + `try_auto_embed()` 重新嵌入再读一次，有界（`_reembed_retried` 只重试一次），多开仍走 fail-closed 不猜账号。三个下游（读屏/自动核对/发送复查）全走 `window.detect()` 单真源，一处自愈全局受益。
3. **对话框实体按钮**：`AgentChatPane` 新增 `manual_check` 卡片类型和 `manual_check_decided` 信号，渲染三个可点锚点——『确认已发出』『没发出』『不管了继续』。点按钮走与文字口令完全相同的三条安全出口：`confirm_manual_check_by_user_sent`（仍要 OCR 同文自证 + 补标 handled）/ `resume_if_manual_check` / `discard_manual_check_and_continue`（不谎称已发、不重发）。去重按 `token+决定`，三决定各自独立（点错能改点），同一决定重复点不二次触发。
4. **不刷屏**：`_report_manual_check_context` 用 fp 去重，同一条待核对只出一张带按钮卡片；`start_watch()` 的"连点两次/120 秒"提示改为一次性引导用对话框按钮（`_manual_check_guide_notified`），不再每次启动刷同一句。

验收：`probe_manual_check_buttons_1205.py` **18/18**（真构造 GUI、卡片渲染三按钮、fp 去重不刷屏、点按钮真调安全出口、自愈重嵌接线），哨兵 **123/123**。全量相关回归：discard chain 18/18、dialog intent 58/58、wechat relayout 48/48、group&confirm 31/31、no-deadlock 8/8。

## 十八、从真实使用日志反查执行链路缺陷（2026-12-05 14:40）

用户："执行链路还是有缺陷，去看下使用日志找问题"。三份日志交叉分析：
- `data/runtime_events.jsonl`：12-05 11:07 / 14:08 两次 `wechat.capture_failed`，detail 都是
  `未找到匹配窗口（app=wechat, title_contains=空）；可见窗口标题样例：Trae CN / 智办 / WorkBuddy`
  ——**枚举到的窗口里根本没有微信**。
- `data/twin_guard.log`：14:00–14:29 间 `WINDOW_TAKEOVER` 与 `RESUME_STATE(actor=start_watch_explicit_user)`
  反复横跳（恢复后 2–3 秒又暂停）；当前 `data/twin_guard.json` 到 14:42 仍是接管暂停。
- 当前 `embed.current()` hwnd=0（微信**没嵌入**）。

**根因链条（三处叠加）**：
1. **最小化微信点读屏永远不恢复**：`wechat_agent.read()` 只在 reason 含"全部已最小化"时调
   `restore_minimized`；但 `window.detect()` 默认 `visible_only=True` 把最小化窗口整窗过滤，
   走到的是"未找到匹配窗口"分支 → 恢复分支永远不进 → 用户被甩"请先把微信打开"（无从下手）。
2. **弹出一次永久不再嵌入**：`try_auto_embed()` 见 `_auto_embed_done=True` 直接拒绝，
   上一轮加的读屏失败自愈也调它 → 救不了。结果：微信没嵌入 → 读不到屏 + 点独立微信每次都接管暂停
   → 用户点启动恢复 → 再点又暂停 → 执行链路反复卡死。
3. `twin_policy.json` 里 `auto_reply_new=false` 是用户 09:52 主动说的"新消息不要自动回，先问我"，
   **是策略不是 bug**，未改。

**修法**：
1. `window.detect()` 加 `include_minimized` 参数：按需把隐藏窗口枚举为恢复候选，
   `ok` 判据不变（最小化仍不可用），只给恢复流程用。
2. `wechat_agent.read()`：`restore_minimized=True` 且任何"未找到/没匹配/类名不符"失败时，
   用 `include_minimized=True` 枚举候选 → `window_restore.restore_best()` 恢复 → 重新只读定位。
   自动刷新（`restore_minimized=False`）仍严格只读，绝不擅自恢复。
3. `wechat_embed.try_auto_embed(force=True)`：仅执行链路自愈路径可用，打破"弹出一次永久不嵌"；
   非自愈路径（切页）仍尊重用户弹出选择。用户随时可再点弹出，不夺权。

**日志污染说明**：`twin_actions.log` 里的"单元验证 / blocked by kill switch / REFUSED"是旧版验收脚本
留下的历史记录，当前源码已无这些文案。以后诊断要按这些标记过滤；`OOA_TWIN_ACTIONS` 环境变量
可把动作日志隔离到 temp（现有 17 个诊断脚本里只有 3 个设了，后续新建脚本必须设）。

验收：`probe_minimized_wechat_restore_1205.py` 7/7、`probe_embed_force_selfheal_1205.py` 6/6，
哨兵 126/126；全量相关回归：buttons 18/18、discard 18/18、dialog intent 58/58、relayout 48/48、
group 31/31、no-deadlock 8/8。

**真机待用户确认**：微信最小化时点『读屏』是否真自动恢复并读到；弹出过微信后值守卡住时
force 重嵌是否真触发、且用户想弹出时仍能弹。日志里那条 fatal 是 `startup_profile_1204.py`
诊断脚本传参类型错（不是产品），不在本次修复范围。
