# 统一工具契约 + 项目级目标对象 · 接口设计（1.0.15 并入稿）

> 日期：2026-12-11 ｜ 状态：**DESIGN / 待实现** ｜ 目标版本：**1.0.15**（`installer/version.json` = 单一事实源，policy=patch-only）
> 上位决策：`private-docs/DECISION-20261211-战略主线变更_网络营销长期代理.md`（用户 14:58 书面拍板：网络营销长期代理；项目级长期目标对象列为 M1 首要缺口）
> 本文性质：**接口契约 spec**——把"永久性大脑 + 永久性总指挥 + 工具生态"落成可对接口、可执行、可回归的字段与调用链。代码落地属后续变更，按项目门禁逐条提交并纳管；本文不声称代码已实现。

---

## 0. 一页结论

| 问题 | 结论 |
|---|---|
| 工具以什么身份进系统 | 以**能力（capability）**身份注册进 `core/web_agent_capabilities.CAPABILITIES`，不新造第二套注册表 |
| 大脑与工具之间传什么 | 三种有 schema 的消息：**任务单 ToolEnvelope** / **事实卡 FactCard** / **回执 ToolReceipt** |
| 长期目标存在哪 | 新增 `core/project_goal.py`，落 `user_data_root()/project_goals/<scope>/`，租户隔离，与 `agent_memory` 同款读-改-写加锁 + 原子替换 |
| 谁持有派发权 | 仍是 `cross_agent_dispatch.build_plan` 唯一派发真源 + `RuntimeFabric` 统一编组，**不新造规则** |
| 大脑上下文会不会被原始信息撑爆 | 不会：工具只回传 **FactCard（候选事实卡）**，原始网页/模型全文不进 prompt，只留 hash 与来源 |
| 数据从哪来（省成本核心） | 智办**不生产数据、不让自己的 LLM 找数据**：浏览器代理真人式读外部公开页面（抖音个人中心、豆包营销热点等），只回传页面可见内容的 FactCard |
| 方案从哪来 | 采集数据 + 热点 + 用户画像 → 脱敏出域给豆包 / DeepSeek 等免费模型出草稿 → 智办事实核查 + 记忆适配再加工 → 最优解（用户拍板口径 2026-12-11 15:45） |
| 外部 web 模型出域怎么管 | 分级：`public` 白名单自动 / `user_scoped` 必脱敏 + 逐次 confirm；禁并发、禁绕风控、结果只作候选事实 |
| S8 / S10 是否受影响 | 不受影响：新增 = 2 capability（数据获取 + 方案咨询）+ 1 data domain + 1 fabric 源，**只增不删不改**，左侧对话唯一入口不变 |
| Agent 的完整定义（用户拍板 16:01） | **既是大脑也是手脚**：感知（多渠道拿数据）→ 决策（综合判定 + 出方案）→ 执行（落地方案）→ 回执校正闭环。不是只给建议，是把事情做完 |

---

## 1. 设计定位与不变量（违反即回退）

### 1.1 定位

用户拍板口径（2026-12-11）：智办 Agent 是**用户的永久性大脑 + 永久性总指挥**；LLM 只做"理解—拆分—派发—消费回执"，web 模型 / WorkBuddy / DSH / 浏览器 / 微信都是可替换的执行工具。本设计就是给"大脑 ↔ 工具 ↔ 长期目标"三者之间定义可执行的接口。

### 1.2 完整工作流与能力边界（用户拍板 2026-12-11 16:01）

> 用户口径：**"我们 agent 不仅仅是用户的大脑，而且还是用户的手脚；要帮用户通过各种渠道拿到资源数据后，还要拿出可行性方案，并且还要帮用户落地方案的执行。这才是智办应该有的能力和样子。"**
> 本节是产品定义层，优先于下文任何单工具细节；所有能力边界按此推导，方向变更须用户书面拍板。

**三段闭环工作流（贯穿每个长期项目）**

| 阶段 | 智办角色 | 做什么 | 支撑真源（现有，不新造） | 产出 |
|---|---|---|---|---|
| ① 感知 · 拿数据 | **手脚 + 眼** | 通过浏览器/桌面/微信/外部模型页等渠道，真人式获取外部公开数据 + 用户自有数据 | `page_adapter` / `dom_actions`、`site_profiles`、`external_web_research` | FactCard 候选事实卡（来源 + 时间 + 置信度） |
| ② 决策 · 出方案 | **大脑** | 综合分析 + 综合判定：事实卡 + 永久记忆画像 + 热点 → 方案草稿 → 事实核查/记忆适配/红线过滤 → 可行方案 | `agent_data_hub` / `agent_memory`、`RuntimeFabric.assess_value/next_steps`、通道 B `external_model_consult` | 带来源与置信度的可行方案（非最终照搬） |
| ③ 执行 · 落地 | **手脚** | 把方案拆步，经各板块逐步真执行（发布/发送/填写/互动/数据追踪），逐项回读验证 | `cross_agent_dispatch.build_plan`、`Orchestrator`、`board_executor`、各板块宿主 | 真实执行的回执（applied/failed/skipped/redlines） |
| ④ 回执校正 | **大脑** | 消费回执 → 校正下一步 → 迭代，直到项目达成；终态仅 done 回写记忆 | `fabric.ingest_receipt/verify`、`project_goal.update_progress`、checkpoint | 更新的项目进度与 next_steps |

**能力边界（定义"手脚能做什么、在哪里停"）**

