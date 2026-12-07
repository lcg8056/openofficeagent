# 智聊（AIM）独立大型软件架构设计

日期：2026-12-07
状态：架构骨架已落地第一阶段（消息仓储真源 + 应用服务层），UI 渐进迁移中
对齐：`docs/ARCH-REVIEW-20261207.md` §3.0 六条边界规则；`docs/IM-AUTOMATION-FEATURE-PLAN-20261206.md`；`docs/IM-PAIN-POINTS-DIFFERENTIATION-PLAN-20261207.md`

---

## 0. 一页结论

**产品目标**：智聊当前是 智办 生态内的聊天对接软件，目标是成为**独立的大型智能聊天软件**——能独立安装、独立启动、独立承载多账号多工作空间、可插拔多官方通道，同时作为生态 Agent 时可被总指挥调度。

**当前最大结构障碍**（基于代码实测，非臆测）：

| 事实 | 证据 | 后果 |
|---|---|---|
| `ui/im_workbench_page.py` 单文件 **2524 行、单类 80+ 方法、5 个 QThread** | `grep '^    def'` | UI 同时是视图、控制器、服务、仓储、状态机；无法脱离 Qt 运行与测试 |
| 会话真源写入方登记为 **UI 文件** | `data_source.DOMAINS["im_thread"].authority = ui/im_workbench_page.py` | 依赖倒挂：领域真源的权威写手在表示层 |
| `im_message` 的权威文件 **`core/im_message_store.py` 根本不存在** | `DOMAINS["im_message"].authority` 指向缺失文件 | 消息 CRUD/状态机/幂等键无独立层，文档与代码漂移 |
| 14 个 `core/im_*` 模块**零 Qt 依赖、统一 `describe()`** | 架构调研 | 领域层已实质存在，只差被正确分层调用 |
| 应用层编排（发送/自动接待）写在 Widget 方法里 | `send_message` 1741–1893、`send_wecom_message` 1319–1441、`auto_tick/_auto_apply` 1987–2154 | 业务逻辑无法 headless 测试、无法被第二入口复用 |

**架构结论**：不推倒重来。把**已存在的 14 个 core 模块确认为领域层**，补齐缺失的 `im_message_store`（会话仓储真源），新增 `core/im_services/`（应用服务层，无 Qt），把 UI 里"业务编排 + 仓储读写"逐步下沉。UI 变成薄表示层后，独立入口只是装配另一个壳。

---

## 1. 目标分层（依赖只能向下）

```
L1 表示层  ui/im_workbench_page.py（薄化目标 ≤800 行）
           ui/im_*_panel.py（可插拔设置面板）
           只做：渲染 / 事件转发 / 信号驱动；不写业务判断、不直连 data/
           │  只依赖 ↓
L2 应用层  core/im_services/           ← 本次新增
           session_service     会话/消息读写编排（幂等键、状态机）
           send_service        出站编排：预算→登录→令牌→急停→operator（唯一发送口）
           auto_service        自动接待状态机：入站同步→逐条起草→分级→回执
           context_service     只读上下文聚合（agent_data_hub 门面）
           ports.py            抽象接口：DraftProvider / ChannelAdapter / Clock / AuditSink
           │  只依赖 ↓
L3 领域层  core/im_message_store.py    ← 本次补齐（DOMAINS 已登记但缺失）
           core/data_source.py（tenant/scope/门面/来源锁定）
           core/im_risk_policy.py / im_presence.py / im_send_budget.py
           core/im_attachment.py / im_quick_reply.py / im_domain_router.py
           core/im_file_library.py / im_business_context.py
           纯 Python、零 Qt、describe() 契约、可 headless 测试
           │  只依赖 ↓
L4 基础层  core/channels/wecom_kf.py（官方 API 适配器）
           core/channel_credentials.py（DPAPI 凭证）
           core/board_executor.py（唯一令牌/闸门签发）
           core/store 语义（原子写 json / 追加 jsonl / sqlite）
           数据目录 data/im_workspace/<scope>/（租户隔离）
```

**依赖方向铁律**：L1 → L2 → L3 → L4。**禁止反向 import**；L3 禁止 import `ui.*`（当前 `im_workbench_page.py:70` 从 `ui.board_settings_panels` 读配置是待清技术债，迁移后由配置端口注入）。

---

