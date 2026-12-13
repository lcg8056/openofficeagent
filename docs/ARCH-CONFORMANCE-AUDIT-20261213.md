# 智办"总指挥·多轮闭环"执行架构对照审计（2026-12-13 快照）

> 审计对象：用户提供的目标架构图（立项 → 云端大脑·总指挥 → 多轮闭环〔看界面/真操作/回执验证/四态回执〕→ 回执校正 → 汇总汇报）。
> 审计方式：只读代码 + 现有离屏回归（未点击桌面/微信/浏览器、未联网、未改任何业务文件）。
> 快照时间：2026-12-13 12:20–12:40。**审计期间仓库有并发改动**（`core/commander.py` 12:23:03、`tools/smoke/verify_orchestrator_replan_1213.py` 12:24:31），本文以 12:35 左右读到的版本为准；若与你手上的版本不同，以行号附近的函数名为准。

---

## 0. 一句话结论

**图上 80% 的"零件"都真实存在，但不是一个闭环，而是两层 + 三条并行链；"总指挥多轮闭环"这条脊柱默认只跑一半，另一半（云端大脑 / 外环 / 跨天 / 四态汇报）默认关或未接线。**

- 真做成、默认在跑的：**逐步派发 + 逐步核验 + 有界重试**（`commander_orchestrator.execute`，内层）。
- 有代码但默认关的：**外层多轮闭环**（`multiround_replan`）、**云端大脑**（`private-cloud/brain`）。
- 只有存储、没有推进的：**"立项一次、跨天持有"**（`project_goal` 存得住，唤醒器没人登记、没人触发）。
- 产出但用户看不到的：**四态回执 + 压缩 summary**（只写进任务记录，GUI 零消费）。
- 名不副实的：**"按回执校正"实际是盲重试**；**"回读+指纹"不在 effect_receipt 里**；**自检 17 项里 3 项跑不过**。

---

## 1. 图 → 代码真源 → 默认状态

| 图上的框 | 代码真源 | 默认 | 判定 |
|---|---|---|---|
| 你立项一次：最终目标（可跨天） | `core/project_goal.py:290-376`；GUI `ui/main_window.py:7110-7174` | 存储**开**，推进**无** | ⚠️ 只兑现"存得住" |
| 云端大脑·总指挥 | `private-cloud/brain/engine.py:124-292`、`routes.py:51-104`；客户端 `core/cloud_brain_client.py:158-231` | **关**（`OOA_CLOUD_BRAIN_ENABLED` 未设、`closed_loop.cloud_brain=false`） | ⚠️ 代码在、未挂载、非拆解者 |
| 拆解多轮闭环 | 内层 `core/commander_orchestrator.py:535-641`；外环 `core/multiround_replan.py:145-255`；计划真源 `core/cross_agent_dispatch.py:33-296` | 内层**开**，外环**关**（`config.commander.closed_loop.enabled` 不存在） | ✅/⚠️ |
| 每轮：看界面（视觉+UIA） | 真源 `core/desktop_tool_runtime.py:675/875`、`private-core/desktop_twin/perception.py:871-898`、`core/vision_semantics.py:125-189`；新观察桥 `core/perception_bridge.py` | 看界面**开**（OCR+回读+可选视觉）；`perception_bridge` **零调用** | ⚠️ 视觉受登录/local_only 限制；UIA 只能前台 |
| 每轮：真操作（官方界面） | 唯一出口 `core/desktop_tool_runtime.py:2338`；浏览器 `core/dom_actions.py:144-148` | 开 | ✅ 但旁路 COM 见 §3.9 |
| 每轮：回执验证（回读+指纹） | 动作级 `core/effect_receipt.py:30-237`；任务级 `core/desktop_tool_runtime.py:1081-1137`；编排级 `core/commander_orchestrator.py:242-365` | 开 | ⚠️ 回读真、指纹不在收据里 |
| 每轮：四态回执（保真+压缩） | `core/receipt_contract.py:48-179`；聚合 `core/commander_orchestrator.py:391-419` | 产出开，展示**断** | ⚠️ GUI 零消费 |
| 回执校正回到总指挥 | 内层 `commander_orchestrator.py:599-640`；外环 `multiround_replan.py:110-142` | 内层开（盲重试），外环关 | ❌ 名不副实 |
| 最终任务完成 → 汇报用户 | `commander_orchestrator.py:584-593`、`core/commander.py:610-675`、`ui/commander_page.py:651-683` | 开 | ⚠️ 只报 answer 文本 |

---

## 2. 真实调用链（默认 GUI 路径）