| 边界 | 含义 | 依据 |
|---|---|---|
| 手脚可做功，但不等于无闸门 | ③ 执行阶段所有对外/资金/不可逆/发布/敏感动作**逐次 confirm + 人在环路**；低风险只读/草稿/编排静默自动 | 宪法 S4/S9、`CONFIRM_REQUIRED` |
| 大脑只做理解/判定/再加工，不让自有 LLM 找数据 | 数据获取外包给浏览器代理与外部工具；自有 LLM 不承担"翻网页找数据"的 token 成本 | 用户 15:45 口径、§3.7 |
| 方案不照搬 | 免费模型/外部工具的产出始终是候选，必须经事实核查 + 永久记忆适配才成为可执行方案 | §6 出域闸门、INV-7 |
| 只从左侧立项与对话 | 三阶段都由左侧唯一对话框发起与回报；工具板块不接管对话窗口 | S8、INV-1 |
| 能力只增不减 | 三段闭环用到的能力都是对既有板块的编排与新工具追加，不删任何现有能力 | S10、INV-2 |
| 永久性 = 跨天持有 + 回执驱动 | 项目目标对象跨天 persisted，靠回执校正推进，不靠一次性对话 | §4 ProjectGoal、checkpoint |

> 一句话定义：**智办 = 用户的大脑（判定）+ 手脚（取数与执行），用外部资源与工具把长期项目从立项做到达成，全程带闸门、带证据、带记忆。**

### 1.3 不变量（继承 DECISION 第 5 节，逐条不可放宽）

| 编号 | 不变量 | 本设计如何遵守 |
|---|---|---|
| INV-1 | 第 0 号最高法：左侧对话=唯一对话窗口，总指挥=唯一派发口径（S8） | 工具无对话入口；立项与查询只从左侧进；工具不接管对话框 |
| INV-2 | S10 能力只增不减 | 新增条目均为追加；不改、不删、不禁用任何现有 capability / 源 / 域 |
| INV-3 | 对外发送/资金/不可逆/发布/敏感一律 confirm（S4、宪法 `CONFIRM_REQUIRED`） | 数据出域分级闸门，user_scoped 逐次确认；发布类能力保持人在环路 |
| INV-4 | 浏览器模拟真人逐步，禁接口/私有 API/全量/并发（S2/S3、WEB-CAPABILITIES-MATRIX 第 8 节） | web 工具走 `page_adapter` 观察层，串行、限速、禁批量 |
| INV-5 | 不绕验证码/风控、不伪造 UA/IP/指纹 | 工具契约硬编码 `bypass_captcha=false`，出域前 egress guard 拦截 |
| INV-6 | 租户硬隔离、未登录 fail-closed（S1） | 所有对象带 `tenant=jkgj:<uid>`；存储按 `scope_from_tenant(canonical_tenant())` 分目录 |
| INV-7 | 回执必须有真实证据，缺证据不算完成（S5、`fabric.verify`） | FactCard/Receipt 带 `evidence` 位，无证据进不了终态 |
| INV-8 | 发布事实源 `installer/version.json`；tag 只增不改；门禁不放宽 | 本文不 bump 版本，只作为 1.0.15 内容资产登记 |
| INV-9 | 拿不到如实标缺失，禁止编造（READ-FIRST 三硬边界） | 所有消息含 `status/granularity`，失败写 `failed/missing`，不填猜测值 |

---

## 2. 真源盘点（复用，不新造）

下表每一条都已在源码中核对（2026-12-11）。**所有对接必须指向这些真实符号**；文档实现时若发现签名不符，以代码为准并回修本文，不得臆造接口。

| 能力 | 真源文件 | 真实符号 / 契约 | 本设计用途 |
|---|---|---|---|
| 宪法与红线 | `core/agent_constitution.py` | `supreme_law()` / `metadata(category)` / `forbidden_reasons(text)` / `needs_confirmation(text, category)` / `is_autonomous(text)`；`VERSION=agent-constitution-1.2-20261210` | confirm 与红线判据唯一来源；出域闸门复用 `needs_confirmation` |
| 能力注册表 | `core/web_agent_capabilities.py` | `CAPABILITIES: dict`（当前 30 条）、`RISK_READ/WRITE/EXTERNAL/FUND/IRREVERSIBLE`、`get()` / `hosts_for()` / `requires_confirm(cap, params)` / `match_intents()`；条目字段全集 `label/hosts/risk/confirm/need_human/require_preview/adapter_op/evidence/note`（非每条全有） | **工具注册位**：新增 2 条 capability |
| 唯一派发真源 | `core/cross_agent_dispatch.py` | `build_plan(intent, url, tenant, agent_kind, target_agent, template_id)` → plan dict（`version/intent/template/level/actor/steps/handoffs/hosts/routing/compliance`）；step 字段 `seq/capability/host/risk/confirm/need_human/adapter_op/evidence/params` | 长期目标的规划步由它生成，不另造 |
| 运行时编组 | `core/commander_runtime_fabric.py` | `RuntimeFabric`：`register_source(name, reader, kind, scope, required, stale_after_s)` → bool；`snapshot()` / `ingest(kind, source, payload, tenant, scope, confidence, evidence)` / `ingest_receipt(step, result)` / `plan()` / `dispatch_step(step, executor, step_no)` / `verify(plan, receipts)` / `next_steps()` / `assess_value()`；`KINDS`（含 decision/receipt/execution）、`MAX_SOURCES=24` | 统一态势与回执入口；`dispatch_step` 注入 executor，fabric 不自执行 |
| 编排器与断点 | `core/task_orchestrator.py` | `build_blueprint/normalize_blueprint/validate_blueprint`；`Orchestrator`：`from_checkpoint()` / `next_step()` / `record_success(step_id, result, screenshot)` / `record_failure(step_id, error, need_human)` / `report()` / `save()`；checkpoint `checkpoint_path/load_checkpoint/latest_checkpoint` | 单任务断点；ProjectGoal 在其之上做跨天持有 |
| 站点记忆（持久层范式） | `core/agent_memory.py` | `user_data_root()/agent_memory/<scope>/memory.json`；`record_success/record_publish/record_from_history`；租户经 `core.data_source.canonical_tenant` + `core.session_profile.scope_from_tenant`；读-改-写加锁 + 原子替换 + 损坏降级 | `project_goal.py` 的存储范式照此实现 |
| 只读数据快照 | `core/agent_data_hub.py` | `DOMAIN_GROUPS`（含 `site_memory` / `project`）、`build(tenant_id, scene, query, contact)` → `{domains, sources, degraded, sections, text, freshness}`；`prompt_block()` | **数据域注册位**：新增 `project_goal` 域；只注入有界摘要 |
| 浏览器观察层 | `core/page_adapter.py` / `core/dom_actions.py` | `page_adapter.call(page, op, **params)` / `snapshot()` / `extract_all()`；`dom_actions` 全部动作经此 | 工具执行的唯一观察层 |
| 站点画像 | `core/site_profiles.py` | `profile_for(url)` → `domain/kind/operation_domains/write_confirm_required/human_gate_hints/settle_hint_ms` | 站点白名单 + 真人节奏（settle_hint_ms） |
| 写操作闸门 | `core/board_executor.py` | `execute(board, tenant_id, target, text, operator)` / `issue_token()` / `_fingerprint()` / `_stopped()` / `_audit()` | 所有写动作的最终闸门，工具不绕过 |
| 数据根 | `core/user_data.py` | `user_data_root()`；源码态 `ROOT/data`，打包态独立目录 | 目标对象落盘根，禁写死 `ROOT/data` |
| 版本与纳管 | `installer/version.json`、`tools/align_guard/change_ledger.py` | 版本单一事实源；`record/guard/brief/status`；`vX.Y.Z.json` 的 `change_files[]` | 本文作为 1.0.15 内容资产登记 |

