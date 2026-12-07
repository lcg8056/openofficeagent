# OOA 全局架构评审与优化方案

> 评审日期：2026-12-07 ｜ 口径：**只读评审**，未改动任何业务代码（临时统计脚本已删除）
> 取证方式：全仓 AST/正则统计 + 5 个方向的分模块精读（core、ui、private-core/desktop_twin、gateway+private-cloud+distributed、plugins+integrations）+ 官方文档交叉核对
> 行号说明：仓库在此期间被并行修改，行号取自 12:1x–12:35 快照；**按符号名检索最稳**（文中均附符号名）

---

## 0. 一页结论

1. **业务结构是清晰的，代码结构没有跟上业务结构。** 产品已经从一个"网页办公代理"长成四条并行业务线（网页代理 / 桌面替身 / 独立 IM / 生态与商业化），但执行内核、UI、数据落点仍是"单线脚手架 + 多处并行实现"的形态。
2. **最贵的资产不是功能，是那套红线与闸门。** 一次性令牌、OCR 三态、身份严格匹配、群过滤 fail-closed、候选确认制、凭据不入 prompt、急停/接管互斥——这些是竞品最难抄、也是本次重构**绝不能碰坏**的部分。它们目前**分散在 5 个模块 14 个位置，同一语义有 2~4 套实现**。
3. **最严重的结构问题是"三套 Agent 循环"**：CLI/HTTP 的 `run_headless.run_task`（单函数 1159 行）、GUI 的 `ui/agent_worker.AgentRunner`（自成第二引擎）、已退役但仍被调用的 `core/agent_engine`。声称为"唯一逻辑真源"的 `core/agent_runtime.py` 只有 260 行，而**风险闸门有两个入口**：两个宿主各自直调 `action_guard.risk_label`，`agent_runtime.risk_gate()` 只在 `dispatch_qt` 内部用一次 —— 同一个闸门有 3 条实现路径。同一行为改动要改 2~3 处，已经出现动作集 38 vs 19、提示词规则 16 vs 6 的漂移。
4. **最紧急的风险不是性能，是三个"默认不安全"**：插件市场服务端默认无鉴权 + 插件包 `extractall` 无 zip-slip 校验；`plugin_generator` 把 LLM 生成的代码直接落盘并热加载（可覆盖内置插件）；工具调用闸门只覆盖 3 个包装器，其余 58 个插件"模型可见即可调用、调用即无闸门"（含把凭据明文回传给模型）。
5. **优化路线只有一条正确姿势：先立契约与闸门，再合并实现，最后才拆文件。** 反过来做（先拆大文件）会把事故补丁的语义拆散。建议按"阶段 0 止血 → 阶段 1 统一内核 → 阶段 2 UI 组件化 → 阶段 3 数据与商业收敛 → 阶段 4 治理"，6~8 周见结构收益，全程保持红线判据不变。

---

## 1. 项目核心业务结构

### 1.1 四条业务主线（代码里都能找到完整闭环）

| 线 | 定位 | 主要代码 | 成熟度 | 战略状态 |
|---|---|---|---|---|
| **A 网页办公代理**（原主线） | 自然语言 → 浏览器里点/填/取/下载/发布 | `run_headless.py`、`ui/agent_worker.py`、`core/dom_actions.py`、`core/form_engine.py`、`plugins/*`、`gateway/publish_skill.py` | 高（多轮真机验收） | 主收入能力，插件生态的落点 |
| **B 桌面替身**（私域） | 微信个人号：截图 OCR + 键鼠模拟 + 值守循环 | `private-core/desktop_twin/`（41 文件 1.9 万行）、`ui/monitor_dock.py`、`ui/wechat_embed.py` | 中（事故驱动打磨，18 份专项验收） | **正在收缩**：2026-12-07 文档已定"不做个人号外挂、转做独立 IM" |
| **C 独立 IM 工作台**（新主线） | 自有聊天软件：离线权、双身份隔离、文件库、群协作 | `core/im_*.py`（7 模块 1,651 行）、`ui/im_workbench_page.py`、`core/wecom_kf_bridge.py` | 中（P0/P0.5 已交付） | 差异化主战场（对标微信痛点，非复刻） |
| **D 生态与商业化** | 插件市场 / 社区 / 账号会员积分 / 版本分发 | `market/`、`community/`、`plugins/`、`core/user_auth.py`、`core/llm_accounting.py`、`gateway/`、`private-cloud/` | 不均衡（见 §2.4） | 变现与护城河 |

一句话业务结构：**"个人 Agent 操作系统 = 一个驾驶舱（GUI）+ 三条代理线（网页/桌面/IM）+ 一套可扩展能力（60+ 插件）+ 一套账号计费（jkgj）"**。

### 1.2 业务对象模型（谁是谁的唯一真源）

