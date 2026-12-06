# 多用户自动办公代理（OOA）内核数据库检修报告（2026-12-06）

> 状态：**身份源 / GUI 权威键 / 接入顺序已拍板并完成全板块接线；历史行迁移未授权，未执行**。  
> 口径：正式名「多用户自动办公代理」，简称 OOA；代码中 `tenant_id` 只是一个用户工作空间的隔离键，不代表企业租户。  
> 本报告只记录已核实事实与已落地改动；未做的迁移、未拍板的选择不写成"已完成"。

---

## 0. 结论先行

1. **本地是业务事实源，云端只存管控元数据**：ooa-cloud 的 12 张表（users、orders、subscriptions、devices、version_releases…）没有一张存用户会话、好友、知识、线索；因此"打通"的主战场在 `data/` 下的本地库，不能用云端当业务真源。
2. **工作空间键已经分叉**：同一个产品里并存 `local`、`jkgj`、`T1`、`T4`、`default`、`t_es_human_*`、`t001` 等键，各库各自过滤，跨板块接不上。
3. **联系人/会话没有统一身份键**：微信好友在 `conversations.db.turns.customer`、`memory.db.wx_contacts.contact`、`data/long_memory/<空间>/contacts/*.json`、`leads.db`、`retention.db` 各存一份名字，没有可对齐的 `identity_id` / `thread_id`。
4. **存在两份互斥的账号唯一身份源契约**（jkgj users vs ooa-cloud users），代码当前跟随 jkgj，文档两份并存。这是"唯一真源"的 P0 阻塞项，必须用户拍板，不能由实现方自选。
5. **验证隔离此前漏了 6 个内核库环境变量**，verify 脚本可能污染真机线索/复盘/网关数据；本轮已补齐。
6. 仓库里**已有** `core/data_source.py`（分域唯一真源门面，已被 GUI/Agent 接入）与 `core/unified_context.py`。本轮核对后确认：权威登记表只有 `data_source.DOMAINS` 一处；新增的 `core/kernel_store.py` 已降级为**纯键解析器**（工作空间/别名/联系人/会话键），不再持有第二份权威声明。**不复制业务正文、不改任何发送闸门**；历史数据一行未迁移、未删除。

---

## 1. 本地内核库现状（只读盘点快照，2026-12-06 15:5x）

| 库/文件 | 主要表与行数 | 隔离键 | 写入方（核心模块） | 承载事实 |
|---|---|---|---|---|
| `data/memory.db` | tenant_memories 15 / fact_candidates 54 / wx_contacts 3 / wx_messages 25 / wx_voice 1 | `tenant_id` | `core/tenant_memory.py`、`core/wechat_relationship.py` | 五层记忆、事实候选、好友关系、语气样本 |
| `data/conversations.db` | turns 8 / state 4 / confirm_seen 59 | `tenant_id` + `customer` | 私域对话链（conversation.py） | 会话轮次、未读状态、确认卡去重指纹 |
| `data/dialog_turns.db` | dialog_turns 584 / dialog_tags 1755 / dialog_entities 55 | `tenant_id` + `customer` | `core/dialog_store.py` | 对话分析明细（意图/主题/情绪/风险） |
| `data/dialog_stats.db` | dialog_events 707 / dialog_daily 14 | `tenant_id` + `customer` | `core/dialog_stats.py` | 统计聚合，不是原文源 |
| `data/leads.db` | leads 13 / lead_followups 0 | `tenant_id` | `core/lead_hub.py` | 线索 |
| `data/retention.db` | customers 0 / revisit_log 0 / cycle_model 0 | `tenant_id` | `core/retention_hub.py` | 复购与回访 |
| `data/gateway.db` | tenants 5 / usage_log 80 / feature_quota 4 | `tenant_id` | `gateway/llm_gateway.py` | 计量与配额（后端概念） |
| `data/reminders.db` | 由 `core/reminder_engine.py` 定义（OOA_REMINDER_DB） | `tenant_id` | reminder_engine | 提醒 |
| `data/tenant_kb_registry.json` | 仅一个 `jkgj` 工作空间、3 个云端知识库配置 | `tenant_id` | `core/tenant_kb_registry.py` | 知识库连接配置，不是知识事实 |
| `data/long_memory/<空间>/profile.json` + `contacts/<好友>.json` | 多空间目录（含 T1、local、jkgj、default、测试空间） | 目录名（= 空间 key 派生） | `core/long_memory_local.py` | 画像与好友档案的可读副本 |
| `data/runtime_events.jsonl`、`twin_guard.json`、`user_session.json` | 事件/闸门/会话缓存 | 全局或空间字段混用 | 各运行时模块 | 审计、急停、登录缓存（非权威账号源） |