---

## 3. 统一工具契约（Tool Contract）

### 3.1 三层消息模型

```
大脑（总指挥）
   │  ① ToolEnvelope 任务单（派发）
   ▼
工具（web 模型 / WorkBuddy / DSH / 浏览器 / 微信）
   │  ② FactCard 事实卡（候选结论，压缩后）+ ③ ToolReceipt 回执（做了什么/证据/下一步）
   ▼
大脑消费事实卡 → fabric.next_steps 校正 → 下一张任务单
```

- **ToolEnvelope**：大脑→工具，携带"做什么 + 边界 + 要什么证据"。
- **FactCard**：工具→大脑，只回传**候选事实**，原始网页/模型全文不进 prompt。
- **ToolReceipt**：工具→编排器，记录 applied/failed/skipped/redlines + 证据，供 `fabric.ingest_receipt` 与 `orchestrator.record_success` 消费。

三者共同约束：**每个对象都带 `tenant` + `schema` + `at`**；缺一即拒收。

### 3.2 ToolEnvelope（任务单）schema

| 字段 | 类型 | 必填 | 约束 | 来源/说明 |
|---|---|---|---|---|
| `schema` | str | 是 | 固定 `"ooa.tool_envelope/1"` | 版本化，破坏性变更升 `/2` |
| `envelope_id` | str | 是 | uuid4 hex | 幂等键，回执与事实卡回指 |
| `goal_id` | str | 否 | `jkgj:<uid>:<uuid>` 或空 | 空 = 一次性任务，非长期项目 |
| `task_id` | str | 是 | orchestrator task_id | 关联 checkpoint |
| `step_seq` | int | 是 | ≥1 | 对齐 plan step 的 `seq` |
| `tenant` | str | 是 | `jkgj:<uid>` | 未登录/空 → fail-closed 拒发 |
| `capability` | str | 是 | 必须存在于 `CAPABILITIES` | 不存在即拒发（不新造能力） |
| `host` | str | 是 | `browser/desktop/wechat/internal` | 取 `caps.hosts_for()`[0] |
| `risk/confirm/need_human` | 由能力表派生 | 是 | 不得本地放宽 | `caps.get()` + `needs_confirmation()` |
| `adapter_op` | str | 是 | 能力表 `adapter_op` | 工具执行时传 `page_adapter.call` |
| `intent` | str | 是 | ≤500 字符 | 原始用户意图摘要 |
| `input` | object | 是 | 见下 | 能力参数 + 出域控制 |
| `evidence_required` | list[str] | 是 | 能力表 `evidence` | 缺任一证据 → 回执 `evidence=false` |
| `issued_at` | float | 是 | unix 秒 | 用于超时判定 |

`input` 子结构：

| 字段 | 类型 | 约束 | 说明 |
|---|---|---|---|
| `query` | str | ≤1000 字符 | 交给工具的检索/查询词 |
| `egress_class` | enum | `public` / `user_scoped` | 决定出域闸门强度 |
| `site_allowlist` | list[str] | 非空（当 capability=web 研究） | 站点画像白名单 |
| `redaction` | enum | `on`（默认，不可关为 off 除非 public） | 出域脱敏开关 |
| `max_rounds` | int | 1–3 | 真人式最多轮次，防无人值守 |
| `deadline_ms` | int | ≤30000 | 超时如实标 failed |

### 3.3 FactCard（事实卡）schema

