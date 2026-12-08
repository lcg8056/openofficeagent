# 智聊 ↔ 微信代理双端打通设计边界与交付说明（2026-12-07）

## 0. 结论

本轮打通的是**只读数据视图 + 身份入口摘要 + 需确认的安全派发建议**，不是把微信个人号变成无人值守自动聊天通道。

- 微信用户继续用微信代理；智聊是独立自动聊天产品，承接好友、会话、任务与跨业务工作单。
- 口径纠正：用户侧统一说**账号域 / 用户域 / 跨用户**，不再说"租户"。代码里的 `tenant_id` 等历史键只作内部兼容名保留，不对外呈现、不写进用户可见文案。
- 双端会话统一走 `core.data_source.unified_threads()`，不新建第二套合并真源。
- 微信个人号仍只草拟/确认；任何"双端打通"都不能放宽读屏、确认卡、急停、F12、OCR 三态与发送闸门。
- 从微信会话生成的工作单固定 `target=wechat`、强制 `risk=confirm`，确认后走总指挥既有场景链，不新增旁路。

## 1. 真源与职责边界

| 能力 | 唯一真源 | 本轮桥接层做什么 | 明确不做什么 |
| --- | --- | --- | --- |
| 双端会话 | `core/data_source.py::unified_threads()` | 委托调用，按 `channel/source` 白名单过滤 | 不直读 `conversations.db` / `threads.json` |
| 微信入口 | `core/wechat_account_binding.py::active_binding()` | 只回用户备注、绑定尾号、默认标记、绑定时间 | 不回 binding_id 原文/wxid/uin/手机号 |
| 来源标识 | data_source 门面硬编码 | 二次校验 `channel` 与 `source` 必须匹配 | 不采信消息体自称 channel |
| 工作单 | `core/task_orchestrator` + `work_order_decided` | 生成脱敏目标文案并强制 wechat/confirm | 不自动派发、不自动发送 |
| 页面切换 | `ui/main_window.py::_nav_to()` | 双向只发切页请求 | 不复制聊天原文、不改发送开关 |

## 2. 新增桥接模块

`core/im_wechat_bridge.py`：

- `migration_notice()`：双端引导文案单一真源。
- `wechat_entry(tenant_id)`：当前账号微信入口摘要；未绑定/跨用户 fail-closed；手机号形态别名脱敏。
- `unified_sessions(tenant_id)`：委托 `data_source.unified_threads()`；过滤 `channel ∈ {wechat, im}` 且 `source` 与 `channel` 对应；输出 `channel_label / contact_key / auto_receive_allowed`。
- `wechat_sessions(tenant_id)`：只取微信会话，仍来自统一门面。
- `work_order_for_session(tenant_id, session)`：把一条微信会话转成"需确认"的工作单目标；手机形态会话对象拒绝成单并提示先设备注；正文手机号经 `privacy_filter.redact_text()` 掩码；`auto_receive_allowed=False`。

## 3. 顺手修掉的跨用户缺陷

`core/wechat_account_binding.py::active_binding()` 原来把显式 `jkgj:<别人的 uid>` 经 `account_tenant_or_empty()` 归一成空串后，又把空串喂给 `list_bindings()`；后者把空串当"未指定"并回落到当前账号，因此能读到当前账号的绑定摘要。现已在该入口直接拒绝：`raw.startswith("jkgj:") and not tid → {}`。

这条不是新功能，是双端探针发现的真实越权读；未放宽任何判据。

## 4. UI 落地

### 微信代理页（`ui/monitor_dock.py`）

- 新增 `open_im_requested(str)` 信号。
- 微信入口按钮下方新增「进入智聊统一接待 →」（`wechatImGuideBtn`），「更多」菜单同步入口。
- 只请求主窗口切页；tooltip 明说切页会先停微信全面代理以避免抢焦点，发送闸门不变。

### 智聊页（`ui/im_workbench_page.py`）

- 右辅助栏新增「微信会话成单」（`imWechatWorkOrderBtn`）：从只读微信会话里选一条，生成确认卡，不直接执行。
- 数据上下文抽屉新增「微信入口」按钮（`imWechatEntryBtn`），只请求回微信代理页。
- 「双通道会话」视图改为展示：微信入口摘要、双端引导文案、来源标签、脱敏最后一句、真源来源、12 位会话引用、是否可进智聊 auto 判据（微信恒为"仅草拟/确认"）。
- 一次性目标域提示 `_next_work_order_target`：仅在桥接成单时设为 `wechat`，`_on_work_order_ready()` 消费后立即清空；即使风险判据误判为 `auto`，wechat 目标也强制回到 `confirm`。

### 主窗口（`ui/main_window.py`）