| 业务对象 | 权威真源 | 关键实现 | 现状问题 |
|---|---|---|---|
| **工作空间 / 用户** | jkgj `users`（登录后 key = `jkgj:<user_id>`，未登录回退 `gateway.default_tenant`） | `core/user_auth.py`、`core/data_source.py::canonical_tenant` | 历史键 `local/jkgj/T1/t_es_human_*` 并存，靠"只读别名"兼容；身份源曾有两份互斥契约 |
| **会话（对话正文）** | 微信：`conversations.db::turns`；站内 IM：`im_workspace/<ws>/threads.json` | `desktop_twin/conversation.py`、`core/data_source.py::unified_threads` | 对话正文另有 3 份投影（dialog_turns / dialog_stats / wx_messages），缺机器可读的派生标记 |
| **联系人身份** | `data/ooa_kernel.db:identities`（只存键） | `core/kernel_store.py`、`core/wechat_relationship.py` | 跨板块仍以**显示名**对齐（`王飞≠王飞燕`），OCR 错字即断链 |
| **任务 / 运行记录** | `data/agent_runs.jsonl` | `agent_service._append_history` | **实际有 4 份**（另加 ui_state.task_history、planner_checkpoint、orchestrator/*.json），且 jsonl 追加无锁 |
| **能力 / 工具** | `plugins/*/plugin.json` + `sdk/plugin_base.py` | `core/plugin_manager.py`、`core/dom_actions.py` | 契约是"约定"不是"边界"：无 schema 校验、无权限、无启用/禁用 |
| **知识与记忆** | `memory.db::tenant_memories/fact_candidates`（候选确认制） | `core/tenant_memory.py`、`core/knowledge_facade.py` | 另有 4 套插件侧存储（memory/profile/knowledge/preferences）无 tenant_id |
| **权益 / 额度** | jkgj `permissions` + `ooa_llm_credits` | `core/server_entitlements.py`、`core/llm_accounting.py`、`gateway/llm_gateway.py` | 4 套判据并存；本地 gateway 只在未登录时生效 |
| **审计事件** | `data/runtime_events.jsonl` | `core/runtime_status.py`、各 `*.log` | 桌面替身有 4 个日志文件 + 2 个状态文件，测试与生产混写 |

**分域真源表（`core/data_source.py::DOMAINS`，17 域）是这个项目最正确的一处设计**：每域声明 `authority / primary / derived / note`，跨域只读，写入仍归各域模块，并要求 `tenant_id`。它把"同一事实多处落点"从口头纪律变成了可审计的登记表。**这条路线应当继续走完，而不是再造第二套。**

### 1.3 分层结构（业务视角）

```
L0  设备与安装      installer/ + PyInstaller onedir + 可选"本地 AI 增强包"(extensions/site-packages)
L1  入口（薄壳）     main.py(GUI) │ run_headless.py(CLI/HTTP 引擎) │ agent_service.py(HTTP+SSE) │ worker_service.py(队列)
L2  编排与闸门       agent_runtime(决策/风险/判定原语) + task_orchestrator(工作单) + commander(总指挥内核) + platform_loop(发布闭环)
L3  能力层           61 插件 │ dom_actions/form_engine(19 动作) │ desktop_twin(截图/OCR/键鼠) │ core/im_*(接待/预算/附件) │ integrations(5 个外部适配器)
L4  数据层           17 域真源(data/*.db,json) + data_source(门面) + kernel_store(键) + agent_data_hub(只读快照) + unified_context(画像/知识)
L5  商业层           jkgj(账号/权益/积分/订单/撮合，唯一在线真源) + gateway(本地额度/本地模型兜底) + private-cloud(版本/设备/灰度)
L6  治理层           crash_guard / startup_guard / runtime_status / single_instance / verify_isolation / 195 个验收脚本（根 61 + probe 6 + tools/smoke 128）
```

**业务价值链（一条任务走完的路）**：

```
用户一句话 → 驾驶舱场景（9 页）→ 上下文快照(agent_data_hub，任务启动时只读)
  → LLM 决策(JSON) → 风险闸门 → 动作/插件执行 → 结果判定(success is True)
  → 失败状态机(第 3 次失败即停) → done 自检(防谎报) → 回执/轨迹/任务历史
  → 计量(gateway/jkgj) → 记忆沉淀(候选确认制) → 下次更懂用户
```

### 1.4 商业闭环（代码里真实存在的部分）

| 环节 | 实现 | 权威 | 备注 |
|---|---|---|---|
| 注册/登录 | `core/user_auth.py`（jkgj JWT，DPAPI 本地缓存） | jkgj | 桌面不再持有明文 API Key |
| 权益判定 | `server_entitlements.allow()`，fail-closed | jkgj `permissions` | **离线即拒**，与"本地优先"卖点冲突（需宽限期） |
| 积分/计费 | `llm_accounting`（reserve→settle→usage） | jkgj `ooa_llm_*` | 生产路径正确；本地降级路径有超卖/漏账（§2.4） |
| 会员/订单 | 本仓 `private-cloud/routes/billing.py` | **应为 jkgj** | 已废弃却仍在维护，属"第二朵云" |
| 版本/设备/灰度 | `private-cloud/terminal/*` + `core/deployment/updater.py` | private-cloud | **鉴权错配**：桌面拿 jkgj JWT 去打只认自己 HS256 的私云（§2.4） |
| 插件生态 | `market/` 服务端 + `market_search`/`plugin_generator` 客户端 | market | 默认无鉴权、默认指向未部署域名 |
| 变现闸门 | `publish_skill`/`engagement_skill` 五道闸（租户/白名单/确认/频控/锁） | gateway + trust_policy | 这部分设计是好的 |

### 1.5 不可协商的业务不变量（重构期间必须逐条保留）

> 这些是产品"不做灰产、不欺骗对方、不谎报成功"的物理实现，**任何优化都不得放宽**：

1. 一次一条、每拍 ≤1、间隔 ≥3s/≤20 每分钟（`guard.rate_ok/count_send`，env 硬钳）
2. 一次性放行令牌（`release → consume → send`，失败必须退回授权）
3. 身份严格匹配（`perception.verify_active_chat`，尾巴必须纯数字，fail-closed）
4. 群聊/OCR 噪声 fail-closed 过滤（宁漏不误发）
5. OCR 三态（verified / unverified / capture_blocked），**capture_blocked 绝不等于"没发出"**
6. 候选确认制（`fact_candidates` 未确认不进 prompt）
7. 凭据/token/验证码/票据永不进 Agent 上下文
8. 急停（KS）与真人接管优先，且**不自动重试用户动作**
9. 外部 Agent 逐次人工授权，未授权只发任务文本
10. 不把"接口成功"当"已送达"；done 前必须自检

---

## 2. 现状评估：量化的代码结构

### 2.1 规模分布

| 目录 | 文件 | 行数 | 角色 | 备注 |
|---|---:|---:|---|---|
| `core/` | 108 | 30,825 | 业务内核 | 最大单文件 838 行，**core 内没有 >1000 行模块**（这点做得好） |
| `ui/` | 47 | 30,055 | 驾驶舱 | `main_window.py` 5,227 行 / 191 方法；`monitor_dock.py` 2,604 行 |
| `private-core/` | 43 | 19,363 | 桌面替身 | `autoloop.py` 3,420 行（单函数 `_tick_impl` 507 行、圈复杂度 150） |
| `plugins/` | 70 | 13,013 | 61 个插件 | 浏览器类 13、数据类 18、内容类 11、记忆类 4… |
| `tools/`（非 smoke） | 25 | 4,805 | 运维/对齐/探测 | 另有 `tools/smoke/` 128 个验收脚本未计 |
| `private-cloud/` | 24 | 3,248 | 云端控制面 | 含已废弃的账号/计费/支付/Flask-Admin |
| `gateway/` | 5 | 2,463 | LLM 网关/发布技能 | `llm_gateway.py` 1,273 行 |
| `run_headless.py` | 1 | 1,874 | CLI/HTTP 引擎 | `run_task` 单函数 1,159 行 |
| `distributed/` | 9 | 1,798 | 队列抽象 | 默认关闭，仅 marketing 用 sqlite 后端 |
| `market/` | 5 | 1,415 | 插件市场服务端 | 与 agent_service 抢 8765 端口 |
| `integrations/` | 5 | 1,042 | 外部能力适配器 | 第二套插件契约，只有 GUI 用 |
| 其余（main/agent_service/sdk/community/worker） | 6 | 3,096 | 入口与 SDK | |
| **合计（业务代码）** | **349** | **≈111,800** | | 另有 195 个 `verify_*/probe_*` 脚本（约 1.3 万行，未计） |

**全仓气味指标（实测）**

| 指标 | 数量 | 含义 |
|---|---:|---|
| `except Exception` | 1,819 | 平均每文件 5.2 处 |
| `except …: pass`（吞掉） | 495 | 失败与"本来没数据"不可区分 |
| `OOA_*` 环境变量标识 | 155 | 配置蔓延；`verify_isolation` 要管 27 个状态路径 |
| `os.environ` 读取 | 190 | 无统一 loader |
| `sys.path.insert/append` | 128 | 私有库/插件路径动态注入，分层无法静态校验 |
| `sqlite3.connect` | 60 | 20+ 个库，无统一连接/迁移层 |
| `mkstemp`（各写各的原子写） | 20 | 20 套 JSON 原子写 |
| `QThread` 子类 | 51（ui 43） | 4 套线程原语并存，无统一 WorkerRegistry |
| 手工验收脚本 / CI 行为测试 | 195 / 0 | 唯一 workflow 只跑密钥与版本扫描，且 `runs-on: ubuntu-latest` |

### 2.2 P0 级结构问题（按影响排序）

#### P0-1 三套 Agent 循环，"唯一真源"名不副实

| | CLI/HTTP 引擎 | GUI 引擎 | 已退役的第三套 |
|---|---|---|---|
| 循环体 | `run_headless.run_task` 650–1808（1,159 行） | `ui/agent_worker.py::_next_step/_apply/_process_result`（约 400 行） | `core/agent_engine.AgentEngine.run` → 直接 `raise` |
| system prompt | `run_headless.SYSTEM_PROMPT`（63 行 / 16 条规则 / 38 动作） | `agent_engine._build_system_prompt`（32 行 / 6 条规则 / 19 动作） | 复用 GUI 版 |
| 失败状态机 | 自建 `failed_actions/failed_counts`（阈值 3） | 自建同名字段（阈值 3） | — |
| 风险闸门 | 直接调 `action_guard.risk_label` | 先 `risk_label`，再由 `dispatch_qt` 二次闸 | — |
| 工具来源 | `from plugins.tools.X import Y` 现场实例化（11 处） | PluginManager 注册表 + 隐藏名单 | — |
| LLM/计费 | `make_llm`（jkgj 代理 / OpenAI / 本地规则），用量只在内存 | 插件 → `LLMGateway.chat`（写 `gateway.db`） | — |

后果：同一个"新增一个动作"平均要改 3 个文件；能力已出现漂移（GUI 缺 signup/spider/ocr/evaluate/tabs 等 19 个动作）；`core/agent_runtime.py` 自称唯一真源，但只有 `parse_decision/action_key/classify_result/dispatch_qt` 被两宿主共用，`risk_gate()` 仅由 `dispatch_qt` 内部调用（宿主仍各自调 `risk_label`），`answer_selfcheck/fatal_failure` 只有 CLI 在用；`AgentEngine._think()` 是死方法。

#### P0-2 桌面替身：策略"说了不做" + 授权可能丢失 + 生产状态被测试污染

| 问题 | 证据（符号） | 后果 |
|---|---|---|
| 三个策略是空转 | `twin_policy.mute_keywords/mutes()`、`priority_for/prio()`、`draft_only_for/drafts()` 全仓无消费者；`autoloop` 只查全局 `agent_policy.draft_only` | 用户说"别回张三""含退款转人工""优先回老婆"，系统回"已生效"，实际**一个字节都不影响发送判定** |
| `ActionBlocked` 契约断裂 | `executor._precheck` 抛 `ActionBlocked`；`autoloop` 多处当 bool 用（`if not move_click(...)`），全仓 handler 仅 3 处 | tick 中途被接管 → 异常冒泡 → 一次性授权**已被消费但不回退** → "点了回复TA，既没发也不再弹卡" |
| 中文 reason 仍是活判据 | `guard` 已声明"reason 只做展示"，但 `autoloop._maybe_autoresume`、`monitor_dock`、`main_window` 仍有 6 处 `reason.startswith("用户点入")` 类判断 | 改一句文案即静默破坏恢复逻辑 |
| 生产状态被测试写坏 | `data/twin_guard.json` 当前 `source="resume_state:test_cleanup_commander_chain_1207"`；`data/` 常驻 `twin_guard_verify*.json`；`twin_actions.log` 混入大量测试 REFUSED | 审计不可信；`twin_watch.json` 仍 `want_watch:true` → 下次开机自动续值守 |
| 草稿安全闸只有 1/4 链路有 | `auto_chat_agent.validate_draft` 仅被自身调用；主链路 `autoloop` 无对应校验 | 主链路缺一道闸 |

补充：`autoloop._tick_impl` 一个函数承载 12 项职责（抓窗/OCR/群过滤/指纹/身份/策略/草拟/发送/三态/暂停/确认卡/建档），52 个 self 属性、69 种事件、127 个数字字面量；`perception`/`task_agent` 各有一套比例常数（0.31 / 0.934 / 0.62 …），无法按机型/DPI 整体替换。

#### P0-3 插件层："模型可见即可调用，调用即无闸门"

| 风险 | 证据 | 影响 |
|---|---|---|
| 高风险闸门只展开 3 个包装器 | `core/action_guard.WRAPPER_ACTIONS` 仅 `browser_kit/workflow_tool/browser_use_tool`；`email_send_tool{action:"send"}`、`google_tool{gmail_send}`、`content_distributor{execute:true}` 全部不过闸 | 模型可发邮件、发帖、走任意 SMTP 而不弹确认 |
| 凭据明文回传模型 | `credential_tool.execute→{"content": record}` 含 password，且不在隐藏名单 | 一次调用把用户所有站点密码送进第三方 LLM |
| LLM 生成代码落盘热加载 | `plugin_generator`：正则黑名单 + `py_compile` 通过即写 `plugins/tools/<name>/main.py` 并 `load_plugin`；`os.makedirs(exist_ok=True)` 可**覆盖同名内置插件** | 提示注入 → 任意代码执行 + 供应链投毒 |
| 市场服务端默认开放 | `market/server.py` 未配 token 时 `_is_admin()` 恒 True，默认 bind `0.0.0.0:8765`；`plugin_manager._download_and_extract` 用 `extractall` 无 zip-slip 校验 | 同网段任意人上传/审核/删除插件包 → 配 zip-slip 即任意路径写 |
| 验签信任锚可被服务端替换 | `plugin_manager.install_plugin` 从市场响应取 `public_key` | 拿到市场写权限即可自签插件 |
| 契约不强制 | `manifest.permissions` 仅 2/63；`config_schema` 0/63；`get_parameters_schema()` 57 个实现但**运行时无人读取**（只有一句 description 进 prompt）；`enabled` 字段无 setter | "61 个插件全绿"指的是能加载，不是能被安全调用 |

对照：`core/desktop_tool_runtime.py` 是全仓唯一的"强契约 + 白名单 schema + 参数黑名单 + 场景闸门 + 审计"实现，**应作为工具契约的模板反向推广**。

#### P0-4 商业层：双云错配 + 死配置 + 计量非原子

| 问题 | 证据 | 影响 |
|---|---|---|
| 跨云 token 错配 | 桌面升级链路默认请求 `private-cloud`，携带 **jkgj 签发**的 JWT；私云只验自己 `OOA_CLOUD_SECRET` 的 HS256 | 正式配置下升级/心跳/能力上报**必然 401**；或迫使两云共用密钥放大爆炸半径 |
| 订阅额度是死计数器 | `Subscription.used_tokens` 只在激活时写 0，无自增路径；`FeatureQuota.used` 同 | 运营后台的额度预警**永远为 0**（假指标） |
| `Plan.features` 无执行点 | 全仓只有序列化，无读取判据 | 套餐功能开关是死的 |
| 网关总额度预留非原子 | `_reserve_budget` 的原子 UPDATE 只校验 `period_quota`，不校验 `quota_tokens` | 并发可超卖；结算无条件 `used += actual`，长输出可穿透额度 |
| 已扣费无账本 | 结算 `commit` 后再写 `usage_log`；后者失败会向上抛 → 调用方重试 → **重复扣费且首笔无账** | 资损不可对账 |
| 在线即不可用 | `_credit_active()` 为真时云端 `/reserve` 不可达 → `GatewayError`，本地模型兜底也被前置拦下 | 已登录用户断网完全不可用，与"本地优先"卖点冲突 |
| `/ops` 与 `/admin` 两套后台 | `/admin` 无 CSRF、无审计、`UserView` 可改 role（普通 admin 可自提 superadmin） | 权限升级 |

另：`community/`（5KB + FlaskBB 依赖）**零引用**，是死层；`distributed/` 是"为不存在的规模问题写的抽象"，而产品红线已把并发硬钉为 1；`market/` 默认指向未部署域名，且与 `agent_service` 抢 8765。

#### P0-5 UI 层没有边界：上帝对象 + 无 facade + 状态多真源

> 下表的"行数"是**类的起止跨度**（AST 实测，取自并行修改前的快照），因此可能略大于 §2.1 的当前文件行数。

| 类 | 跨度行数 | 方法 | 吸收的关注点 |
|---|---:|---:|---|
| `MainWindow` | 5,245 | 191 | 布局/页栈/导航 + 内嵌浏览器壳（标签/书签/地址补全）+ Agent 编排 + **中文 NLU 指令路由（290+187 行）** + 微信真机控制 + 登录线程 + 持久化 + 插件引导 + 网关租户映射 + 线程收尾 + Win32 摆窗 |
| `MonitorDock` | 2,780 | 85 | 微信嵌入/重嵌 + 截图 OCR + 值守安全状态机（165 行）+ 事件→中文轨迹映射（209 行）+ 4 个弹窗入口 + 持有 4 个引擎对象 |
| `AgentRunner` | 1,079 | 44 | LLM 决策循环 + 工作单编排 + 长任务编排 + 失败状态机 + **自身 deleteLater 生命周期协议** |
| `IMWorkbenchPage` | 1,679 | 52 | 三栏布局 + 会话持久化 + 发送预算/闸门/审计（152 行）+ 附件 stage/commit + 自动接待调度 |
| `CommunityPage` | 1,082 | 50 | 自带 199 行私有 QSS + 三视图栈 + 鉴权壳 + 网络 worker 池 + 发帖/回复/草稿业务 |

结构性问题（均有 file:line 证据）：

- **197 处 `from core.*` + 71 处 `from desktop_twin.*` 直接写在 widget 里**（几乎全在函数体内，为躲循环导入）；无 presenter/service 边界。
- **同一事实 3~5 份副本**：值守状态同时存在于 `_watch_on`、`dt.guard.KS`、`twin_watch.json`、按钮 property、3 处 UI 展示；租户键存在于 `main_window.tenant_id`、`_active_tenant_name`、`agent_engine.tenant_id`、`monitor_dock.tenant_id/_ui_tenant`、各页自己的 `tenant_id`、会话选择器文本（`_ui_tenant` 只在切租户时才赋值 → 首次切租户前租户过滤形同不存在）。
- **config.json 被 6 个 UI 模块各自读写**，3 套原子写实现（mkstemp / mkstemp / `.json.tmp`），可同秒互覆；白名单与损坏保护只在一个模块里有。
- **线程**：4 套原语（lambda runner ×3 份逐字重复、专用 worker、裸 `threading.Thread`、`threading.Event` 跨线程握手）；关窗串行 `wait(2000)` 最坏十几秒；`commander_runner` 工作线程 `event.wait(180s)` 等 GUI 回执。
- **意图解析三套词表**（`main_window._on_scene_task`、`_on_desktop_command`、`wechat_task_runner._normalize` + `core/dialog_agent`），同一句"发素材给王飞"要在 2 处维护。

#### P0-6 数据层：真源登记很对，但旁路与写竞态还在

- **任务历史 4 份**，其中 `agent_service._append_history` 是无锁 read→append→整文件重写（截断 200 行），被请求线程、续跑线程、worker 并发调用 → 丢记录。
- **20 套 JSON 原子写**（17 处 mkstemp + 24 处 os.replace + 若干自写），无统一加密/审计/限流。
- `kernel_store._conn` **每次调用都跑 `_init_db()`（DDL）**，而 `canonical_tenant`（43 处调用）正好走它 → 热路径上的 DDL。
- `data_source.DOMAINS` 声明 `"authority": "core/im_message_store.py"`，而**该文件不存在**（悬空声明）。
- `data_source` 把 `ui/im_workbench_page.py` 声明为 `im_thread` 的权威写入方 —— 分层倒置被书面固化。
- 进程级全局态被并发 agent 共享：`core/data_slot._SLOTS` 每个任务开头 `clear()`，而 GUI 进程内可同时跑第二条 Playwright 任务（commander → agent_service → run_headless）。

### 2.3 P1 级问题（摘要）

| # | 问题 | 证据 |
|---|---|---|
| 1 | 分层倒置：**core 反向依赖入口脚本 6 处**（`agent_engine`→`run_headless`、`commander`→`agent_service`、`wecom_web`→`run_headless`），靠函数内 import 续命，core 无法独立 import/单测 | 符号已列 |
| 2 | core 隐藏依赖第二套代码库 `private-core/desktop_twin`：8 处 `sys.path.insert`，缺失时静默返回空串（`read_wechat_context`） | — |
| 3 | 三套 LLM/计费口径（GUI 走 gateway、CLI 走 jkgj 代理、`llm_accounting` 走契约接口），配额耗尽时 GUI 报错、CLI 静默降级本地规则 | — |
| 4 | 配置蔓延：`config.json`(21 段) 与 `config.example.json`(24 段) 互缺、版本 1.0.0/1.0.1 不一致、`gateway.enabled` 与 `hybrid.enabled` 两处相反；155 个 `OOA_*` 变量无 schema | — |
| 5 | 异常吞没 495 处，关键样本：`kernel_store` 建表失败静默（后续租户静默错位）、`data_source` 别名合并失败静默 | — |
| 6 | 验收体系是 195 个手工脚本（另 private-state 100+）：各自定义 `check()`、无 fixture、无覆盖率；CI 只跑密钥扫描；`data/` 顶层 286 文件里 173 个是 `_verify_*/_diag_*/_shot_*` 残留 | — |
| 7 | 死代码：`core/user_context.py`（产品代码零引用，仅剩 2 个验收脚本 import）、`agent_engine._think`、`plugin_manager.register_hook/trigger_hooks`、`_download_and_extract`（未加固的重复实现，且是 `extractall` 无校验的第二处）、`workflow.py`（第二套工作单，落用户主目录、非原子写）、`SessionManager` vs `session_profile` 两套 profile | — |
| 8 | 仓库卫生：33 个 `.bak*`、`.workbuddy/tmp/*/snapshot/` 里 6 份历史 main_window 副本（最大 2,740 行）、`dist/` 三个历史目录（含 `_polluted_2gb`） | — |

### 2.4 结构诊断（一句话每条）

1. **业务已经四线并行，代码还是单线脚手架**：内核、UI、数据三层的"扩展点"没有随业务扩张而重构，导致每条新线都复制一套循环。
2. **架构真正的方法论是"事故复盘驱动"**：每个闸门都附一段复盘注释（这是优点），但落地形态是"补丁堆"——同一语义 2~4 套实现，判据用文案字符串。
3. **"唯一真源"只在数据层成功了一半**（17 域登记 + 只读门面），在执行层完全失败（3 套循环 + 风险闸门 3 条实现路径）。
4. **商业层有"第二朵云"的残留**：私有云的账号/计费/支付已废弃但仍在维护，且鉴权与 jkgj 错配——这不是漏洞，是路线分叉。
5. **测试是"实现形状测试"**：AST/源码字符串断言（如"源码里不得出现 `write_text(`"）在重构时必然红，这反过来锁死了重构空间。

---

## 3. 优化方案

### 3.0 目标架构与六条边界规则

```
┌ 入口（薄壳 ≤80 行/个）: main.py │ run_headless.py │ agent_service.py │ worker_service.py
├ core/agent/     单一循环 loop.py + actions/ 注册表 + host_{playwright,qt}.py(Driver 协议)
├ core/policy/    闸门唯一入口 decide(action,params,ctx)->Decision{allow|confirm|deny,reason}
├ core/store/     jsonfile(原子写) / jsonl(带锁追加) / sqlite(DSN+迁移+readonly)
├ core/domain/    17 域真源(保留 DOMAINS) + data_source 门面 + agent_data_hub 只读快照
├ core/plugins/   契约硬化: manifest 必填 + schema 校验 + 权限 + 启用/禁用 + 执行隔离
├ core/tenant/    身份/租户/权益/计费单一出口(jkgj 在线 + 本地缓存离线宽限)
├ ui/runtime/     TaskRunner + WorkerRegistry（唯一线程原语）
├ ui/services/    config_store / tenant_bus / im_outbound / watch_controller（无 Qt 可测）
├ ui/pages/       每个 page ≤800 行，widget 只做渲染
└ 商业: jkgj(唯一控制面) + private-cloud(只留版本/设备/下载) + market(仅本机或签名)
```

**六条边界规则（可写进 CI 门禁）**

1. **R1 入口薄**：入口只做装配与参数解析；任何业务判断不得写在入口。
2. **R2 内核单源**：只有一条 step 循环；宿主只实现 `Driver`（evaluate/goto/locator/screenshot）；动作集由注册表生成，宿主用 `HOST_CAPS` 过滤。
3. **R3 能力有契约**：工具调用先过 `tool_contract.validate_call(manifest, action, params)`，**默认拒绝**；`tenant_id`/凭据由宿主注入，禁止模型传。
4. **R4 数据单写**：每域唯一写入方；跨域只读；派生态必须带来源引用；持久化只经 `core/store` 原语。
5. **R5 UI 无业务**：UI 不 import `private-core/desktop_twin`、不直连 sqlite、不读写 config.json、不自造线程；状态单源 + 信号驱动。
6. **R6 商业单控制面**：在线权威 = jkgj；离线只读缓存 + 明确宽限语义；`private-cloud` 只保留版本/设备。

### 3.1 阶段 0：止血（1~2 周，10 件事，每件都可独立上线）

| # | 动作 | 落点 | 验收 |
|---|---|---|---|
| 0.1 | **测试与生产状态隔离**：`OOA_TWIN_ENV=test` 时全部落 `data/_test/<pid>/`；`twin_guard.json.source` 加 actor 白名单断言；启动时发现非白名单 source 记 fatal 事件 | `guard`/`twin_policy`/`conversation`/`executor`/`watch_intent` 路径解析收敛为 `TwinPaths` | `data/` 不再出现 `*_verify*`；跑一次全量脚本后 `twin_guard.json` 不变 |
| 0.2 | **工具闸门默认拒绝**：`WRAPPER_ACTIONS` 改为"params 含 action/op ⇒ 必展开"，覆盖 send/publish/submit/upload/delete/pay/execute；删 `content_distributor` 的 `allow_high_risk=True` 硬编码 | `core/action_guard.py` | 61 个插件的高风险子动作全部弹确认；`verify_*` 全绿 |
| 0.3 | **敏感插件对模型隐身**：`credential_tool/email_send_tool/file_system/content_distributor/plugin_generator/market_search` 进 `HIDDEN_FROM_AGENT_TOOLS`；`credential_tool.get` 只回 `username + has_password` | `core/agent_engine.py`、插件 | 模型工具清单不含这 6 个；密码不再出现在任何工具返回值 |
| 0.4 | **生成器 staging + AST 白名单**：生成到 `data/plugin_staging/`，人工点安装；禁同名覆盖 | `plugins/tools/plugin_generator` | 生成不落 `plugins/`；覆盖内置名被拒 |
| 0.5 | **验签信任锚固定**：忽略市场返回的 `public_key`，只用本地/内置公钥；`_download_and_extract` 加 zip-slip 白名单（复用 `deployment/updater.py` 已有写法） | `core/plugin_manager.py` | 自带公钥的假市场包被拒 |
| 0.6 | **市场默认安全**：默认 `127.0.0.1:8765` 改端口避冲突；无 token 时拒绝启动而非"无鉴权放行" | `market/server.py` | 无 token 启动即失败并提示 |
| 0.7 | **网关额度原子化 + 补账**：预留 UPDATE 同时校验总额度；结算后必写一行 `usage_log`（账号模式写 `settle_status="cloud_account"`）；预留加 TTL 回收 | `gateway/llm_gateway.py` | 并发压测不超卖；每笔扣费有账 |
| 0.8 | **跨云鉴权二选一**：升级链路改打 jkgj 域，或私云改验 jkgj RS256 公钥（绝不共用 `OOA_CLOUD_SECRET`） | `core/deployment/network.py`、`private-cloud/security.py` | 升级/心跳 200 |
| 0.9 | **修 `ActionBlocked` 与授权回收**：统一返回 `Result` 不抛；`_consume_approval` 改为"发送成功后消费"或异常必 `_restore_approval` | `desktop_twin/autoloop.py`、`executor.py` | 新增测试：发送中途急停 → 授权退回且不重发 |
| 0.10 | **删文案判据**：6 处 `reason.startswith(...)` 改 `state_code + scope` | `autoloop`/`monitor_dock`/`main_window` | 改 reason 文案后恢复逻辑不变 |

> 阶段 0 的纪律：**只收紧，不放宽**。每条都要有"更严"的验收脚本，不允许改判据通过。

### 3.2 阶段 1：统一执行内核（3~4 周，最高 ROI）

**目标**：把 CLI 引擎下沉为库，删掉 GUI 第二引擎，消灭 ~2,000 行重复。

| 步 | 动作 | 目标产物 | 验收 |
|---|---|---|---|
| 1.1 | 从 `run_headless.run_task` 抽出与宿主无关的循环 | `core/agent/loop.py`（step 循环 + 失败状态机 + done 自检 + 轨迹埋点） | 录制回放：同一脚本在旧/新循环产出逐事件一致 |
| 1.2 | 抽动作注册表 | `core/agent/actions/*.py`：每个动作一个 `Action(execute, risk, needs_caps)`；`core/capabilities.py` 生成工具清单与 prompt 片段 | 新增一个动作只改 1 个文件 + 1 行注册；两宿主自动同步 |
| 1.3 | 抽 Driver 协议 | `core/agent/host_playwright.py`（现状搬移）、`core/agent/host_qt.py`（QWebEngine 适配） | `loop.py` 内不出现 `page.evaluate` 之外的引擎分支 |
| 1.4 | 宿主瘦身 | `run_headless.run_task` ≤80 行；`ui/agent_worker.AgentRunner` 只做 Qt 调度（删 726–1131 的重复判定）；`agent_engine._think/run` 真删 | `python -m py_compile` + 全部 verify 脚本 |
| 1.5 | 提示词单源 | `core/prompt/system.md` + `render.py`，按 `HOST_CAPS` 裁剪 | 两宿主 prompt 由同一模板渲染；规则条数一致 |
| 1.6 | 持久化原语 | `core/store/jsonfile.py`（替 20 处原子写）、`jsonl.py`（带 msvcrt/fcntl 锁，修任务历史竞态）、`sqlite.py`（DSN + 迁移 + readonly，修 kernel_store 每次 DDL） | 并发 100 次写任务历史零丢行 |
| 1.7 | 解反向依赖 | 新建 `core/runtime/headless_runner.py`、`core/runtime/service_app.py`；core 内禁止 `from run_headless/agent_service` | `import core.agent.loop` 在无 Qt、无私有库环境可用 |
| 1.8 | 私有库适配器 | `core/integrations/desktop_twin.py`：一次 `load()` + `Unavailable` NullObject，替代 8 处 `sys.path.insert` | 私有库缺失时 `core` 可 import，调用方拿到明确 `Unavailable` 而非空串 |

### 3.3 阶段 2：UI 组件化（4 周，不重写）

> 前提：`ui` 已被 195 个脚本按"属性契约"断言（`page.chat`、`tenant_id`、`set_tenant`、页索引 0~8）。因此**只做抽取 + 双层保留，不改属性名/信号名/页索引**。

| 序 | 目标 | 替换对象 | 风险 | 预期收益 |
|---|---|---|---|---|
| 2.1 | `ui/runtime/async_runner.py`：`TaskRunner(generation, cancel_event, timeout)` + `WorkerRegistry` | 4 套线程原语、43 个 QThread 子类中的 30+、3 份孤儿回收咒语 | 低 | 关窗/孤儿/竞态一次修掉，-1,500 行 |
| 2.2 | `ui/services/config_store.py`：`read/write_section/subscribe` + 文件锁 | 6 个模块直读写 config.json、3 套原子写、`state_store.py` | 中 | 配置单源，白名单保护全局生效 |
| 2.3 | `ui/presenters/intent_router.py`：纯函数 `route(text, scene) -> Command` | `_on_scene_task`(290) + `_on_desktop_command`(187) + `_normalize`(152) + `task_pages.ACTIONS` | 中 | 629 行内联 → ~400 行纯函数 + 每场景 20 行 dispatch |
| 2.4 | 拆 `MainWindow` → `ui/controllers/{auth,runner,browser_shell,layout}.py`，`MainWindow` 只做组合根 | 191 方法 | 中高 | 5,245 → ≤800 行 |
| 2.5 | 拆 `MonitorDock` → `watch_controller.py`（状态机）+ `MonitorView`（渲染） | 85 方法 | 高（红线代码） | 保留 KS 调用顺序与 fail-closed，可单测状态机 |
| 2.6 | `ui/components/`：`Card/SectionHead/EmptyHint/FileField/ConfirmCard` + 主题令牌 | 6 套 builder、41 处散落 `#RRGGBB`、3 套确认 UI | 低 | 视觉一致，改主题不漏 |
| 2.7 | `ui/services/im_outbound_service.py`：`reserve→consent→token→execute→commit→audit` | `IMWorkbenchPage.send_message`(152) + 企微同款 | 中 | 出站闸门单点，可审计 |
| 2.8 | `ui/services/tenant_bus.py`：`TenantScope` 对象 + 变更信号 | 12 个对象逐个 `set_tenant`、`_ui_tenant` 缺陷 | 中 | 新增页面不必回来改扇出 |

### 3.4 阶段 3：数据与商业收敛（3 周）

1. **数据**：补 17 域的派生标记与来源引用（`dialog_*`/`wx_messages` 标 projection）；修 `DOMAINS` 悬空声明；把 `im_thread` 的写入方从 `ui/im_workbench_page` 下沉到 `core/im_message_store`（新建，补上缺失模块）；联系人 `identity_id` 幂等回填（先只读扫描 → 映射建议 → 用户确认 → 回填 → 兼容期）。
2. **商业**：`private-cloud` 只留版本/设备/灰度/下载，删 `routes/auth.py`、`routes/billing.py`、`payment/`、`admin/`（约 1.1k 行 + Flask-Admin 依赖）；删死字段 `Plan.features`/`Subscription.used_tokens`/`FeatureQuota.used` 或接上执行点；权益判定收敛为"jkgj permissions + 积分（在线）+ 本地缓存（离线宽限 24h）"。
3. **生态**：`market/` 移出主交付物或仅本机 + 签名；`community/` 删除（5KB + FlaskBB，零引用）；`distributed/` 删 `redis_backend`/`memory_backend`，只留 sqlite（marketing 需要），或整包降级为 `core/marketing_queue.py`。
4. **插件合并（先删后建）**：`dom_actions` 为唯一动作内核，废弃 `navigate/click/fill/scroll/read` 5 个微工具；新增 `core/fetcher.py` 供 4 处抓取共用；废弃 `search_tool`、`skill_baidu_search`；`scheduler_tool` 删除（`cron_tool` 保留，但必须真实注入 command handler）；`memory_tool/knowledge_tool/profile_tool` 降为 `core/tenant_memory` 的只读薄壳。

### 3.5 阶段 4：测试与治理（持续）

1. **pytest 分层**：`tests/contract/`（10~12 个，无网络无 GUI）：`parse_decision` 鲁棒性、风险闸三端一致、`fill_form` 映射、`Orchestrator` 断点、`canonical_tenant` 别名、`_append_history` 并发、`agent_service` 结果契约、prompt 单源断言、工具契约默认拒绝。
2. **e2e**：保留 `tools/smoke/regression.py` 作为唯一端到端门禁；其余 194 个脚本归档 `tests/legacy/`（不删，保留事故证据检索价值）。
3. **CI**：新增 Windows job，只跑 contract + `py_compile` + 三条 grep 门禁（禁新增 `#RRGGBB`、禁新增 config.json 直读、禁新增 `except: pass`）；ubuntu job 只保留密钥/版本扫描。
4. **门禁即纪律**：把"禁止新增 QThread 子类/禁止 core 反向 import 入口/禁止 UI 直连 sqlite"写成 lint 规则（现有 `except Exception` 495 处说明团队靠"防守式重写"而非层约束）。
5. **卫生**：删 33 个 `.bak*`；`.workbuddy/tmp` 与 `dist/_polluted_2gb` 清出仓库；`data/` 的 173 个测试残留迁 `data/_test/` 并加保留期。

### 3.6 删减清单（预计 -6k~8k 行，-3 个依赖）

| 对象 | 理由 |
|---|---|
| `private-cloud/{routes/auth,routes/billing,payment/,admin/}` + 6 张账号/订单表 | 身份/会员/订单/支付已全部迁 jkgj |
| `community/` | 零引用 + FlaskBB 重依赖 |
| `distributed/{redis_backend,memory_backend}.py` | 与"零外部服务"红线冲突，并发已被钉为 1 |
| `plugins/tools/{search_tool,scheduler_tool,navigate_tool,click_tool,fill_tool,scroll_tool,read_tool}` | 与 `search_engine`/`cron_tool`/`dom_actions` 三重同构 |
| `plugins/skills/*`（3 个） | `PluginType.SKILL` 无消费者，永不执行 |
| `core/user_context.py`、`agent_engine._think`、`plugin_manager.{register_hook,trigger_hooks,_download_and_extract}`、`core/workflow.py` | 死代码/重复实现 |
| `run_headless` 内的 11 处插件直连实例化 | CLI 与 GUI 两套插件装配 |
| `ui/` 内 6 套卡片 builder、41 处散落色值、3 套确认 UI、3 套孤儿线程回收 | 组件层替代 |

### 3.7 度量（北极星指标）

| 指标 | 现状 | 目标 |
|---|---:|---:|
| Agent 循环数量 | 3 | 1 |
| 新增一个动作需改的文件数 | 3 | 1 |
| 最大单文件 | 5,227（main_window） | ≤800 |
| 最大单函数 | 1,159（run_task）/ 507（_tick_impl） | ≤120 |
| 任务历史副本 | 4 | 1 |
| JSON 原子写实现 | 20 | 1 |
| 工具调用过闸覆盖率 | 3/61 包装器 | 61/61（默认拒绝） |
| `OOA_*` 环境变量 | 155 | ≤40（仅密钥与部署地址） |
| 手工验收脚本 | 195 | 12 contract + 1 e2e（其余归档） |
| 云端控制面 | 2（jkgj + private-cloud 账号体系） | 1（jkgj） |
| `except: pass` | 495 | 只减不增（CI 门禁） |

---

## 4. 实施纪律与风险

1. **先契约后合并，先止血后重构**：阶段 0 的 10 条都是"只收紧"，与重构解耦，可立刻做。
2. **影子实现 + 开关**：线程、config、intent_router 三块最适合 `OOA_UI_*` 环境变量双跑；跑通真机再删旧码。
3. **录制回放**：拆 `autoloop`/`run_headless` 之前，先用 mock capture+OCR 把现有 tick 的事件序列录成 golden，逐步 diff——这是不看代码也能证明"行为未变"的唯一手段。
4. **不动清单**：§1.5 的 10 条红线判据、`state_code` 全集、`MARK handled` 时机、OCR 三态含义、`claim_agent` 互斥、`twin_watch.json` 与 `twin_guard.json` 分离——重构期间任何一步都不得改。
5. **迁移数据纪律**：先只读扫描 → 生成映射建议 → 用户确认 → 幂等回填 → 只读兼容期 → 最后切写入。不删旧数据、不自动合并同名。
6. **最大风险是"重构把事故补丁语义拆散"**：`autoloop` 与 `monitor_dock` 的注释就是需求文档，拆解时每条注释必须映射到新的单一契约（`decide()` 表 / `send_gate` / `classify()`），而不是搬进另一个函数。

---

## 5. 附录：关键证据索引

| 主题 | 位置（符号优先） |
|---|---|
| 17 域真源登记 | `core/data_source.py::DOMAINS`、`canonical_tenant`、`unified_threads`、`audit_sources` |
| 只读快照 | `core/agent_data_hub.py::build/prompt_block`；接入点 `ui/agent_worker.py:64`、`ui/im_workbench_page.py:182/296`、`ui/commander_page.py:62` |
| 执行原语 | `core/agent_runtime.py::parse_decision/dispatch_qt/classify_result/answer_selfcheck`（`risk_gate` 仅被 `dispatch_qt` 内部调用，宿主各自调 `risk_label`） |
| 两套循环 | `run_headless.py:650-1808`、`ui/agent_worker.py:726-1131`、`core/agent_engine.py::run(已退役)` |
| 桌面替身循环 | `private-core/desktop_twin/autoloop.py::run_forever/tick/_tick_impl/_handle_customer` |
| 替身闸门 | `guard.py::KillSwitch.allow/rate_ok/count_send/pause/resume_state`、`wechat_agent.py::release/consume/discard`、`perception.py::verify_active_chat` |
| 替身策略 | `twin_policy.py::compile_instruction/mutes/prio/drafts`、`agent_policy.py`（门面） |
| UI 上帝对象 | `ui/main_window.py::MainWindow`、`ui/monitor_dock.py::MonitorDock`、`ui/agent_worker.py::AgentRunner` |
| 插件契约 | `sdk/plugin_base.py`、`core/plugin_manager.py::load_plugin/runtime_health/install_plugin` |
| 工具闸门 | `core/action_guard.py::WRAPPER_ACTIONS/risk_label`、`core/desktop_tool_runtime.py`（正确模板） |
| 商业真源 | `core/user_auth.py::current_session`、`core/server_entitlements.py::allow`、`core/llm_accounting.py::reserve/settle` |
| 网关计量 | `gateway/llm_gateway.py::chat/check_tenant/_reserve_budget/_settle_budget/contract_llm_chat` |
| 私云 | `private-cloud/security.py`、`routes/{auth,billing}.py`、`terminal/routes.py`、`ops/console.py` |
| 交付流水 | `build.bat`、`installer/version.json`、`tools/align_guard/*`、`tools/four_end_sync/*`（本地/GitHub/服务器/COS 四端） |
| 验收脚本 | 根 `verify_*.py`(61)、`probe_*.py`(6)、`tools/smoke/*.py`(128)、`private-state/verify_*.py`(101) |
