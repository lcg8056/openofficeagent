# 智办总指挥统一运行时编组架构（Commander Runtime Fabric）

> 状态：2026-12-10 设计定稿并落最小可回归骨架。服从 `docs/COMPLIANCE-REDLINES.md` 第 0 号最高法与 S10「能力只增不减」。
> 机器真源：`core/commander_runtime_fabric.py`；回归：`tools/smoke/verify_commander_capability_monotonic_1210.py`。

## 一、产品定位

智办不是一个浏览器代理，也不是把任务转给某个板块的转发器。智办是**唯一对话窗口里的总指挥**，职责是：

1. 从用户一句话理解目标；
2. 实时掌握用户电脑正在做什么、做过什么；
3. 把软件内部板块、用户电脑本身能力、第三方软件都当作可协调端点；
4. 做统一计划、统一派发、统一回执、统一记忆；
5. 在任何一步失败、读不清、需真人时如实停下，不谎报完成。

派发权永远属于左侧智办对话框。右侧场景只是执行台面，不代表派发目标；拉起窗口/投屏等本机动作归桌面代理单板块。

## 二、为什么需要 Fabric

当前系统已有态势层、跨代理计划、桌面工具、各板块执行链、回执和记忆，但它们过去更多是**调用关系**，不是同一个运行时事实模型。结果会出现：

- 左侧派桌面任务时，右侧页面不可见，态势被清空，执行端拿空上下文；
- 电脑运行数据（窗口、进程、屏幕几何）和桌面画面 OCR 分属两处；
- 计划能生成，但执行与回执之间缺少统一编号，容易“计划有步骤、证据为空”；
- 板块状态、执行事件、用户确认、真人接管没有统一事件流。

Runtime Fabric 就是把这些断口收敛成一套统一编组模型。

## 三、分层与数据流

```text
用户目标（左侧唯一对话框）
        │
        ▼
[1] 状态感知层  RuntimeEvent + read-only sources
    ├─ 电脑运行数据：前台/可见窗口、进程/应用状态、屏幕几何、急停态
    ├─ 桌面显示事实：镜像帧 OCR、按钮/字段、画面变化、建议
    └─ 软件内部状态：browser/desktop/wechat/im/jkgj/external 板块状态
        │
        ▼
[2] 理解融合层  RuntimeFabric.build_context()
    ├─ 只融合已采集事实；采不到就明确标失败
    ├─ 候选不当事实；敏感字段脱敏；租户硬隔离
    └─ 输出有界上下文，不把整屏/全文/密钥塞给模型
        │
        ▼
[3] 规划层  core/cross_agent_dispatch.build_plan()
    ├─ 风险分层、能力表、模板、显式目标冲突判据全部复用既有真源
    ├─ 本机窗口动作强制 desktop 单板块
    └─ 复杂任务可继续走 task_orchestrator / desktop intent / workflow
        │
        ▼
[4] 桥接执行层  RuntimeFabric.dispatch_step(executor)
    ├─ Fabric 自己不执行动作；必须注入既有宿主 executor
    ├─ browser/desktop/wechat/im/jkgj/external 都走各自白名单与闸门
    └─ 没有 executor、授权未过、急停生效一律 fail-closed
        │
        ▼
[5] 回执验收层  ingest_receipt() + verify()
    ├─ 每一步按 task_id + tenant + seq 对齐回执
    ├─ 接口成功 ≠ 送达；无证据不验收
    └─ 真人步骤必须有明确用户授权事件，不因模型自述而通过
        │
        ▼
[6] 记忆沉淀层  agent_data_hub / experience_replay / commander_history
    └─ 仅真实终态与已确认内容沉淀；失败如实留痕；不上云、不跨租户
```

## 四、统一事件模型

`RuntimeEvent` 是所有板块共用的最小事件结构：

| 字段 | 含义 |
|---|---|
| `event_id` | 事件唯一号，用于回执/去重/追踪 |
| `tenant` | `jkgj:<uid>` 用户数据域；跨租户事件拒收 |
| `kind` | `desktop / system / process / window / board / execution / receipt / user / decision` |
| `source` | 产生事件真源，如 `commander_desktop_situation`、`board_executor.receipt` |
| `scope` | 任务/步骤/窗口范围，避免全局态串线 |
| `payload` | 脱敏后的有界事实，不写密钥、验证码、身份证等原文 |
| `confidence` | 事实置信度；读不清必须降低，不能冒充确定 |
| `evidence` | 是否带可核验证据；回执验收只认带证据事件 |

事件是**内存态、有界、按租户隔离**，默认不落盘、不上云。需要持久化时只能接既有真源（任务历史、经验回放、对话归档），不能在 Fabric 里偷偷开第二套数据库。

## 五、七条桥接契约

1. **状态源只读契约**  
   任何状态源只能返回事实，不得点击、输入、激活窗口、写业务数据。

2. **态势不造假契约**  
   桌面帧被急停/隐私开关挡住、OCR 未就绪、读屏失败时，必须输出“未采集/降级”，不得复用旧帧冒充当前屏幕。

3. **计划复用契约**  
   Fabric 不造计划规则；复用 `cross_agent_dispatch`，显式目标不被编排偷改。

4. **执行注入契约**  
   Fabric 不内置执行器；调用方必须注入宿主 executor。每个动作仍走原有白名单、授权、频率、急停、敏感确认。

5. **回执证据契约**  
   每个步骤都要有 `seq` 对齐的真实回执，带证据才算验收；缺证据就是未完成。

6. **真人专属契约**  
   验证码、扫码、支付、实名、生物识别永远交真人；Fabric 只能记录用户授权事件，不能代签发权限。

7. **能力只增契约**  
   新增桥接能力只追加稳定 ID（已加 `fabric.event` / `fabric.state` / `fabric.bridge` / `fabric.receipt`）。不得删除、改名、停用既有 ID；回归判据是“基线集合 ⊆ 当前集合”。

## 六、当前落点

| 能力 | 真源 |
|---|---|
| 统一事件与状态融合 | `core/commander_runtime_fabric.py` |
| 桌面真实画面态势 | `core/commander_desktop_situation.py` |
| 开工前强制读一帧 | `ui/task_pages.py::capture_situation_for_agent` |
| 执行前注入态势 | `ui/main_window.py::_start_desktop_llm` |
| 计划桥接 | `core/cross_agent_dispatch.py` |
| 桌面执行桥接 | `core/desktop_tool_runtime.py` + `_DesktopToolWorker` |
| 浏览器长任务编排 | `core/task_orchestrator.py` |
| 跨代理回执 | `core/cross_agent_receipt.py` / `core/board_executor.py` |
| 唯一上下文 | `core/unified_context.py` / `core/agent_data_hub.py` |
| 能力只增回归 | `tools/smoke/verify_commander_capability_monotonic_1210.py` |

## 七、验收与边界

本轮回归覆盖：事件归一化与脱敏、多源状态融合、桌面态势接入、无执行器 fail-closed、真实回执才验收、缺回执不谎报、跨租户事件拒收、S8/S9/S10 与能力清单在场。

边界：这是**架构骨架 + 最小可回归实现**，不是宣称所有第三方软件都已经能端到端完成。真机跨软件复杂任务、长期运行事件溢出策略、进程级运行数据更细粒度采集，仍要在后续逐项接入并真机目视。