- 接上 `_on_open_im_from_wechat()` 与 `_on_open_wechat_from_im()`，只做切页与刷新只读摘要。
- 既有工作单派发链不变：wechat 域仍走 `_on_scene_task(..., commander_authorized=True)` 与真实终态轮询。

## 5. 红线（本轮未动）

- 微信个人号：一页一页看、先读后问、群消息只读一次、逐条确认、不代付款、不发批量骚扰。
- 智聊站内 auto：预设授权 + 预算 + 一次性令牌 + 统一闸门 + 幂等键；微信个人号授权不能借给站内 auto，反之亦然。
- 手机号只做登录名/检索键/脱敏展示，不进 principal_id、账号域键、日志、URL、trace、prompt 或工作单。
- 接口成功 ≠ 送达；发送后仍走 OCR 三态与 MANUAL_CHECK。

## 6. 验收

新增 `verify_im_wechat_bridge_1207.py`：**40/40 PASS**。覆盖绑定摘要脱敏、跨用户 fail-closed、来源伪造丢弃、微信恒不进 auto、工作固定 wechat/confirm、手机号拒绝成单与正文掩码、双向切页只发信号、一次性目标域与强制确认。

相关回归：

- 微信账号绑定 27/27
- 微信架构缺陷 33/33
- 身份真源 36/36
- 智聊自动聊天闭环 34/34
- 全业务派发 31/31
- 工作单主线 19/19、工作单风险 23/23、拆单编排 22/22
- 智聊两栏布局 38/38、界面重构 54/54
- 多用户账号 33/33

`py_compile` 通过。

## 7. 未做 / 需真机目视

- 真实微信窗口下点「进入智聊统一接待」后的焦点与停代理体验。
- 真实微信会话里点「微信会话成单」后，确认卡文案与派到微信代理后的逐条草拟回执。
- 跨设备登录后绑定摘要、双端会话与 P2 正文是否按账号正确重建（P0/P1/P2 代码已完成，见第 8 节，尚未生产部署与真机目视）。
- 本轮未 bump 版本、未重新出包、未 push、未上传 HTTPS 直链。
- core/ui/tools/probe 均在 gitignore 路径，按项目纪律需精确 `git add -f`，本轮未提交。

## 8. 账号私有数据域：跨设备同源路线（P0/P1/P2 代码已完成，未部署）

结论：**不做"一个用户一个物理数据库"**。做"账号私有数据域"——一张逻辑库，所有用户数据行强制带 `owner_uid`，身份只取 JWT `sub`，客户端不能自报归属；本地文件退化为按账号隔离的缓存，服务端快照是跨设备真源。

### 8.1 数据分层

| 层 | 内容 | 真源 | 跨设备策略 |
| --- | --- | --- | --- |
| A 服务端权威 | 好友/邀请、微信**绑定摘要**、智聊 auto 授权/预算、工作单与回执索引、双端会话摘要索引 | jkgj MySQL | 登录后按账号拉取快照 |
| B 服务端加密保存 | 智聊站内消息正文、任务草稿、核心内容总结 | jkgj MySQL 字段级加密（密钥托管、不落明文列） | 同一账号可续聊；默认不解密展示，只在授权服务内按需解密 |
| C 永不上传 | 微信读屏 OCR 截图、窗口特征、一次性绑定码/哈希、平台 cookie/token/密码、微信原始聊天正文 | 本机 | 每台设备单独验证，摘要可同步、操作能力不可同步 |

🔴 微信入口尤其要拆开：**"这个账号绑过一个微信"可以跨设备显示；"这台设备现在能代理那个微信"必须在每台设备重新做一次性码+只读核对**。否则等于把平台操作能力跨设备复制，风险不可接受。

### 8.2 落地顺序（建议）

1. **P0 账号私有索引（代码已完成，未部署）**：新增 `GET /api/ooa/private/snapshot?since=<cursor>`，返回绑定摘要、会话摘要、好友、授权、工作单状态；客户端 `core/private_snapshot.py` 按账号合并进本地缓存。先做到"新设备登录能看见同一个账号的入口摘要和双端会话列表"。
   - 服务端：`private-docs/jkgj-ooa-api/routes_ooa_private_api.py` + `deploy_private_p0_patch.py`（精确建表、JWT `sub` 过滤、脱敏、cursor）。
   - 客户端：`core/private_snapshot.py`（账号校验、stale 保留、增量合并）；`core/im_wechat_bridge.py` 与智聊双通道视图已接入；`verify_private_snapshot_p0_1207.py` **41/41 PASS**。
   - 🔴 新设备显示"已绑定（本机未验证）"，`require_active_binding()` 仍要求本机一次性码 + 只读核对，不放行启动。