## 2. 六条架构不变量（CI 可检）

对应全局 `ARCH-REVIEW` 六规则，落到智聊：

- **A1 消息单写**：所有 `threads.json` 写入只经 `core/im_message_store.py`；UI 不再直接 `save_threads`。仓储提供 `append_message(tenant, contact, msg, *, idempotency_key)`，内部原子写 + 幂等去重。
- **A2 发送单口**：外部发送只经 `send_service.send()` → `board_executor` 令牌 → `ChannelAdapter`；不存在第二条旁路（微信个人号仅草拟，走独立 `draft()` 端口）。
- **A3 闸门不重复实现**：风险分级只在 `im_risk_policy.classify`，在场只在 `im_presence.can_agent_act`，预算只在 `im_send_budget.reserve_send`，急停只在 `board_executor`/`guard`。服务层负责**编排**，不复制判据。
- **A4 UI 无业务**：表示层不出现 `reserve_send`/`issue_token`/`classify` 直接调用；全部下沉服务层。UI 通过 `present(view_model)` 渲染。
- **A5 租户单源**：`tenant_id` 一律由 `data_source.canonical_tenant()`/JWT sub 派生；任何模块自报 workspace 无效；`im_workspace_scope()` 是目录算法唯一实现。
- **A6 无 Qt 可测**：L2/L3/L4 全部可在无 `QApplication` 环境下用纯 Python 验收（当前 5 个 smoke 脚本已纯 core，作为基线）。

---

## 3. 关键设计决策

### 3.1 消息契约（平台无关）

`core/im_message_store.py` 统一消息结构，来源不由消息自称决定：

```
message_id (幂等键) | contact | role(customer|assistant|system)
text | at | status(sent|received|pending_confirm|failed)
parent_id(reply_to) | flags[] | attachments[] | reactions{}
actor_type(human|agent)   ← im_actor_type() 从结构字段推断
origin_channel           ← 门面硬编码/可信 bindings，不采信消息体
external_send(bool)      ← 仅官方通道闸门后为真
```

### 3.2 应用服务接口（无 Qt）

```
session_service.list_threads(tenant) -> list[ThreadView]
session_service.append_message(tenant, contact, message, *, idempotency_key) -> Result
send_service.send_local(tenant, contact, text, *, confirmed) -> Result   # 仅落库
send_service.send_local_gated(..., consent, confirm, write) -> Result    # P3：手动发送全闸门
send_service.send_external_gated(..., decision, consent, adapter) -> Result  # P3：官方外发全闸门
auto_service.choose_pending(tenant, threads, *, can_act) -> (item, reason)
auto_service.validate_draft(tenant, contact, worker, *, guard, login, ttl_sec) -> reason
auto_service.reply_plan(contact, text, decision, *, is_wecom) -> dict
context_service.snapshot(tenant, goal) -> ReadModel  # 仍由 agent_data_hub 宿主注入
```

`auto_service.tick()` 返回动作列表，由宿主（Qt 线程或 headless runner）决定如何执行——这是 UI 与业务解耦的关键，**同一内核可跑在 GUI、CLI、HTTP、队列四种入口**。

### 3.3 端口与适配器（可插拔通道）

新增官方通道（飞书/钉钉）只需实现 `ChannelAdapter` 协议并注册，不改任何业务代码：

```
ChannelAdapter: describe() / sync_messages(cursor) / send_text(to, kfid, text) / enabled()
```

`wecom_kf` 是第一个适配器；微信个人号**不实现该协议**（仅草拟，走 `draft()` 端口，红线不变）。

### 3.4 独立入口（P4 已落地）

```
im_standalone.py   # 薄壳 ≤80 行：装配 core/im_services + 选择宿主
  ├─ --host=qt      → IMWorkbenchPage（生态内 / 独立窗口共用同一内核）
  ├─ --host=headless → core/im_services 直接驱动（服务端/自动化）
  └─ --host=http    → 未来 REST/WebSocket（多端）
```

同一套 L2/L3/L4 代码，三种宿主；生态内嵌入只是 `--host=qt` 的一个装配方式。

---

## 4. 迁移路径（渐进，不推倒）