路径覆盖变量名（各模块 import 期读取）：`OOA_MEMORY_DB`、`OOA_CONV_DB`、`OOA_DIALOG_TURNS_DB`、`OOA_DIALOG_STATS_DB`、`OOA_LEADS_DB`、`OOA_RETENTION_DB`、`OOA_REMINDER_DB`、`OOA_GATEWAY_DB`、`OOA_KB_DIR`、`OOA_LONG_MEMORY_DIR`。

---

## 2. 已核实的问题与证据

### P0 · 账号唯一身份源互相矛盾

| 契约 | 位置 | 主张 | 时间 |
|---|---|---|---|
| `docs/JKGJ-API-CONTRACT.md` | §0.1 | 唯一身份源 = **ooa-cloud users**；jkgj 只留 `ooa_user_id` 关联，RS256 验签 | 15:32 |
| `docs/JKGJ-OOA-API-CONTRACT.md` + `core/user_auth.py` + `core/jkgj_api_client.py` | 头部 | 唯一身份源 = **jkgj users**；停用 ooa-cloud 账号 | 15:47 / 15:51 |

两份契约都写"待服务端实现"，服务端一行未动。代码目前跟随后者。**在用户拍板前，`kernel_store.authority_of("account_identity")` 如实返回 `PENDING_USER_DECISION`，不冒充已统一。**

### P1 · 工作空间键不统一

| 库 | 实测 `tenant_id` 样本 |
|---|---|
| conversations.db / memory.db | `local`、`jkgj` |
| dialog_turns.db / dialog_stats.db | `T1`、`T4` |
| leads.db | `t_es_human_88281` 等 |
| gateway.db | `t001`、`default`、`local`、`e2e_probe`、`svc_probe` |
| long_memory 目录 | `local`、`jkgj`、`T1`、`T2`、`default`、`fullchain_verify`、`_qc_sensitive_1206` 等 |

后果：同一个用户在不同板块被当成不同用户；测试/probe 数据与真实数据混在同一命名空间。

### P1 · 对话正文多处落地但没有权威声明

`conversations.db.turns`（8 行，草拟上下文）、`dialog_turns.db.dialog_turns`（584 行，分析明细）、`memory.db.wx_messages`（25 行，语气样本）、`dialog_stats.db.dialog_events`（707 行，统计）都含对话正文/计数，彼此没有外键或派生标记，无法判断哪份是原文、哪份是投影。开发注解中已声明前两者职责不同（见 `core/dialog_store.py` 文件头），但缺少机器可读的权威登记。

### P1 · 联系人身份没有稳定键

`memory.db.wx_contacts` 3 行、`long_memory` 的联系人 JSON、`conversations.db.state.customer`、`leads.db.leads.name/contact` 均以**显示名**对齐。名字一旦改字或被 OCR 读错（此前已出现 `口×`、`MHE` 等碎片），跨板块链路即断。红线要求严格匹配（"王飞"≠"王飞燕"），不能靠模糊归并补救。

### P1 · GUI 里同一个用户出现三个工作空间键（部分已修）

| 位置 | 取值 | 后果 |
|---|---|---|
| `ui/main_window.py::_setup_ui` / `_on_session_changed` | `_gateway_cfg["default_tenant"]`（通常 `local`）给 agent_engine / MonitorDock / 任务页 | 主 Agent 记忆按 `local` 读 |
| `ui/main_window.py::_apply_gateway_tenant` | `session_selector.currentText()`（显示名，如「本机默认」）建 gateway 租户 | 网关计量与 Agent 键不同 |
| `ui/im_workbench_page.py` / `ui/jkgj_console_page.py` | 选择器显示名 / `getattr(self, "tenant_id", "")`（主窗口此前没有该属性，恒为空串） | 站内 IM、管家上下文与主 Agent 接不上 |