```
左侧一句话 → main_window.py:7683 submit_intent
  → commander_page.py:403 → commander_runner.py:183 → commander.py:337 submit（只建卡）
用户确认/低风险静默 → commander.py:544 confirm（真正执行入口）
  → commander.py:955 _run_adapter → registry.build_adapter(target)
  → 【target=orchestrator】commander_adapters.py:853 OrchestratorAdapter.run
       · 834 build_plan（确定性纯函数）
       · 938 execute(..., replan_fn=lambda **_kw: self._build_plan(...))
       · 932 若 closed_loop_enabled() → multiround_replan.run_closed_loop
  → 【target=desktop/browser/wechat】BoardAdapter → GUI 既有链（DesktopWorker/AgentRunner）
```

关键事实：

- `execute` 默认注入 `replan_fn`（`commander_adapters.py:938-939`），所以"失败继续跑"默认是开的。
- 但注入的 `replan_fn` **完全忽略 receipts/failure**，只是重新调用同一个确定性 `build_plan` → 同一 goal 产出同一 steps（`core/cross_agent_dispatch.py` 纯函数）。**这不是"按回执校正"，是同一计划再点一次。**
- 外层闭环唯一调用点 `commander_adapters.py:931-937`；开关 `config.commander.closed_loop.enabled` 在本仓 `config.json` **整段不存在** → 默认关。
- "立项"只写 `project_goal`（draft→active），**不派发、不登记唤醒计划**。

---

## 3. 关键缺口（按严重度）

### 3.1 P0：内层"回执校正"是盲重试
`core/commander_adapters.py:939` 的 `replan_fn=lambda **_kw: self._build_plan(task, registry)` 丢弃了 `receipts`。图上的"用回执校正下一步"在默认路径上**没有发生**；`core/receipt_feedback.py` 也**没有**被 `commander_orchestrator` / `multiround_replan` 引用（唯二消费方 `autonomous_orchestrator.py:414`、`vertical_execution_loop.py:389` 都是旁路，且 `dispatch_hint` 无工具读取）。

### 3.2 P0：失败回执会永久毒死末尾核验步（结构缺陷）
`_run_round` 把每次尝试的 receipt 都追加进 `context.task_receipts`（`commander_orchestrator.py:504-513`，跨轮不清空）；`CommanderAdapter._dispatch` 的内部步骤证据取 `verified = all(receipt.ok)`（`commander_adapters.py:890-897`）；`verify_step` 对 `INTERNAL_CHECK` 要求声明的证据键为真（`:352-358`）。后果：**任何一步曾经失败过一次（哪怕重试成功），结尾的 `verify_receipt` 就永远判失败**。所有模板计划都以 `verify_receipt` 收尾（如 `platform_task_templates.py:560` 一带）。子审计已用真实 `execute` + 真实模板 + 假 dispatch 离屏复现（`[1,1,2,3,4,5]` → 第 6 步失败）。

### 3.3 P0：外环一旦打开，会把写类步骤重跑最多 8 轮（破红线）
`replan_from_receipts`（`multiround_replan.py:110-142`）只按"已验证 seq"筛步骤，**没有** `SIDE_EFFECT_RISKS` 判据；内层因 `max_replans=0` 直接停，于是外环下一轮再把失败步骤派一次。离屏实测：写类 `fill_field` 持续失败被派发 **8 次**，`status=ROUND_LIMIT`。这与 `commander_orchestrator.py:21-24/609-610` 明文"写/外部/资金/不可逆绝不自动重跑"冲突。默认关掩盖了它，但一开就是红线事故。

### 3.4 P1：四态回执产出后没有到达用户
`four_state()` 在 `execute` 的 4 个出口都产出（`:462/522/592/666`），`commander.py:636-638` 塞进 `summary`，然后……没有然后了：`ui/` 对 `four_state` / `replans` / `rounds` **零命中**（实测 grep 空）；总指挥页只读 `payload["answer"]`（`ui/commander_page.py:651-683`），左侧只消费 `orchestrator_receipts`（`ui/main_window.py:3009-3013`）。云端 `report` 也在 `commander.confirm` 被丢弃（只留 `trace_tail`）。所以"汇总汇报"目前=一段 answer 文本，不是图上的"四态+压缩+轮次"。

### 3.5 P1：云端大脑是"回执状态机"，不是图上的拆解型总指挥

