# 全 Agent 实时数据层：现状审计与落地方案（2026-12-07）

> 用户目标原话：「软件现在是一个全 Agent 的生态系统，所有用户数据要 Agent 能实时存储，实时调用，实时能用，这样我们设计的 Agent 才能全面了解用户，更好的为用户服务。」
>
> 结论先行：**当前不是实时统一数据层**，而是「17 个业务域各有唯一真源 + 拉取式快照 + GUI 信号」。要做成全 Agent 实时数据层，必须补三件东西：统一写事件、统一只读快照、统一注入面。绝不能把"所有用户数据"理解成"无授权全量喂给模型"。

---

## 0. 不可回退的边界

1. **实时 ≠ 无授权全量**。Agent 只取当前工作空间、当前任务最小必要的数据。
2. **凭据永不入 Agent**：token、JWT、支付密码、验证码、API Key、票据原文一律不进上下文、不进快照、不进外部 Agent。
3. **候选确认制**：`fact_candidates` 未确认内容任何路径都不进 prompt；只有 `tenant_memories.status='active'` 可用。
4. **租户硬隔离**：所有读取经 `canonical_tenant()`；未登录不拿默认工作空间知识冒充当前账号。
5. **写仍归各域模块**：数据层只读事件与快照，不代写业务，避免绕过 `board_executor` / `rate_ok` / 急停闸门。
6. **外部 Agent 默认不接收用户数据**：A2A/ACP/MCP 只在用户明确允许时拿脱敏后的最小上下文，不传 token。
7. **本地优先**：用户知识库与历史默认本地；跨设备同步是独立立项，不顺便做。

---

## 1. 现状盘点

`core/data_source.py::DOMAINS` 已登记 **17 个业务域**，每个都有唯一写入方：conversation、contact_relation、voice、memory、fact_candidate、kb_registry、identity、task_history、im_thread、im_message、quick_reply、im_attachment、leads、retention、im_business、reminder、kernel、chat_retention（含两个别名/一致性声明）。

但"有真源"不等于"Agent 能实时用"：

| 能力 | 现状 | 断点 |
|---|---|---|
| 实时存储 | 写入即时落各域 SQLite/JSON/文件 | 没有统一变更事件；写完后其它模块不知道，只能靠轮询或用户手动刷新 |
| 实时调用 | `unified_context.resolve()` 是按需拉取，读取前比对本地库签名重编译 | 只覆盖画像/已确认知识/语气，不含 leads、retention、reminder、im_business、task_history、社区、管家订单 |
| 实时能用 | headless 已注入 `browser_task` 上下文；IM 用 `im_draft`；H5 刚做过桥 | **GUI 浏览器代理未注入统一上下文**；外部 Agent 没有统一上下文入口 |

具体证据：

- 全仓 core/ui/gateway **没有 `event_bus` / `subscribe` / SSE / WebSocket 数据推送**。事件只有 GUI 内部 `pyqtSignal` 和 `CommanderKernel._emit`，不跨模块订阅。
- `ui/agent_worker.py` 构建 system prompt 时传空 `user_context`/`kb_context`，GUI 浏览器 Agent 当前不读统一上下文；`run_headless.py` 读。
- `core/community.py` 的社区数据是内存缓存，未打开社区页就 `not_cached`，Agent 无法实时调用。
- `ui/personal_center_page.py` / `core/personal_center.py` 是展示快照，不是 Agent 上下文源。
- `core/agent_memory.py` 的 `data/agent_memory.json` **无 tenant_id**，跨工作空间共享站点选择器/备注，与多用户隔离目标冲突，至少不能作为"用户数据实时层"的可信源。
- `core/llm_accounting`、`gateway/llm_gateway`、`core/cost_guard`、`core/community` 等各有本地缓存；失效触发点分散，缺少统一版本号。

---

## 2. 目标架构：三层，不建第二套数据真源

```text
写侧（不变）：各域唯一写入方 → 真源落盘
      ↓ emit
事件层 core/data_events.py：{domain, tenant_id, op, ref, ts, actor, trace}
      ↓ invalidate
快照层 core/agent_data_hub.py：build(tenant, scene, query, domains) → {version, text, sources, degraded}
      ↓ inject
注入面：headless / GUI browser / IM draft / H5 bridge / Commander
```

### 2.1 事件层（新增，进程内，不落盘）

- 只做通知，不做写入、不做持久化、不做跨进程权威。
- `emit(domain, tenant, op, ref)` 线程安全；订阅方按 tenant 过滤。
- 失败留痕但绝不阻断业务写；不引入新的真源。

### 2.2 快照层（新增，只读门面）

- 默认域白名单：`memory`、`kb_registry`、`voice`、`contact_relation`、`im_business`。
- 可申请域：`leads`、`retention`、`reminder`、`task_history`、`im_message`、`community`、`identity`（只读公开字段）。
- 永不纳入：`fact_candidate`（未确认）、凭据/token/票据、支付信息、验证码、附件原文。
- 每次 `build()` 带 `version` 与 `freshness`，事件到达即失效；无事件时按短 TTL 兜底。
- 任何域读失败都标 `degraded`，不拿空值伪装成"用户没有数据"。