本轮已修：主窗口新增并维护 `self.tenant_id`，管家页不再拿到空串；主窗口相关回归 35/35。**尚未修**：`default_tenant` 与选择器显示名仍未归一，且哪个键应作为服务端身份派生的权威键待拍板（见 §5）。

### P2 · 验证隔离缺口（本轮已修）

`core/verify_isolation.py::_STATE_ENVS` 此前只覆盖会话/记忆/事件/锁，遗漏 `OOA_DIALOG_TURNS_DB`、`OOA_DIALOG_STATS_DB`、`OOA_LEADS_DB`、`OOA_RETENTION_DB`、`OOA_REMINDER_DB`、`OOA_GATEWAY_DB`、`OOA_KERNEL_DB`。后果：verify 脚本可能写真机业务库，制造假事实。

### P2 · 权威源表述不一致

- `docs/architecture.md` 写 MySQL，`private-cloud/models.py` 实际用 PostgreSQL（SQLAlchemy `postgresql+psycopg`）。
- 产品名旧称（"开源办公助手""网页效率工作台"）在 README/白皮书/多篇文档中与正式名混用。

---

## 3. 本轮已落地的改动

| 改动 | 文件 | 说明 |
|---|---|---|
| 确认既有真源门面 | `core/data_source.py` | 权威声明唯一登记处 `DOMAINS`（10 域）；已有 `tenant_read_aliases` / `unified_threads` / `contact_profile` / `audit_sources`，已接入 GUI 与 Agent |
| 新增内核键解析器 | `core/kernel_store.py` | 只存工作空间键、历史别名（保留原始大小写）、联系人键、会话键；权威源回读 `data_source.DOMAINS`，不自建第二份声明；冲突显式报错 |
| 接通历史别名 | `core/data_source.py::tenant_read_aliases()` | 跨域只读 IN 查询自动并入内核已登记别名；只影响读，不搬数据、不擦历史 |
| 补齐验证隔离 | `core/verify_isolation.py` | 新增 7 个内核库环境变量，verify 统一指向 temp |
| 新增验收 | `tools/smoke/verify_kernel_store_1206.py` | **28/28 PASS**：幂等、别名冲突拒绝、严格身份跨空间隔离、别名接通只读视图、权威表唯一、审计只读、隔离清单完整 |
| 主窗口共用工作空间键 | `ui/main_window.py` | 新增并同步 `self.tenant_id`，管家页不再恒拿空串；`verify_jkgj_console_1206` 35/35 |
| 修 three stale 验收夹具 | `tools/smoke/extra_scenes.py`、`tools/smoke/verify_jkgj_console_1206.py`、`tools/smoke/verify_im_workbench_1206.py` | 场景7 改断言隔离真源并加严跨空间隔离；IM 桥改 stub `unified_context.resolve`；都是夹具滞后，未放宽产品判据 |
| 正式命名同步 | `README.md`、`docs/WHITEPAPER.md`、`docs/OPEN_OFFICE_AGENT-ECOSYSTEM-20261206.md` | 中文名改「多用户自动办公代理」；英文名保留为历史代号；README 去掉"租户用户"表述 |
| 长期记忆 | `.workbuddy/memory/MEMORY.md` | 记录正式命名与口径 |

回归实跑：发布门禁 `tools/smoke/regression.py` **7/7 PASS**（修复前场景 7 因断言已废弃的无 tenant 插件库而失败）；`verify_chat_report_1202` 31/31、`verify_dialog_store_1202` 30/30、`verify_redline_r3` PASS、`verify_unified_context_1206` 53/53、`verify_im_workbench_1206` 36/36、`verify_jkgj_console_1206` 35/35。`python -m py_compile` 通过。现有业务库**未做任何数据迁移、合并或删除**。

---

## 4. 唯一真源契约（用户 2026-12-06 16:2x 拍板后定稿）