> 🔴 2026-12-13 事实澄清：**云端大模型（`/api/ooa/llm/*`）已部署在用**（公网实测 401=需鉴权、路由存在），客户端零明文 Key；
> 未挂载的是**云端大脑编排**（`/api/ooa/brain/*`，公网实测 404，仓库内需 `OOA_CLOUD_BRAIN_ENABLED=1` 才注册）。
> 两者是不同接口；智办不依赖 brain 也能正常运行（总指挥默认在本地）。详见 [CLOUD-BRAIN-DEPLOY-20261213.md](CLOUD-BRAIN-DEPLOY-20261213.md)。
- 七件只是常量 `COGNITIVE_DUTIES`（`brain/engine.py:28-31`）；**拆解在本地**（`create_run` 要求调用方传入 steps，`:191-193`）；allocate 只是回显。
- LLM 只产一句 note，不参与任何安全决策（`:216-223`）。
- run 态只在进程内存（`_RUNS`，LRU 淘汰），多 worker / 重启即丢——对"跨天"是致命的。
- 客户端 `plan()` 实际 POST 目标**原文**（`cloud_brain_client.py:165-167`），与模块自述"只发摘要"不一致。
- 公网路径没对齐：客户端打 `/api/ooa/brain/*`，但 nginx 只有 `/cloud/`（`private-cloud/portal/routes.py:28`）；`app.py:110-112` 需显式 env 才挂载，`.env.example` 里没这个开关。

### 3.6 P1：跨天"目标存住了，推进器没接上"
- 反证：`data/project_goals/jkgj_1349_27de9fab7c/` 有 3 个真实目标（active/completed/draft）；`data/crossday_driver/` **不存在** → `register_goal` 从未被调用（全仓 0 个调用方）。
- 唯一触发是开发 CLI：`run_headless.py:2266-2273`（`--crossday-wake`）；`main.py` / `ui/` 无启动钩子、无按钮、无外部调度。
- 生产唤醒 `CommanderKernel.wake_crossday_goals`（`commander.py:872-929`）自己重写了一遍推进逻辑，**不写** crossday 状态文件：真人停住后条目仍是 `scheduled` + 旧 `next_due_at`，下次仍 due（重复派发）；成功也不守 24h 间隔。`resume_goal`、`advance_due_goals`、`execute_goal` 均无生产调用方。

### 3.7 P1："看界面"的新桥是死代码，真实观察仍是旧链
`core/perception_bridge.py` 全仓唯一引用是自检清单 `architecture_alignment.py:54` 和单测 `tests/test_architecture_alignment_1213.py:32`。`perceive/observe_uia/observe_vision` 零调用；`commander_desktop_situation.py:610 merge_uia_snapshot` 也零调用。真实"看"是 `build_snapshot`（启动一次，落 PNG）+ `observe_desktop`（动作前后回读，SHA-1 缩略指纹，`desktop_tool_runtime.py:854-863`）+ 可选视觉语义（需登录、非 local_only、3 次/任务）。
UIA **不是观察通道**：`uia_runtime` 是动作闸门，且要求目标窗口已在前台（`core/uia_runtime.py:278-289`）——所以"UIA 多窗口只读观察"目前不存在；OCR↔UIA 冲突处理同样只在死代码里。

### 3.8 P1：effect_receipt 的 `verified` 恒为 False
`desktop_tool_runtime.py:2365` 用 `out.get("verified") or out.get("evidence")` 判定，但 `_dispatch_inner` 的返回结构**从不含这两个键**（全文件 `"verified"` 只出现在 2365/2378）。结果：写类动作的收据永远是 `checked_how="self_report"`、`verified=False`。WAL/canonical JSON/SHA-256/可选 Ed25519 都在，但**回读帧没有进收据**；"缺回读判失败"真正生效的位置是 `verify_done`（`:1081-1137`）和 `verify_step`（`:329-330`），不在收据层。自检 A6 说"最强一环、未放宽"——机制在，但被夸大。

### 3.9 P1：有一条默认对 LLM 可见的非界面执行路径（与 §0·2 红线冲突）
`core/office_com_channel.py:217` `win32com.client.DispatchEx("Word.Application")`，`Visible=False` 直接 `SaveAs`；包装为插件 `plugins/tools/office_com_tool`（`plugin.json` type=tool，`main.py` 暴露 `office_com_create`）。`plugin_manager._load_all_plugins`（`core/plugin_manager.py:453-456`）全量加载，`agent_engine.HIDDEN_FROM_AGENT_TOOLS`（`core/agent_engine.py:33-48`）不含它 → 它进 Agent 工具池、对模型可见。这与 `ARCHITECTURE.md §0·2 P1`"没有任何一处执行链路调用 COM"直接冲突。注意：这是 2026-12-12 你拍板"用用户电脑已装软件当执行通道"的产物——**是口径冲突，需要你拍板保留哪条口径**，不是单纯 bug。