| 字段 | 类型 | 约束 | 说明 |
|---|---|---|---|
| `schema` | str | `"ooa.fact_card/1"` | |
| `card_id` | str | uuid4 hex | |
| `envelope_id` | str | 回指任务单 | |
| `goal_id` | str | 可空 | |
| `tenant` | str | `jkgj:<uid>` | 租户隔离 |
| `claim` | str | ≤500 字符 | 压缩后的一句话结论 |
| `sources` | list[object] | 1–3 条 | `{site, url, model_tag, collected_at}` |
| `corroboration` | int | 0–3 | 独立来源数；≥2 才允许升为 `corroborated` |
| `confidence` | float | 0–1 | 双源一致才 >0.6；单源 ≤0.6 |
| `status` | enum | `candidate/corroborated/rejected` | 默认 candidate |
| `evidence` | bool | 有可核来源才 true | 无证据不得进终态 |
| `pii_scrubbed` | bool | 出域工具必须 true | 未脱敏不得回传 |
| `raw_hash` | str | sha256 | 原文只留 hash，**原文不进 prompt** |

> 关键纪律（对齐 fabric 设计纪律"不把候选事实写成已确认事实"）：FactCard 进上下文时一律标注"外部候选事实·未核实"，`confidence<0.6` 或 `status=candidate` 的卡不得作为决策唯一依据。

### 3.4 ToolReceipt（回执）schema

与 `fabric.ingest_receipt(step, result)` 的 payload（`seq/capability/host/ok/message/evidence`）和 `orchestrator.record_success(step_id, result, screenshot)` 双向兼容：

| 字段 | 类型 | 约束 | 对接 |
|---|---|---|---|
| `schema` | str | `"ooa.tool_receipt/1"` | |
| `envelope_id/task_id/step_seq` | — | 回指 | 索引 |
| `tenant` | str | `jkgj:<uid>` | fabric 跨租户拒收 |
| `ok` | bool | 由真实结果定 | → `payload.ok` |
| `applied/failed/skipped/redlines` | list[str] | 可空数组，**不得虚报** | 回执四态如实 |
| `fact_card_ids` | list[str] | 可空 | 关联事实卡 |
| `evidence` | object | 有真实证据才非空 | → `payload.evidence`；`has_evidence` 判据 |
| `message` | str | ≤300 字符 | → `payload.message` |
| `next_hint` | str | ≤200 字符 | 供 `fabric.next_steps` 消费的下一步建议 |
| `at` | float | unix 秒 | 新鲜度 |

### 3.5 能力注册位（web_agent_capabilities.py，追加一条）

```json
{
  "schema": "ooa.capability/1",
  "id": "external_web_research",
  "label": "外部公开信息检索",
  "hosts": ["browser"],
  "risk": "read",
  "confirm": "conditional",
  "adapter_op": "research_query",
  "evidence": ["sources", "answer", "collected_at", "pii_scrubbed"],
  "note": "真人逐步访问站点白名单内的公开大模型页面；只回传压缩事实卡；禁并发/禁接口/禁绕风控；user_scoped 出域必先脱敏并 confirm。"
}
```

- `confirm="conditional"`：与现有 `requires_confirm(cap, params)` 语义一致——`egress_class=user_scoped` 或命中 `needs_confirmation` 才确认；纯 `public` 低风险静默（S9 最少打扰）。
- **只追加**：`CAPABILITIES` 现有条目一字不改；能力 ID 总数只增不减（S10）。
- `adapter_op="research_query"` 由 `core/page_adapter.py` 新增只读 op：内部复用 `navigate → fill → click → wait → extract_all`，不新增网络出口。

**通道 B 追加第二条**（同样只追加，不改现有条目）：

```json
{
  "schema": "ooa.capability/1",
  "id": "external_model_consult",
  "label": "外部模型方案咨询",
  "hosts": ["browser"],
  "risk": "external",
  "confirm": "conditional",
  "need_human": false,
  "adapter_op": "model_consult",
  "evidence": ["prompt_hash", "model_tag", "answer", "collected_at", "pii_scrubbed"],
  "note": "把脱敏后的项目数据+热点+用户画像喂给白名单免费大模型取方案草稿；出域前必 confirm；返回仅候选，须经事实核查+记忆适配再加工，不得直发客户或自动发布。"
}
```

- 与 `external_web_research` 的区别：后者取**事实数据**（read），前者取**方案草稿**（external）；两者都只是工具，产出都是候选，都不绕出域闸门。
- `risk="external"` 与现有 `login_handoff`/`export_table` 同级，保持风险分级语义一致。

### 3.6 消息状态机

```
ToolEnvelope:   drafted → issued → dispatched → running → (done | failed | timeout | cancelled)
FactCard:       candidate → corroborated → accepted   /  candidate → rejected
ToolReceipt:    pending → received → verified(有证据) / received → unverified(无证据)
ProjectGoal:    draft → active ⇄ paused → completed / cancelled   （终态不可逆，只增不改）
```

### 3.7 双通道外包：数据获取 + 方案生成（用户拍板 2026-12-11 15:45）

> 用户口径：**不生产数据、不让自己的 LLM 找数据**；所有数据经浏览器代理从外部公开页面获取；智办只做综合分析、综合判定、把所有数据纳入项目可用，并把外部免费模型的方案再加工后结合用户永久记忆给最优解。

**通道 A · 数据获取（Data Acquisition）**
```
外部公开页面 → 浏览器代理真人式只读 → FactCard（事实卡） → 智办项目可用数据池
例：抖音个人中心（已发视频的播放/互动数据追踪）、豆包营销热点页、公开榜单/资讯
```
- 能力：`external_web_research`（§3.5），host=browser，走 `page_adapter` 观察层。
- 只读：只取页面可见数据；发布/评论/私信等写动作**不在本通道**，仍走各板块 confirm 闸门。
- 抖音"个人中心发布后的效果/数据追踪"属于**只读查看**，可采；**"发布视频"本身不在本通道**——属宪法 `对外发布` 红线，必须人在环路 + 用户内容 + 逐次 confirm。