| 阶段 | 内容 | 验收 | 状态 |
|---|---|---|---|
| P0 | 补齐 `core/im_message_store.py`（仓储真源 + 幂等 + 状态机） | `verify_im_message_store_1207.py` | ✅ 本轮 |
| P1 | 新增 `core/im_services/`（session/send/auto/context/ports） | `verify_im_services_1207.py` | ✅ 本轮 |
| P2 | UI 的 `load_threads/save_threads` 委托仓储；`data_source.DOMAINS.authority` 修正 | 现有 11 套 IM 专项全绿 | ✅ 本轮 |
| P3 | send/auto 编排下沉到服务层，UI 只渲染；审计迁 AuditSink | 闸门断言不减、专项全绿 | ✅ 本轮 |
| P4 | 独立入口 `im_standalone.py` + 三宿主 + 通道适配器注册机制 | 三宿主 smoke + 架构专项 | ✅ 本轮 |

**每阶段约束**：闸门一步不放宽（急停/在场/风险分级/预算/令牌/租户隔离/明示代发/失败补偿/微信仅草拟）；现有测试断言不许删，只许随结构迁移更新指向。

---

## 5. 与现有文档的关系

- 本文是 IM 子系统的**实现架构**，服从 `ARCH-REVIEW-20261207.md` 全局目标与六规则。
- 功能范围见 `IM-AUTOMATION-FEATURE-PLAN-20261206.md`（v2）与 `IM-PAIN-POINTS-DIFFERENTIATION-PLAN-20261207.md`（v3）。
- 实时数据约束见 `AGENT-REALTIME-DATA-LAYER-20261207.md`（只读快照、逐次授权）。
- 外部 Agent 契约见 `JKGJ-智办-AGENT-DIALOG-CONTRACT.md`。

---

## 6. 已登记的架构债（本轮不解决但明确）

1. `im_workbench_page.py` 从 `ui.board_settings_panels` 读配置 → 应由配置端口注入（仍未做）。
2. ✅ 已解决：`data_source.py` / `board_executor.py` / IM 页的 `sys.path.insert(private-core)` 已下沉到 `core/host_bootstrap.py`，由 main/standalone/headless 宿主在启动期调用一次。
3. ✅ 已解决：`auto_reply_log.jsonl` / `outbound.jsonl` 经 `core/im_services/audit.py` 的 `AuditSink` 端口写入，UI 不再直接 open。
4. `im_file_library` 只索引附件与前 500 字 → 会话正文全文检索待补。
5. 事件总线常驻/跨设备同步未做 → 独立多端形态的前置条件。

---

## 7. P3/P4 完成记录（2026-12-07）

- **P3 编排下沉**：`send_service.send_local_gated()` 收敛预算原子占用、登录授权、人确认、一次性令牌、租户切换取消、闸门执行、附件提交、失败补偿；`send_external_gated()` 收敛企微官方外发同链。`auto_service.validate_draft()` 一次校验急停/在场/登录/租户/TTL，`reply_plan()` 决定本地/外发/待确认，`build_message()` 构造消息结构。UI 保留方法签名但只采集输入、渲染结果。
- **审计端口**：`core/im_services/audit.py` 按 workspace 构造 `JsonlAuditSink`；Qt 宿主可换 `CallableAuditSink`。审计失败如实返回，不伪造成功、不阻断已过闸门的发送。
- **P4 三宿主**：`im_standalone.py`（≤80 行）→ `--host=qt|headless|http`；统一经 `core/im_host.build_context()` 装配。headless 只读预演（`sent=False`），http 只读（`/describe`、`/threads`，POST 一律 405），不暴露凭证/token/uid。
- **通道注册**：`core/im_services/registry.py` 注册 `WecomKFAdapter`；飞书/钉钉官方通道只需实现 `ChannelAdapter` 再 `register()`，不改编排与闸门。微信个人号不注册、不实现该协议（仅草拟红线不变）。
- **路径下沉**：`core/host_bootstrap.py` 是唯一注入私域路径的地方；`main.py`、`run_headless.py`、`im_standalone.py` 在启动期调用。领域层/服务层不再自改 `sys.path`，模块不可用时保持 fail-closed。
- 🔴 **闸门未放宽**：急停、在场、风险分级、预算、令牌、登录、租户、明示代发、失败补偿、微信仅草拟、离开即停全部保留；源码断言随真源迁移且不减数量。验证：`verify_im_architecture_1207.py` 54/54，其余 12 套 IM 专项与 `regression.py` 全绿。