### 3.10 P2：三条并行循环，互不共享台账
真实存在且活着：① 总指挥编排（`commander.confirm → OrchestratorAdapter → execute`）；② `platform_loop → autonomous_orchestrator`（GUI 浏览器页 `ui/agent_worker.py:856-885`、CLI `run_headless.py:857-873`）；③ `task_orchestrator` 规划器（`run_headless.py:877-892`）。三条只在单步派发层共用 `agent_runtime.dispatch_qt`，**没有共享跨轮回执台账、没有统一总指挥校正**。`vertical_execution_loop.drive_cycles` 无调用方。
用户一句话走哪条，取决于 target 路由判据（`main_window.py:7461-7471/7619-7625`），不由总指挥统一接管。

### 3.11 P2：自检本身没跑过
`tests/test_architecture_alignment_1213.py` 实测 **Ran 17, FAILED (errors=3)**：`MultiRoundTest` 的假 orchestrator 不接受 `max_replans`（`tests:207` vs `multiround_replan.py:190-191`），说明"外环"这条今天新增的路**没有可复现的通过记录**（`private-state/versioning/evidence/verify_architecture_alignment_1213.json` 自报"17 tests OK"已过期）。
同时 `tools/smoke/verify_orchestrator_replan_1213.py` 实测 **51/51 通过**——但它是桩测试（假 registry/假 dispatch，`runner=` 注入），只能证明函数行为，不能证明真实 GUI 链跑通。另外它 `:514-515` 手动 `register_goal`，正好绕过了"生产没人登记计划"这个缺口。

### 3.12 自检清单 vs 事实（`core/architecture_alignment.py`）

| 项 | 自报 | 事实 | 判定 |
|---|---|---|---|
| A1 云端大脑 | code_fixed_deploy_pending | 未挂载、未部署、内存态、非拆解者 | 大致诚实，"认知七件在云"夸大 |
| A2 多轮闭环 | 内层默认生效、按回执校正 | 内层默认开，但**盲重试**；外环关且有写类重跑缺陷 | 半真 + 夸大 |
| A3 回执校正下一步 | 真实回执回灌大脑 | 主链未接 `receipt_feedback` | 未接线 |
| A4 看界面 | 新增三通道观察桥 | `perception_bridge` 零调用 | 死代码 |
| A5 真操作 | already_ok，无 COM | `office_com_channel` + 插件默认可见 | 红线已破 |
| A6 回读+指纹 | already_ok，最强一环 | `verified` 恒 False，指纹不在收据 | 被夸大 |
| A7 四态回执 | 已透传给 GUI | GUI 零消费，`candidate_only` 恒 False | 半接线 |
| A8 汇总汇报 | already_ok_with_addition | 证据 `chat_report` 是 IM 聊天报表，与执行汇总无关；云端 report 被丢 | 证据错配 |
| A9 跨天 | code_fixed_realmachine_pending | 功能未接线（register_goal 0 调用） | 未接线 |

---

## 4. 那"用底层运行日志和界面状态监控所有软件、全权接管"成立吗？

### 4.1 现在是哪几路"运行数据"
1. **界面像素**：抓屏 + OCR（`perception.perceive`）——唯一对所有软件都通用的通道。
2. **UIA 控件树**：只在前台、且对微信/企微一律拒绝；很多自绘界面树为空。
3. **智办自己的日志**：`core/runtime_log_evidence.py` 读的是 **`app.log` 尾窗**（最近 120s、最多 400 行、脱敏+租户隔离），不是 Windows 事件日志/ETW。
4. **可选视觉语义**：云端 VL，需登录、非 local_only、3 次/任务。

**没有**：Windows Event Log、ETW、进程/服务状态、文件系统/注册表变更、各软件自身日志的统一采集。所以"用底层运行日志全面监控所有软件"这件事，**当前系统没有做，也不在现有架构里**。

### 4.2 技术上能不能做
- **能观察到**：进程/窗口枚举、ETW、事件日志、性能计数器都可以拿到"某软件在跑/卡住/报错"。
- **但"监控≠指挥"**：底层日志告诉你"发生了什么"，不告诉你"界面上长什么样、下一步点哪"。要驱动下一步，仍要回到**画面/控件语义**。底层日志最多做旁路健康与异常告警。
- **"所有软件"不成立**：UIA 覆盖面参差（微信/游戏/自绘界面基本没有树）；ETW provider 每家不同；要权限（管理员/服务）；每多一路数据就多一份隐私面。
- **和他们自己的红线冲突**："全权接管、任意调动"与 §0·2 的"用户看得见、真人可接管、不 hook/不注入、敏感环节停住"是张力关系；目前红线优先，所以系统是"受闸代理"而不是"接管"。