**通道 B · 方案生成（Solution Synthesis）**
```
（通道 A 的 FactCard + 热点 + 用户永久记忆画像）→ 脱敏/确认 → 免费大模型 → 方案草稿 → 智办再加工 → 最优解
例：把"近期热点 + 账号数据 + 用户语气/偏好"喂给豆包/DeepSeek，取其方案，再加工成人适配解
```
- 能力：新增 `external_model_consult`（host=browser，risk=external，confirm=conditional，adapter_op=model_consult）。
- **出域必过闸**：含用户数据的输入必须 `redaction=on` 且逐次 confirm（S1/S4 + §6 出域闸门）；免费模型返回只作 `candidate` 草稿，**不得直接对外发布或发给客户**。
- **再加工是智办不可替代的价值**：事实核查（外部方案里的数字/事实回查 FactCard）、记忆适配（套用户永久画像/语气/红线）、去重与合并、给最优解——这一步才是"永久性大脑"的产出。

**两通道的约束共识**：外部模型/页面是**可替换工具**——豆包不可用就退 DeepSeek，页面改版就退其他源；智办不绑死任何一家。结果一律带 `sources[].url` + `collected_at` + `confidence`，可追溯、可复现、过期不冒充当前。

---

## 4. 项目级目标对象（ProjectGoal）

> 对应 DECISION 第 4/7 节确认的 M1 首要缺口："项目级长期目标对象缺失 → 长期规划无顶层实体承载"。

### 4.1 schema

| 字段组 | 字段 | 类型 | 约束 |
|---|---|---|---|
| 身份 | `schema` | str | `"ooa.project_goal/1"` |
| | `goal_id` | str | `jkgj:<uid>:<uuid>` |
| | `tenant` | str | `jkgj:<uid>`，未登录 fail-closed |
| 立项 | `title` | str | ≤120 |
| | `statement` | str | 用户立项原话，≤1000 |
| | `vertical` | str | 默认 `network_marketing` |
| 范围 | `platforms` | list[str] | 目标平台 code 列表 |
| | `cycle` | object | `{start, end, cadence}`，cadence 如 `weekly` |
| | `kpi` | list[object] | `{name, target, unit, current}` |
| | `budget` | object | `{cap, currency:"CNY", spent}`；spent>cap 需 confirm |
| 红线 | `redlines` | list[str] | 禁做清单，初始化含"禁全自动发布" |
| | `human_in_loop` | bool | 默认 true，不可设为 false 而不触发书面变更 |
| 状态 | `state` | enum | `draft/active/paused/completed/cancelled` |
| | `phase` | enum | `planning/executing/reviewing` |
| 规划 | `plan_ref` | object | `{template, plan_fingerprint}`，指纹用 `planner_fingerprint` 同款算法 |
| | `milestones` | list[object] | `{id, due, done_when, status}` |
| 进度 | `progress` | object | `{tasks_total, tasks_done, last_receipt_at}` |
| | `next_steps` | list[object] | 来自 `fabric.next_steps()` 的 3 条确定性建议 |
| | `checkpoint_refs` | list[str] | 关联 orchestrator checkpoint（跨天续做） |
| 记忆 | `memory_refs` | list[str] | 关联 `site_memory` 键；**仅 done 回写** |
| 审计 | `created_at/updated_at/version` | float/float/int | version 递增，防并发覆盖 |

### 4.2 生命周期与写纪律

| 迁移 | 触发 | 写入纪律 |
|---|---|---|
| 无→`draft` | 用户左侧一句话立项 | 写目标定义；不动记忆 |
| `draft`→`active` | 用户确认 KPI/预算/红线 | 生成 `plan_ref` |
| `active`→`paused` | 用户暂停 / 急停 | 保留 progress，不丢 checkpoint |
| `paused`→`active` | 用户显式恢复 | `from_checkpoint` 续做，不重跑已完成步 |
| `active`→`completed` | `fabric.verify(ok=true)` + 用户验收 | **仅此时回写 memory_refs / 成果沉淀** |
| `active`→`cancelled` | 用户取消 | 终态，保留审计，不删文件 |

> 终态 `completed/cancelled` 只增不改（对齐 tag 纪律）；需要复活就新建 goal_id，不回写历史。

### 4.3 存储与隔离（新增 `core/project_goal.py`）

```
user_data_root()
  └─ project_goals/
       └─ <scope>/                      # scope = scope_from_tenant(canonical_tenant(tenant))
            ├─ index.json               # goal_id 列表 + updated_at
            └─ <goal_id>.json           # 单个 ProjectGoal
```

实现约束（照 `core/agent_memory.py`）：
1. `tenant` 经 `canonical_tenant()` 归一，再 `scope_from_tenant()` 生成目录名；路径穿越/碰撞挡住。
2. 读-改-写整体加锁，原子替换落盘；损坏文件降级为空索引，**绝不阻断主任务**。
3. 无 tenant（未登录）→ 拒绝读写，不回退 `local/__default__`。
4. 提供纯函数 API（供上层调用，不碰 UI/网络）：`create/load/save/update_progress/brief_for_task/describe`。

### 4.4 数据域注册位（agent_data_hub.py，追加）

```python
DOMAIN_GROUPS = {
    ...,
    "project_goal": ("project_goal",),   # 追加，不改现有域
}
```