### 2.3 注入面（统一）

- headless：`run_headless.run_task()` 继续走 `unified_context`，逐步迁到 `agent_data_hub.build()`。
- GUI 浏览器：`AgentRunner` 后台线程解析上下文并注入 system prompt（P0 立即修）。
- IM 草稿：`im_draft` 场景继续走统一真源。
- H5：已用 `core/h5_context_bridge` 文档级注入 `jkgj_action`。
- 总指挥/外部 Agent：只传显式允许的最小上下文，不传 token/uid。

---

## 3. 分阶段路线

### P0（低风险，可立即做）

1. 修 GUI 浏览器代理未注入统一上下文：后台 QThread 解析 `browser_task`，注入 system prompt。
2. 建立 `core/data_events.py` 事件契约与关键写点 hook（tenant_memory、board_executor、im_message_store、user_auth 切账号），只发事件不改业务。
3. 建立 `core/agent_data_hub.py` 只读快照，先接 unified_context + im_business，补专项验收。

### P1（需拍板后做）

4. 白名单扩展到 leads / retention / reminder / task_history / community，并补对应缓存失效。
5. 服务端 H5 前端读取 `window.__OOA_UNIFIED_CONTEXT__`，让已做好的过桥真正被消费（另一项目）。
6. `agent_memory.json` 迁到按 tenant 隔离或明确降级为"全局公开站点经验"，消除跨用户备注风险。

### P2（独立立项）

7. 跨设备同步 / 服务端事件推送 / 云端向量库：需要云服务、用户授权、同步冲突策略，不能顺手做。

---

## 4. 需拍板

1. 第一批纳入哪些域？建议：`memory + kb_registry + voice + im_business`（最安全、已有真源）。
2. 是否允许外部 A2A/ACP Agent 接收最小上下文？建议默认否，逐次授权。
3. 实时性目标：任务启动时读取最新快照（秒级）即可，还是要求任务中途数据变化即时推送（需事件总线常驻）？
4. 是否把社区/管家订单纳入 Agent 上下文？它们跨账号，需要更严格的字段白名单。

---

## 5. 实施状态更新（2026-12-07，用户拍板后）

用户拍板：第一批纳入**画像+知识+语气+联系人、IM 业务绑定、线索/留存/提醒、社区+管家订单**；
外部 Agent **逐次人工授权后接收**；实时机制为**任务启动时读最新快照**；
站点记忆**按租户隔离**。据此已落地：

| 项 | 状态 | 说明 |
| --- | --- | --- |
| `core/agent_data_hub.py` | 已实现 | 只读任务启动快照，字段白名单 + 脱敏；`freshness=task_start_snapshot`；域失败只写 `degraded` |
| headless / GUI 浏览器 / IM / H5 | 已接入 | 全部改读 hub；不再各自直连 `unified_context` 拼上下文 |
| 外部 Agent 逐次授权 | 已实现 | `core/commander.py::attach_user_context` 只在 `awaiting_confirm` 接受；`core/commander_adapters.py::authorized_prompt` 未授权只发任务文本；`ui/commander_page.py` 每次确认都重新弹窗询问，不记忆授权 |
| `core/agent_memory.py` 租户隔离 | 已实现 | 落盘改为 `data/agent_memory/<scope>/memory.json`；`scope=scope_from_tenant(canonical_tenant(tenant_id))`；旧 `data/agent_memory.json` 永不继承/读写；`summary_for/record_success/record_publish` 新增可选 `tenant_id`，`run_headless` 显式传当前租户 |
| 事件总线常驻 / 跨设备云同步 | 未做 | 用户选择任务启动快照，本轮不引入；P2 独立立项 |

红线不变：凭据/token/验证码永不入 Agent；候选确认制不放宽；写仍归各域模块；
外部 Agent 默认不接收用户数据；任务中途实时推送不在本轮范围。

---

## 6. 社区作为生态共享内核数据（2026-12-07，用户拍板三层全做）

用户定位："社区目前还不是公开社区，就是生态用户的内部社区；内核数据一定要跟全生态打通、能共用。"
公网帮助中心保持现状（官方内容可 SEO，与讨论区权限不互通）。据此补齐三层：

| 层 | 改动 | 文件 |
|---|---|---|
| 真源层 | `DOMAINS` 新增 `community` 域：服务端 ooa_community_* 表为唯一权威，客户端内存缓存/agent_data_hub 快照/公网帮助中心均为派生视图，注明账号级隔离与权限不互通 | `core/data_source.py` |
| 读取层 | 新增 `server_knowledge()`/`official_docs()`：直接读 jkgj 服务端真源，字段白名单 + 摘要有界，**仅后台线程调用**，只读不写、未登录 fail-closed；既有 `cached_boards()`/`agent_read()` 的"只读本地缓存 not_cached"语义不变 | `core/community.py` |
| 注入层 | `agent_data_hub` 的 community 域从"仅本地缓存"升级为"服务端快照为主 + 本地缓存兜底"；27 篇官方说明/帮助按 `board_code` 结构化进快照，总指挥/浏览器/智聊/微信 Agent 统一检索 | `core/agent_data_hub.py` |