### 4.3 建议的定位
把"监控"分成三层，而不是一个"底层日志大脑"：
1. **像素层（通用真源）**：抓屏 + OCR + 视觉语义 → 现在的 `perceive`/`vision_semantics`；
2. **控件层（加速通道）**：UIA 只读枚举（不抢前台）→ 需要把 `perception_bridge.observe_uia` 真正接进步骤循环；
3. **系统层（旁路健康）**：ETW/事件日志/进程状态只做"异常与卡死"告警，不参与动作决策。

"智慧"不在日志里，在 **感知 → 语义 → 决策 → 回读** 的闭环里；这条闭环他们已经有一半（桌面 Worker），缺的是"统一到总指挥、并且每步产出四态回执"。

---

## 5. 修复顺序建议（把图变成真的）

> 修复进度以 [ARCH-FIX-20261213.md](ARCH-FIX-20261213.md) 为准。截至 2026-12-13：
> **已修** P0-1（回执校正吃回执）、P0-2（失败回执不再毒死核验）、P0-3（外环禁重跑写类）、
> P0-4（stale 测试 17/17）、P1-1（UIA 前台只读观察接线）、P1-2（four_state 到 GUI）、
> P1-3（effect_receipt 回读证据）、P1-4（COM 通道默认不进 Agent 工具池）、
> P2-1（立项即登记跨天 + 唤醒状态写回 + 页面有界唤醒）、P2-2（云端大脑部署口径成文）、
> DOC-1（云端口径入档）、ENABLE-1（外层闭环默认开启 + 跨轮尝试上限）、
> REDLINE-1（红线改为"优先 UI，允许安全 API"、COM 默认允许）、
> LEDGER-1（三链合并统一任务台账）。

**P0（先把闭环做对，1–2 天）**
1. `replan_fn` 改成吃 receipts：调 `core/receipt_feedback.feedback_for_step` + `build_plan` 的失败节点重排，或直接切到 `multiround_replan`（但先修 3.2/3.3）。
2. 修"失败回执毒死末尾核验"：`task_receipts` 只保留每步最后一次尝试，或 `verify_receipt` 的 `verified` 取"每步最终态"。
3. `replan_from_receipts` 加 `SIDE_EFFECT_RISKS` 判据（写/外发/资金/不可逆一律不进下一轮），否则外环不能开。
4. 修 `tests/test_architecture_alignment_1213.py` 的假 orchestrator 签名，让 17/17 真过。

**P1（把"看得见"补齐，3–5 天）**
5. `perception_bridge.perceive` 接进 `build_messages`/`observe_desktop`（只读、有界、冲突标 needs_check），并让 UIA 支持"只读枚举多个可见窗口"。
6. `four_state` 进 GUI：总指挥页/左侧用 `brief` + 计数 + `replans` 展示，`result_only` 与 `process_visible` 分级落到 `_user_visible`。
7. `effect_receipt`：把动作后回读帧的 digest 塞进 `evidence`，让 `checked_how=host_readback` 真的可能出现。
8. office COM 通道二选一：要么改红线口径（明确"本机软件自动化可用 COM"），要么 `HIDDEN_FROM_AGENT_TOOLS` + 插件白名单禁掉。

**P2（跨天与云端，1–2 周）**
9. 立项确认时调 `crossday_driver.register_goal`；启动时（一次、有界）调 `wake_crossday_goals`；生产唤醒路径写回 crossday 状态（needs_human/next_due_at）。
10. 云端大脑：挂载到承载 `/api/ooa/*` 的服务、run 态落库、路径对齐 nginx；否则明确"本地确定性总指挥"为正式口径，不要对外说"云端大脑"。
11. 三条并行循环收敛到一个"任务台账"（至少共享 receipts/round budget），否则"总指挥统一接管"不成立。

---

## 6. 附：审计方法与可复现命令

```
# 总指挥内层/外环 桩回归（当前 51/51）
.venv\Scripts\python.exe tools\smoke\verify_orchestrator_replan_1213.py

# 架构自检单测（当前 17/17 OK）
.venv\Scripts\python.exe tests\test_architecture_alignment_1213.py

# 四态/回执反馈（当前 32/32）
.venv\Scripts\python.exe tests\test_receipt_feedback_replan_1213.py
.venv\Scripts\python.exe tests\test_desktop_single_entry_1213.py
.venv\Scripts\python.exe tests\test_report_level_1213.py
```

红线未动：本审计未改任何闸门/令牌/白名单/租户隔离，未触发任何真实桌面/微信/浏览器动作。