- `build()` 追加只读分支：命中 `project_goal` 域 → 调 `core.project_goal.brief_for_task(tenant_id, query)` 返回**有界摘要**（活跃目标标题 / 当前 phase / 3 条 next_steps / KPI 进度），写入 `sections["project_goal"]`，`sources["project_goal"]="core.project_goal"`。
- 注入文本标注"长期目标（用户拍板口径）——历史站点记忆不得覆盖用户明确目标"，与 site_memory 的文案纪律一致。
- 读不到 → 写 `degraded`，不把"未取到"说成"用户没有目标"。
- **只增不改**：现有域行为与字段零变化。

### 4.5 态势源注册位（fabric，追加）

- 在 `build_default_fabric()` 追加：`fabric.register_source("L4_project_goal", reader, kind="decision", scope="goal", required=False)`。
- `reader` 只读 `project_goal.brief_for_task(tenant_id, query)` 的摘要，**不写业务数据**（fabric 注册纪律）；注意 `project_goal` 模块尚未实现，注册前需先落地该模块，否则 reader 抛异常由 `snapshot()` 的 try 捕获并标 missing。
- 用 `L4_` 前缀，让既有 `assess_value()` / `next_steps()` 的 `_raw("L4_")` 能读到目标态。
- **容量检查**：`MAX_SOURCES=24`；注册前查余量，`register_source` 返回 False 时记 degraded，不静默丢弃。

---

## 5. 执行链（完整时序，12 步）

这是 §1.2 三段闭环（感知→决策→执行→回执）的完整展开，覆盖"立项一个网络营销长期项目 → 多渠道取数 → 出方案 → 逐步落地执行 → 回执校正 → 达成/跨天续做"，而非单次检索。每步标注真实函数，禁止在实现时替换成自造接口。

**阶段映射**：步骤 1–2 = 立项与确认；步骤 3–4 = 决策/规划；步骤 5–8 = ① 感知取数（含方案草稿取数）；步骤 9–10 = ④ 回执校正；步骤 11 = ③ 执行落地的验收终态（`board_executor` 各板块执行在步骤 6–7 的 executor 内完成，发布/发送走 confirm 闸门）；步骤 12 = 永久性跨天续做。

**③ 执行落地的桥接实现（2026-12-11 做实）**：新增 `core/goal_execution.py::execute_goal` 作为 ProjectGoal → 现有执行编排链的**薄桥接**（不是新编排器、不是新闸门）：
- 拆步委托 `cross_agent_dispatch.build_plan(statement, tenant, template_id)`（唯一派发真源）；
- 执行 + confirm 闸门 + 回读核验原样委托 `commander_orchestrator.execute(plan, task, context, registry, dispatch=...)`——confirm 留痕由 `verify_step` 判 `confirmed_at/confirmed_by`，写动作缺回读判失败，失败即停、不并发、不重试；
- 编排回执回写 `project_goal.update_progress`（tasks_total/done/next_steps）+ 可选 `fabric.ingest_receipt`；失败如实记进度，目标不标完成、终态不改。
- 因此步骤 6 的"调用方注入 executor"= 宿主装配的 registry/dispatch/context，经本桥接传入；S8/S10/闸门判据零改动。回归：新测试 8/8、project_goal 12/12、A3 6/0、fabric 11/0、黄金 25/25。

| # | 阶段 | 调用（真实符号） | 输入→输出 | 闸门 / 纪律 |
|---|---|---|---|---|
| 1 | 立项 | 左侧对话 `_on_unified_submit`（S8 唯一入口）→ `project_goal.create(draft)` | 用户一句话 → goal_id | 租户必须已登录 |
| 2 | 立项确认 | `project_goal.update(...)` → state=active | 用户确认 KPI/预算/红线 | confirm；`human_in_loop` 不可关 |
| 3 | 规划 | `fabric.plan(goal.statement)` → `cross_agent_dispatch.build_plan(...)` | statement → plan.steps | 唯一派发真源，不另造 |
| 4 | 编排 | `needs_orchestration(...)` → `build_blueprint` / `validate_blueprint` → `Orchestrator` | plan → blueprint + checkpoint | 多 host 才编排，单步不升级 |
| 5 | 出域判定 | `ToolEnvelope` 生成：`egress_class` 判定 + `agent_constitution.needs_confirmation(...)` | 查询词 → 脱敏/确认策略 | public 白名单自动；user_scoped 脱敏+confirm |
| 6 | 派发 | `fabric.dispatch_step(step, executor, step_no)` | step → executor 调用 | executor 由调用方注入，fabric 不自执行 |
| 7 | 执行 | `page_adapter.call(page, op, **params)`（经 `dom_actions`）+ `site_profiles.profile_for(url)` 的 `settle_hint_ms` 限速 | adapter_op → 页面结果 | 串行、真人节奏、禁并发/接口/全量；通道 A=`research_query`，通道 B=`model_consult` |
| 8 | 事实抽取 | 观察结果 → 组装 `FactCard`（sources/corroboration/confidence/raw_hash） | 页面结果 → 候选事实卡 | 双源一致才 >0.6；原文只留 hash |
| 9 | 回执 | `fabric.ingest_receipt(step, receipt)` + `orchestrator.record_success/failure(...)` | Receipt → RuntimeEvent | 无 evidence → `evidence=false` |
| 10 | 校正 | `fabric.next_steps(snapshot())` + `assess_value()` → `project_goal.update_progress(...)` | 事件 → 3 条建议 + 进度 | 确定性建议，不 LLM 编造 |
| 11 | 终态 | `fabric.verify(plan, receipts)` → `orchestrator.report()` → goal `completed` | 核验 → 终态 | 缺证据不算完成；仅 done 回写记忆 |
| 12 | 跨天续做 | `load_checkpoint` / `Orchestrator.from_checkpoint(...)` → 恢复 active goal | checkpoint → 断点 | 不重跑已完成步；paused 不被静默改 running |