2. **P1 写入回传（代码已完成，未部署）**：微信绑定摘要、会话摘要、工作单状态、同步游标走 `POST /api/ooa/private/*`；服务端按唯一键 upsert 并分配全局单调 `version`，客户端不自报版本。客户端先写本地 JSONL 持久队列，再由后台线程 flush；离线/拒绝时事件保留并带原因，不静默丢、不谎报已同步。
   - 服务端：`binding/session/work-order/sync/ack` 五个写接口，身份只取 JWT `sub`，跨用户写入即拒绝。
   - 客户端钩子：`ui/monitor_dock.py` 绑定变更入队；`core/im_message_store.py` 消息写入/终态入会话摘要；`ui/im_workbench_page.py` 工作单生成/确认/取消/真实回执入队。
   - 验收：`verify_private_snapshot_p1_p2_1207.py` **55/55 PASS**。
3. **P2 智聊站内正文加密同步（代码已完成，未部署）**：`ooa_private_message` 用字段级 AES-GCM 加密；`origin_channel / actor_type / external_send / scenario_kind / status` 保持明文可审计，正文密文，AAD 绑定账号与消息身份。
   - 只允许 `channel=im` 且 `origin_channel ∈ {im, wecom_kf}`；微信个人号正文客户端与服务端双重拒绝。
   - 密钥来自 `OOA_PRIVATE_DATA_KEY`，未配置/格式错时服务端 503 fail-closed，**不写明文**。
   - 🔴 服务端字段级加密**不是端到端**：服务端在授权服务内可解密；对外文案必须如实说明。
   - 快照 `include_messages=1` 才解密返回；客户端按 `message_uuid` 幂等合并，本机已有终态消息不被覆盖。
4. **P3 微信会话摘要可选同步**：默认只同步脱敏最后一句与时间；原始聊天正文留在本地，用户显式授权后再谈更宽的同步范围。P1/P2 未扩大此边界。

### 8.3 关键表（草拟，精确建表、不改 User 表）

- `ooa_private_wechat_binding(uid, binding_uuid, account_label, binding_ref_tail, is_default, bound_at, status, version, updated_at)` —— 不存 window_signature / code_hash / wxid / uin。
- `ooa_private_session_index(uid, channel, session_ref, contact_masked, last_text_masked, last_ts, source, origin_channel, actor_type, version, updated_at)`。
- `ooa_private_message(uid, channel, origin_channel, session_ref, contact_masked, message_uuid, role, ciphertext, nonce, alg, key_ref, at, actor_type, external_send, scenario_kind, status, version, updated_at)`：正文只存密文；`wechat` 来源永不入库。
- `ooa_private_consent_grant(uid, contact_ref, channels, max_sends, window_sec, expires_at, enabled, updated_at)`。
- `ooa_private_work_order(uid, task_uuid, objective_masked, target, risk_level, status, receipt, updated_at)`。
- `ooa_private_sync_cursor(uid, device_id, cursor, last_seen_at)`。

### 8.4 切换账号/设备时的行为契约

- 登录：先拉服务端快照 → 按 `jkgj:<uid>` 写本地缓存 → 页面读缓存，不读别的账号。
- 退出/切号：清内存缓存与当前视图；本地各账号缓存原位保留，不删除、不混用。
- 微信代理启动：仍走 `require_active_binding()` + **本机**窗口证明；服务端只有摘要时显示"已绑定（本机未验证）"，不放行启动。
- 任何跨账号访问：JWT `sub` 与数据 `owner_uid` 不一致即空结果/拒绝，不回显"存在但无权"。

### 8.5 边界

- 不做物理分库；不新增第二套账号体系；`principal_id` 仍是 `jkgj users.id`。
- 不把微信个人号读屏明文、窗口特征、验证码、凭证上云。
- 不让服务端摘要覆盖本机实时读屏；同名字段冲突时，服务端权威的是**账号归属与配置**，本机权威的是**当前可见窗口状态**。
- P2 是服务端字段级加密，不是端到端；密钥托管在 `OOA_PRIVATE_DATA_KEY`，未配置时拒绝写入。

### 8.6 当前验收状态（2026-12-07）

| 项目 | 状态 |
| --- | --- |
| P0 快照客户端/服务端代码 | 完成，`verify_private_snapshot_p0_1207.py` 41/41 |
| P1 写入回传接口与客户端持久队列 | 完成，`verify_private_snapshot_p1_p2_1207.py` 55/55 |
| P2 站内正文加密同步与快照合并 | 完成，同上探针覆盖 |
| 全链路修复后回归 | `verify_fullchain_fix_1207.py` 12/12 |
| 双端桥接回归 | `verify_im_wechat_bridge_1207.py` 40/40 |
| 生产部署 / HUP / 401 探测 | **未做** |
| 真机跨设备登录后目视 | **未做** |