关键纪律：社区快照仍只读、不写业务库；token/uid/正文原文不进 prompt；服务端读失败写 `degraded`
不静默降级为"用户没数据"；Agent 写社区仍只生成草稿、经 `board_executor` 一次性令牌单条发布；
官方标识/审核仍由服务端判定。专项验收 `verify_community_shared_kernel_1207.py` **34/34**。

注：内部讨论区登录可见；公网帮助中心是单独可 SEO 的官方发布物，二者权限不互通，本轮未改。

### 6.1 增长 P0（2026-12-07，用户拍板先做 1+3+计数）
- **P0-1 官方说明随场景推送**：`agent_data_hub` 新增 `scene_board()` 映射（`browser_task→browser`、
  `im_draft/im→im`、`wechat→wechat`、`desktop→desktop` 等）；community 域构建时把当前场景对应板块的
  官方说明置于最前并带一句 140 字内要点（`[当前场景官方说明·X]`），其余板块说明仍保留。
  headless/GUI 浏览器/总指挥/智聊/H5 都在后台线程调 hub，开工即自动获得，无需打开社区页。
  未登记场景返回空串不猜测，全程不碰 GUI 线程网络。
- **P0-3 反馈采纳可视化**：需求反馈板块帖被官方标精华（`is_essence=1`）即视为"已采纳"——
  列表项与详情页显示"已采纳"徽标，无需新增字段/表；服务端 `notifications()` 增加 adopted 派生
  （`board_code="feedback" AND is_essence=1`），作者能看到"反馈已采纳"通知。生产已精确补丁部署。
- **活跃度最小计数**：`core/community_activity.py` 按 `jkgj:<uid>` 隔离落
  `data/community_activity/<scope>/activity.json`，只记 visit/publish/reply/like/report/adopted
  数字与日期，不含正文/昵称/uid、不联网、不入 Agent prompt；community 写函数成功时埋点，
  失败静默不影响主流程。作为增长杠杆基线。
- 验收：`verify_community_growth_p0_1207.py` **27/27**；生产采纳派生 SQL 只读验证通过、
  HUP reload 后服务 active、公网鉴权 401 不变。未做：真机 GUI 目视、SEO 落地页/注册 CTA（P0-2，未拍板）。

### 6.2 增长 P1（2026-12-07，用户拍板：曝光加权 + 文本分享卡 + 邀请入口 + 邀请积分）
- **声望与曝光加权**：新增 `core/community_reputation.py`，只做只读派生——精华/点赞/回复量形成权重，
  置顶帖最高；列表在「最新 / 热门」视图内重排，不改服务端分页、不改 `_threads` 真源、不写权威表。
  明确不发积分、不解锁权限；优质贡献徽标只标非官方高权重作者。
- **文本版分享卡片**：新增 `core/community_share.py`，只取白名单字段
  `goal/kind/status/elapsed_sec`；手机号、邮箱、token/口令/验证码、本机路径、长数字、
  敏感词命中一律 fail-closed 拒绝；逐次确认、一次性令牌、TTL 60 秒，确认后不联网、不自动外发。
  当前只有内核能力，UI 未接入一键外发按钮，避免误分享。
- **邀请入口与奖励**：侧栏「邀请好友」复用生产 `/h5/invite`，不新建第二套码；未登录不直接打开。
  文案不写死奖励数字，以邀请中心实时规则为准。既有券奖励状态机（30 天新用户、每日 5 / 累计 50、
  同设备/同手机号拦截）保持不变；另给邀请人一次性 +100 LLM 积分，好友不加积分。
- **生产落地**：新增 `services/invite_credit_bonus.py`，在 `_reward_notify()` 后独立事务调用，
  幂等键复用 `ooa_llm_admin_audit.detail` 的「邀请奖励积分:好友<invitee_id>」标记；
  失败只记日志，不阻断既有券奖励主流程。备份 `services/invite_reward.py.bak_credit_20261207_163309`。
- **验收**：新增 `verify_community_p1_1207.py` **37/37**；社区全套专项（词库 15、审核引擎 15、
  治理路由 52、治理 UI 30、社区一期 58、板块权限 14、共享内核 34、增长 P0 27）全绿；
  `verify_four_pages.py` PASS、核心 `regression.py` 7/7、相关文件 `py_compile` OK。
  生产只读回执：模块声明 `amount=100 / target=inviter_only / idempotent=True`、调用点在岗、
  `jkgj.service=active`、`/h5/invite` HTTP 200。未做真机 GUI 目视与正式运营观察。