---

## 6. web 模型作为工具的合规边界（本文关键）

> 用户诉求是"减少内部检索的 token 消耗"。省钱成立的前提是**结果可信 + 数据不出事 + 不踩风控**。以下为硬约束，写进能力条目 `note` 与 egress guard，不得绕过。

| 风险 | 闸门 | 实现锚点 |
|---|---|---|
| 用户数据出域 | 分级：`public`（通用公开问题）白名单自动；`user_scoped`（含用户/客户/内部数据）必先脱敏 + 逐次 confirm；未登录禁发 | `ToolEnvelope.input.egress_class` + `needs_confirmation` |
| PII/凭据外泄 | 出域前强制 `redaction=on`；命中 `agent_data_hub._TOKEN_RE` 类模式即替换为占位；`pii_scrubbed=false` 的 FactCard 拒收 | egress guard + `FactCard.pii_scrubbed` |
| 站点/ToS 风险 | 只走 `site_allowlist` ∩ `site_profiles` 已登记站点；新站点需人工确认加入白名单 | `profile_for(url)` |
| 风控/反爬 | 禁 UA/IP/指纹伪装、禁验证码识别、禁全量抓取、禁并发；串行 + `settle_hint_ms` 限速；命中登录墙/验证码 → 停下报人工 | WEB-CAPABILITIES-MATRIX 红线 + `human_takeover` |
| 结果幻觉 | 只作候选事实；单源 ≤0.6；关键结论双源交叉；`candidate` 不得作唯一决策依据 | `FactCard.status/confidence/corroboration` |
| 答案不可复现 | `sources[].url` + `collected_at` + `raw_hash` 留痕；过期事实不冒充当前 | `FactCard.sources` + fabric 新鲜度 |
| 服务不可用 | 页面改版/拦截 → `failed/missing` 如实上报，自动降级回主 LLM 或人工，不阻塞主流程 | `ToolReceipt` 四态 + fail-closed |
| 免费模型出域（通道 B） | 含用户画像/数据/客户线索的输入必脱敏 + 逐次 confirm；未确认不出域；免费模型只作草稿，输出不直发客户 | `external_model_consult` 的 `confirm=conditional` + `needs_confirmation` + `pii_scrubbed` |
| 外部方案当真（幻觉/夹带） | 方案草稿必经事实核查（数字回查 FactCard）+ 记忆适配 + 红线过滤，才给最优解；`candidate` 不作最终结论 | §3.7 再加工环节 |
| 抖音"发布视频"被误采为只读 | 通道 A 只采页面可见数据；发布/评论/私信等写动作一律不在数据通道，走宪法 `对外发布`/`对外发送` 红线 + 人在环路 | `external_web_research` host=browser risk=read + 宪法 `CONFIRM_REQUIRED` |

---

## 7. 兼容性分析（S8 / S10 / 零破坏）

| 变更点 | 类型 | 对现有调用影响 |
|---|---|---|
| `CAPABILITIES` 新增 `external_web_research` + `external_model_consult` | 追加 | 无：现有能力表遍历/计数只增；`match_intents` 未命中时不触发 |
| `DOMAIN_GROUPS` 新增 `project_goal` | 追加 | 无：`build()` 新分支仅在显式选中该域时执行；默认域列表变化需评估——**实现注意**：`DEFAULT_DOMAINS = tuple(DOMAIN_GROUPS)`，追加会被默认纳入，需在 `build()` 中对新域做"无数据即 degraded 且不加文本"的零噪声处理 |
| `build_default_fabric` 新增 L4 源 | 追加 | 无新增输入口、不抓屏、不抢前台；仅读摘要 |
| 新增 `core/project_goal.py` | 新文件 | 无：独立模块，不改现有模块行为 |
| 新增消息 schema | 新文件 | 无：现有 plan/step/receipt 字段不变，新 schema 与之双向兼容 |

> **S10 结论**：能力 ID 集合为原集合的子集关系（原 ⊆ 新），无删减；左侧对话全能力不变。任何实现若删除/禁用现有能力，按 S10 视为事故，不得合入。

---

## 8. 回归与验收标准（DoD）

对齐项目既有的五条 DoD（真机 + 日志 + 安装包 + 回归 + 文档）：

| 类别 | 验收项 | 通过标准 |
|---|---|---|
| 静态 | `py_compile` 所有新增/修改模块 | 全通过 |
| 单元 | schema 校验：三消息必填字段、类型、枚举 | 非法对象 100% 拒收 |
| 单元 | 状态机：非法迁移（如 cancelled→active）被拒 | 拒绝且记审计 |
| 单元 | 租户隔离：跨 tenant 的 goal / receipt 读写 | 全部拒收，无串号 |
| 单元 | 出域分级：user_scoped 未 confirm 不发；PII 未脱敏 FactCard 拒收 | 100% 拦截 |
| 单元 | fail-closed：无 evidence 的回执 → `verify(ok=false)`；拿不到数据写 missing | 不谎报完成 |
| 单元 | 双源置信度：单源 ≤0.6，双源可 >0.6 | 符合阈值 |
| 单元 | 容量与降级：`MAX_SOURCES` 满 / 存储损坏 | degraded 不崩、不阻断 |
| 兼容 | 现有回归 | `test_commander_runtime_fabric_1210.py` 6/6；黄金回归 25/25；根基门禁不低于当前基线；能力回归只增不减 |
| 门禁 | 纳管 | `change_ledger guard` 通过；`version_guard check-version` 通过；禁 `--no-verify` |
| 真机 | web 工具串行真人检索、出域确认弹窗、跨天续做 | **待真机目视，当前未验证——如实登记，不伪造通过** |