| 事实类别 | 建议权威源 | 其它库的定位 |
|---|---|---|
| 账号身份/会员/订单 | **已定：jkgj users**（`/api/ooa/*`，jkgj JWT） | `docs/JKGJ-API-CONTRACT.md` 的 ooa-cloud/RS256/ooa_user_id 方案已标废弃；本地 `user_session.json` 只做缓存 |
| 工作空间与别名 | **已定：gateway.default_tenant**（本机 `local`） | GUI 会话选择器只作显示名；`data_source.canonical_tenant()` 是各板块入口统一解析；别名只影响读取 |
| 联系人身份 | `data/ooa_kernel.db:identities`（只存键） | `wx_contacts` 存关系/备注；long_memory 存画像副本 |
| 会话正文 | `data/conversations.db:turns` | dialog_turns / dialog_stats / wx_messages 标为投影，带来源引用 |
| 知识事实 | `data/memory.db:tenant_memories/fact_candidates` | `tenant_kb_registry.json` 只存连接配置 |
| 线索/客户 | `data/leads.db:leads` | `retention.customers` 只引用 lead_id/identity_id |
| 审计事件 | `data/runtime_events.jsonl` | 各板块日志不得冒充审计真源 |

迁移纪律：**先只读扫描 → 生成映射建议 → 用户确认 → 幂等回填 ID → 只读兼容期 → 最后才切写入**。不删旧数据、不自动合并同名、不跨用户写。

---

## 5. 后半程（全板块一次接）已落地的接线

| 板块 | 接线方式 | 证据 |
|---|---|---|
| GUI 主窗口 | 新增 `_data_tenant()`，账户浮窗 / 能力页 / 工作台 / 微信执行链 / 网关计量 / 任务历史 / agent_engine / MonitorDock 全部取 `gateway.default_tenant`；会话名只作显示名 | `ui/main_window.py`；`verify_all_boards_tenant_1206` 18/18 |
| 记忆 / 关系 | `TenantMemory` / `WechatRelationship` 空键走权威键 | 18/18 专项断言 |
| 微信会话 | `conversation._key()` 走统一键 | 18/18 专项断言 |
| 对话分析 / 统计 | `dialog_store` / `dialog_stats` 写入落权威键，实测各写入 1 行并核对 `tenant_id` | 18/18 专项断言 |
| 线索 / 复购 / 提醒 | `LeadHub` / `RetentionHub` / `ReminderEngine` 入口统一 | 18/18 专项断言 |
| 知识 / 画像 / 上下文 | `user_context`、`unified_context`、`long_memory_local`、`chat_report` 入口统一 | 18/18 专项断言 |
| 站内 IM / 管家页 | IM 目录键由 `data_source.im_workspace_scope()` 统一；管家页沿用主窗口 `tenant_id` | `verify_im_workbench_1206` 36/36、`verify_jkgj_console_1206` 35/35 |
| 服务侧知识写入 | `agent_service._kb_tenant()` 走统一键 | py_compile + 专项回归 |

**刻意不接**：`plugins/tools/memory_tool`、`profile_tool`、`data_collector`、`marketing_review`、`database_tool` 等公开层插件落在 `~/.openofficeagent` / `~/OOAWorkspace`，**没有 tenant_id**；接入会把无隔离的全局库重新变成事实源，因此维持 `knowledge_facade.audit_stores` 标记 unsafe、并从画像注入链路排除。

**仍未做（用户未授权历史迁移）**：`T1` / `t_es_human_*` / `customer` 显示名等历史行**一行未回填、未合并、未删除**；只提供别名登记与 `ensure_identity()` 能力，待明确授权后再做幂等回填。

## 6. 验证与已知未绿项

- 已绿：内核键 28/28、全板块键 18/18、管家页 35/35、IM 工作台 36/36、IM 自动接待 37/37、统一上下文 53/53、聊天汇总 31/31、对话存储 30/30、工作流循环 46/46、GUI/红线 R3 PASS。
- 发布门禁 `regression.py`：场景 2/4/5/6/7  PASS；**场景 1（example.com 标题）FAIL**——`read` 后 done 自检报"未获取到内容/标题"。直连 Playwright 验证 `example.com` 返回 200 且标题 `Example Domain`，网络可达；执行链 `core/agent_engine.py` 与 `run_headless.py` 在本轮期间被并行线改动（16:34 / 16:36），该项**未冒充通过**，需并行线收敛后复跑。
- 旧验收夹具三处已按新契约更新（场景 7、管家页 stub、IM 桥），判据均等价或更严，未放宽产品质量门槛。

> 红线不变：身份严格匹配、一次一条串行、OCR 三态、急停/点窗接管、确认卡指纹去重、发送汇聚入口与 `rate_ok → count_send` 互斥，均不因本检修放宽。