> 任何一条不达标即增量守卫 FAIL，不得并入发布；新增测试写入独立测试文件，不改黄金回归判据。

---

## 9. 缺陷自检清单（发布前逐条打勾）

- [x] 所有对接符号均在源码中核对存在，无臆造函数名
- [x] 派发仍走 `cross_agent_dispatch.build_plan`，无第二套派发规则
- [x] fabric 仍不自执行，`dispatch_step` 由调用方注入 executor
- [x] 租户全链路带 `tenant`，存储按 scope 隔离，未登录 fail-closed
- [x] S8 唯一入口：工具无对话窗口，不改 `_on_unified_submit`
- [x] S10 只增不减：新增 = 2 capability + 1 domain + 1 fabric 源 + 1 新文件
- [x] confirm 不放宽：出域分级闸门复用 `needs_confirmation`
- [x] 回执证据纪律：无 evidence 进不了终态
- [x] 原始信息不进主上下文：FactCard 只留压缩结论 + raw_hash
- [x] web 工具合规：禁并发/接口/全量/绕风控，结果只作候选事实
- [x] 双通道外包：数据获取（read）+ 方案生成（external）分离，都不让自有 LLM 找数据/生产数据
- [x] 通道 B 出域闸门 + 方案再加工 + 抖音"发布"写动作不混入只读采集，均已设红线
- [x] 版本事实源未被改动：本文不 bump version.json
- [ ] 真机目视（web 工具 / 出域确认 / 跨天续做）——**未验证，按未落地项登记**
- [x] 代码落地第一梯队与回归：`project_goal` / `external_web_research` 注册 / `goal_execution` 桥接 / 通道 A `web_research` 取数编排与执行链接线（12/12 + 8/8 + 18/18，黄金 25/25）
- [x] 通道 B 外部模型咨询 + 目标域注入 + 目标态势源已落地并回归（13/13 + 8/8 + 13/0）

---

## 10. 1.0.15 并入检查清单

| 项 | 状态 | 说明 |
|---|---|---|
| 版本文件 `installer/version.json` | 不改 | 保持 1.0.15 / patch-only |
| 本文作为内容资产登记 | 待执行 | `change_ledger record --root H:/ooa` 将其写入 `v1.0.15.json` 的 `change_files[]` |
| `v1.0.15.json` changes[] 提炼 | 待执行 | `change_ledger brief` 供用户核对 |
| 已发布条目 / tag | 不动 | tag 只增不改 |
| 门禁 | 待执行 | `change_ledger guard` + `version_guard check-version`，禁 `--no-verify` |
| 代码落地 | 第一至四梯队已实现待纳管 | `project_goal` / `goal_execution` / 通道 A `web_research` / 通道 B `model_consult` + 两项能力注册 + 执行枢纽接线 + 目标域注入 + fabric 第 8 源；均独立回归通过，尚未 commit，由版本线负责人统一纳管 |

---

## 11. 未落地项 / 风险（如实登记）

1. **已实现**（2026-12-11 第一至四刀）：`core/project_goal.py` 目标对象存储层、`core/goal_execution.py` 执行薄桥接；**通道 A 取数** `core/web_research.py`（白名单 → 真人逐步 → 人控门 → FactCard）；**通道 B 方案咨询** `core/model_consult.py`（provider 白名单 → 出域双保险 → prompt 脱敏 → 真人逐步 → 候选草稿卡，`candidate_only=true`/`publish_allowed=false`）；两项能力注册；两者均在 `core/agent_runtime.dispatch_qt` 统一闸门后接线。**目标域注入**：`agent_data_hub` 追加 `project_goal` 域，有界、零噪声、PII 同源脱敏、读不到写 degraded。**目标态势源**：fabric 追加 `L4_project_goal` 只读源（`source_count` 判据 7→8 如实同步，不提供 L4 建议判定键避免污染）。回归 12/12 + 8/8 + 18/18 + 13/13 + 8/8 + 13/0，黄金 25/25。
2. **架构决策更正**：`research_query` / `model_consult` 都是**多步 Python 编排**，不塞进 `page_adapter` 的 JS 原子 op（那会破坏原子层语义）；复用 `dom_actions`/`page_adapter`/`site_profiles` 既有真源，不新造观察层。白名单判据是已登记域名集合（A：`profile_for(url)["domain"] in PROFILES`；B：`MODEL_PROVIDERS` 官方主域），未登记 fail-closed。通道 B 的执行层闸门不读能力表，故在接线处主动要求逐次 confirm，确认后注入 `egress_confirmed`，模块层独立复核，防直接调用绕过。
3. **仍未实现**：更多外部模型 provider 与站点画像需逐站人工确认后追加；本 spec 原有缺口（两通道、域注入、态势源）均已落地。
4. 真机目视未做：多渠道取数、出域确认体验、编排逐步执行、跨天断点续做，按项目纪律不伪造通过；上述已实现模块仅为离屏逻辑验证。
5. 外部免费模型 web 页面的 ToS 与登录墙/风控因站点而异，白名单需逐站点人工确认；本设计不承诺任何特定站点可用。
6. `DOMAIN_GROUPS` 追加默认域带来的上下文噪声风险已在 §7 标注，实现时必须做零噪声降级。
7. 方向再次变更风险：本文继承 DECISION-20261211 口径；若主线再变，须另立新文件书面拍板，不回写本文。

---

**评审结论**：接口定义完整、对接点真实、红线与保真纪律齐备，可作为实现依据。是否进入代码落地与 1.0.15 纳管，由项目负责人确认后执行。
