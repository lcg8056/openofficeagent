# 运行缺陷黑板报 · 第 2 期（2026-12-07 19:2x）

> **报送对象**：WB（WorkBuddy）　**配套**：[第 1 期](DEFECT-BOARD-20261207.md)（向导/新建任务/vision/限流/测试污染）
> **来源**：四个方向并行审计（core+entries / ui / desktop_twin / 新 IM 模块），全部**已在当前源码核实**，多数有 temp 隔离复现；未运行任何 verify/probe，未写 `data/`。
> **去重说明**：core 与 IM 两个审计各自独立发现「threads.json 并发丢消息」「workspace_changed 恒假」两条，已合并为一条。
> **更正第 1 期一处**：P2-6「手工核对回报裸解引用」经 ui 复核，当前**不可独立触发**（上游 `_on_wechat_stream` 已判空），仅当"场景页永远建不出来"时才连带命中——并入本期 A-6 的修法，不再单列。

---

## A. 安全类（会发错人 / 绕过闸门 / 误开自动外发）——最高优先

### A-1【P0】发送前用缓存会话名当身份：切窗后回复/素材会发给另一个人

- **位置**：`private-core/desktop_twin/autoloop.py:2021`（`_active_customer` 命中缓存直接返回）、`:3629`（`send_customer_reply`）、`:3728`（`send_asset_for`）、`:3656`（`in_place=True`）；`task_agent.py:558`（`in_place` 分支明确跳过标题复核）
- **触发**：值守缓存了 A；微信被切到 B（嵌入态默认 `view_only`，点嵌入窗不暂停）→ 用户说「回复A：…」「发素材A01给A」
- **现象**：文字/素材进 B 的会话，回执显示成功——**点错人红线**
- **根因**：`_active_customer()` 命中缓存零校验；`_title_matches(active, who)` 两个字符串都来自缓存；`in_place=True` 让下游再做不了复核
- **修**：这两个入口在 `release()` 前必须 `perception.verify_active_chat(who, self.chat_region or self.region, attempts=2, hwnd=self._eyes_hwnd())`，失败即返回、**不消费授权**；缓存名只用于展示
- **验收**：mock `perception.identify_active_chat` 返回 "B"、`_current_customer="A"` → `send_customer_reply("A","hi")` 必须返回"当前会话不是 A"且 `release()` 零调用

### A-2【P1】"确认期间切号就取消"是恒假比较，跨账号落库防护从未生效

- **位置**：`core/im_services/send_service.py:143`、`:256`（`if str(tenant_id or "") != tid:`，而 `:102/:239` 就是 `tid = str(tenant_id or "")`）；写入侧 `ui/im_workbench_page.py:1902-1914`（`_write` 读实时 `self.tenant_id`）
- **触发**：确认卡弹出期间切号/登出，然后点确认
- **现象**：`workspace_changed` 分支是死代码；A 空间已确认的内容按切号**后**的租户/空会话表落库
- **修**：gated 入口增加 `tenant_now: Callable[[], str] | None = None`，confirm 之后比较 `tenant_now()` 与 `tid`，不一致即 `_cancel()` + `workspace_changed`；UI 传 `tenant_now=lambda: self.tenant_id`。**不用入参自比**
- **验收**：confirm 回调里改租户变量 → 返回 `workspace_changed` 且未落库

### A-3【P1】「没发出」出口谎报"已恢复"，实际永久停在 MANUAL_CHECK

- **位置**：`guard.py:649` `resume_if_manual_check()`（670 行 `self.resume()` 后**无条件** `return True`）；`guard.py:496` 的 `resume()` 对 `_MANUAL_CODES` 直接 `return False`；调用方 `main_window.py:4899`、`:4030`、`panel.py:268`、`live_panel.py:170`
- **触发**：发送后 OCR 未确认，用户说/点『没发出』或旧面板点"恢复"
- **现象**：回执"已恢复值守"、旧面板"已恢复运行"，但 `KS.status()` 仍 `paused=True / MANUAL_CHECK_PENDING`，线程继续暂停 → **三条安全出口之一成了死胡同**
- **修**：`resume_if_manual_check` 如实返回 `resume()` 的 `(ok, msg)`；若红线不允许裸恢复，返回 `False, "待核对暂停不能裸恢复：请说『上一条不管了』或『确认已发送』"`；panel/live_panel 先判返回值再改文案
- **验收**：temp `OOA_TWIN_GUARD` 下造 `MANUAL_CHECK_PENDING` → 调用后返回值与 `paused` 必须一致（当前 True/仍暂停）

### A-4【P1】首条策略指令把默认 `draft_only=true` 一起落盘，之后所有发送静默被禁

- **位置**：`twin_policy.py:340-359`（`save_patch` 用 `_fresh_default()` 合并整份写回）、`:80`（默认 True）、`autoloop.py:3519`（`_draft_only_by` 以 `has_profile` 为准）
- **触发**：还没有策略档案时说任意一句策略（如「新消息不要自动回，先问我」），GUI 未勾『仅草拟』
- **现象**：回执只说"自动代回：关"；实际 `draft_only` 变 true，此后『回复TA』『回复XX：原话』**永远发不出去**，回执不提
- **修**：只持久化本次 patch 覆盖的键（或 profile 记 `explicit_keys`）；`_draft_only_by` 仅在 `draft_only` 显式设过时采用策略值，否则以 GUI 开关为准
- **验收**：`apply_command(tenant,"新消息不要自动回，先问我")` 后 `policy["draft_only"] is False` 且 `_draft_only_by()==""`

### A-5【P1】配置损坏时"全自动接待"fail-**open**（与其 docstring 相反）

- **位置**：`ui/im_workbench_page.py:72-89` `_full_auto_enabled()`；`ui/board_settings_panels.py:49-51` `read_config()` 把 error 丢弃
- **触发**：用户曾显式关过全自动；之后 `config.json` 损坏/不可读
- **现象**：`read_config()` 返回 `{}` → `fa is None` → 回落"产品默认开启" → 一进智聊页 `maybe_auto_start()` 拉起全自动，自动拉企微入站并**逐条自动外发**
- **修**：改用 `_load_config()`：`cfg, err = _load_config(); if err: return False`；只有 `err==""` 且字段缺省才用默认 True
- **验收**：把配置指到坏 JSON（`{bad`）→ `_full_auto_enabled()` 必须 False

### A-6【P1】场景页构建失败后永久静默，5+ 处入口继续裸解引用

- **位置**：`main_window.py:1269 _ensure_scene_pages()`（失败分支 1338–1341 只置 `_scene_pages_error`，**全仓无人读**）；裸解引用：`:3650`、`:4006`、`:4125`、`:4220`、`:3350/3389`、`:5609`
- **触发**：任一场景页构造抛异常（可选依赖缺失/配置异常/WebEngine 失败）
- **现象**：右栏 5 个页签永远"加载中…"，零提示；随后值守自动恢复触发 `_on_watch_state` → `self.wechat_page.chat` AttributeError → fatal，用户只看到"点了没反应"
- **修**：失败分支加 `status_bar.showMessage(..., 0)` + `runtime_status.report("error","ui.scene_pages_build_failed",...)`；下游统一 `page = getattr(self,"wechat_page",None)` 判空
- **验收**：patch `WechatAgentPage` 抛异常后构造 → 状态栏/运行状态出现原因；`_on_watch_state("running","x")` 不抛

### A-7【P2】`guard.resume()` 判态与写 NONE 分属两个临界区（TOCTOU）

- 位置：`guard.py:493-500`（只读判）→ `:502-516`（重读后不复核 code 直接写 NONE）
- 触发：`resume()` 与另一线程 `pause(MANUAL_CHECK/WINDOW_TAKEOVER)` 落在两段之间
- 现象：`resume()` 返回 True，最终 `NONE`，待核对原文/客户被清空 → 闸门被洗掉
- 修：重读→复核 code→写 NONE 放进同一个 `_state_lock()`；code 变了返回 False
- 验收：`SlowOnceLock` 插 0.3s 窗口并发 pause → 修复后不得清掉 manual 上下文

---

## B. 数据丢失 / 重复外发

### B-1【P0】IM 会话整文件读改写无锁，并发丢消息且可能重复外发

- **位置**：`core/im_message_store.py:119 append_message`（load→append→save 无锁）、`:142 set_status`、`:52 save_threads`；**第二个写口** `core/wecom_kf_bridge.py:71-77,152`；UI 侧整字典回写 `ui/im_workbench_page.py:1914/2160`
- **触发**：后台企微拉取线程 + 主线程发送/自动接待同时写同一 `threads.json`
- **现象**：4 线程×60 条实测只落 **4–13 条**（丢 227+）；反向次序时拉取用旧快照覆盖 Agent 刚发的回复 → 会话重回"待回复" → 自动接待**再发一条**（重复外发）
- **修**：模块级 `_STORE_LOCK = threading.RLock()` 包住两处 RMW；`wecom_kf_bridge` 与 UI 改为调 `store.append_message`，不再整字典回写
- **验收**：`OOA_IM_WORKSPACE=temp`，4 线程×60 次 append → `len(load_threads())==240`

### B-2【P1】`agent_runs.jsonl` 并发追加丢历史 + 截断非原子

- **位置**：`agent_service.py:137 _append_history`（150–152 行 `read_text` → `write_text` 裁到 200 行）；无锁调用方 `:170 _record_worker_history`（worker_service / distributed worker 多线程多进程）
- **触发**：历史超过 200 行后两个 worker 同时收尾
- **现象**：实测 199 行后并发写 40 条 → 只剩 198 行，**丢 12 条**；进程中途被杀会留空/半截历史
- **修**：模块级 `_HISTORY_LOCK = threading.RLock()`（不要复用 `_tasks_lock`，直跑路径已持锁）；裁剪改 `mkstemp` + `os.replace`，整段包锁
- **验收**：临时路径预置 199 行，40 线程并发 → 200 行且 40 个新 id 一个不少

### B-3【P1】发送后回读全失败时用"发送前指纹"标 handled → 下一拍复读自己的消息

- **位置**：`autoloop.py:1480-1484`（`_post_send_fingerprint` 返回 `fallback_fp`）、`:1998-2000`（verified 分支 `mark_handled`）、`:3693-3694`
- **触发**：task_agent 判 `verified`，但 3 次回读都 `ok=False`（最小化/句柄瞬变/抓窗失败）
- **现象**：写入的是发送**前**指纹 → 下一拍聊天区多了自己的气泡、指纹必然不同 → 自动模式**再回一条**（双发）或反复弹卡
- **修**：无回读帧时返回 `""`；调用方 `if not handled_fp` → 与 `capture_blocked` 同路径 `KS.pause(MANUAL_CHECK, pending_verify_text=…)`，不 `mark_handled`；`mark_handled` 返回 False 也要上报
- **验收**：mock `_see` 发送后返回 `ok=False` → `_post_send_fingerprint` 返回 `""`；再跑 `_handle_customer` 断言 `manual_check_required` 且未标记

### B-4【P1】敏感事项的 `pending_confirm` 草稿被当成"已回复"，客户永远收不到且会话被踢出队列

- **位置**：`core/im_message_store.py:158-175 pending_customer_tail`（遇到任何 `assistant` 就 break，不看 status）；`core/im_services/auto_service.py:78-84`（confirm 分支只写消息）；`ui/im_workbench_page.py:2139-2160`（草稿不进输入框）
- **触发**：企微消息被 `im_risk_policy` 判 `confirm`（价格/地址/合同/投诉/退款…）——**最需要人看的那类**
- **现象**：只写一条 `status=pending_confirm, external_send=False` 的 assistant 消息；不外发、不弹窗、不进输入框；该消息成尾 → `pending_threads` 立刻排除该会话 → 客户永远等不到回复
- **修**：break 条件加状态白名单（`sent/received` 才算已回复）；UI confirm 分支把草稿写入输入框并保留会话待确认
- **验收**：`pending_threads(t, {"kf:1":[customer, pending_confirm assistant]})` 必须仍返回该会话

---

## C. 功能静默失效 / 端点崩溃

### C-1【P1】对话框设定的「只草拟某人 / 含某词转人工 / 优先处理」落盘但无人消费

- **位置**：`twin_policy.py:463/468/477`（`drafts/mutes/prio` 三个访问器**零调用点**）；autoloop 只消费 `poll_sec/per_tick/identity_backoff/auto_resume/child_changed/embed_takeover_mode`，`ignores` 有消费
- **现象**：回执"已生效…不用重启"，实际照常草拟并发送、mute 词不转人工、顺序不变 → 用户要求的"别自动回某人"被忽略（误发）
- **修**：`_handle_customer` 草拟前 `agent_policy.mutes(tenant, turn_text)` 命中即转人工返回；`drafts()` 并入 `_draft_only_by`/发送前闸；未读列表按 `prio` 稳定排序（仍每拍 1 条）
- **验收**：temp policy 下 `apply_command` 后断言落盘（实测 accessor 正常）；mock mute 命中 → 修复后必须"转人工"且 `_send_via_gate` 零调用

### C-2【P1】聊天区 OCR 空结果被当成"有新消息"，会据空上下文草拟并进发送链

- **位置**：`autoloop.py:1746-1776`（`seen`→`fp`→`has_new_message`）、`:1836-1917`（草拟→`_send_via_gate`）
- **触发**：主帧 OCR 正常过了身份校验，随后 `_see(chat_region)` 这一帧 0 项/异常
- **现象**：`fp=fingerprint("")` 非空常量 → `has_new_message=True` → 以 `""`/旧 ctx 草拟 → 可能发出凭空/过期内容
- **修**：`not dialog.strip()` 或 `seen["ocr_error"]` → 返回 `read_failed`，不写 pending、不草拟、不发送；`fingerprint("")` 返回空串
- **验收**：mock `_see` 返回 `{"ok":True,"items":[],"joined":"","ocr_error":"x"}` → 修复后必须 `read_failed`，`brain.propose`/`_send_via_gate` 零调用（当前实测 `dry_run_sent`）

### C-3【P1】站内发送消耗企微 48h/5 条配额，第 6 条起连真实外发一起被挡

- **位置**：`core/im_services/send_service.py:112-115`（`reserve_send`）、`:159`（`commit_reservation`）——`send_local_gated` 里
- **现象**：实测第 1–5 条站内 ok，第 6 条 `本会话窗口已用 5/5 条…本地拦截未放行`；此后对该客户的**企微外发**也被自己的本地记录挡 48h
- **修**：从 `send_local_gated` 删除预算两处；`send_external_gated` 完全不动
- **验收**：连发 5 次 local 第 6 次仍 ok；随后 external 仍受 5/48h 约束

### C-4【P1】占位超 TTL 后 `commit_reservation` 丢计数 → 配额可无限突破

- **位置**：`core/im_send_budget.py:209-237`（220-224 过期即 `return False`，不写盘不加 count）；`send_service.py:291` 丢弃返回值
- **触发**：确认卡停留 >300s 后才点确认，消息已真发
- **现象**：该次外发永不计入（实测 `used=0, remaining=5`），外发接口仍回 `ok=True`
- **修**：过期时仍写 `count=used+1` 并落盘，只在返回值体现（可带 `expired:True`）；`send_service` 把返回值记入审计
- **验收**：`reserve → 手改 expires 为过去 → commit` 后 `check_budget()["used"]==1`

### C-5【P1】分布式 worker 被一次后端瞬时异常永久杀死，池子静默归零

- **位置**：`distributed/worker.py:141 _loop()` 的 `self._process(claim)`；抛出点 `:160 acquire_run_slot` / `:161 defer`（在 try 之外）
- **触发**：sqlite `database is locked` 用尽、Redis 断连、槽位写冲突
- **现象**：该线程退出且永不重建（`start()` 见 `_threads` 非空直接 return），`/health`、`workers()` 仍报正常；已认领任务卡到 lease 300s
- **修**：`_loop` 里给 `_process(claim)` 包 try/except + `stop_event.wait(poll_interval)`
- **验收**：`FlakyBackend.acquire_slot` 抛错 → `WorkerPool(2).start()` 后 1.5s 两个线程 `is_alive()`

### C-6【P1】`/task/<id>/resume` 无法真正放行（三处断链）

- **位置**：`agent_service.py:628 work_resume()`：① 不传 `on_step`（对比 `:463` 直跑）；② 未重置 `event_done/events`；③ `resume_context:484-491` 不存 `visible/takeover_wait`，且高风险仍传 `allow_high_risk=False`
- **现象**：续跑期 SSE 一个 step 都没有；新 stream 第一轮就发 `end`，前端停止跟踪；扫码类必然再次 `need_human`；高风险必被同一规则再拦。接口却回"已人工放行，正在重跑"
- **修**：(a) resume 内重置 `event_done=Event()`、`events=Queue(200)`；(b) `work_resume` 传 `on_step` 并在 finally `done_evt.set()`；(c) `resume_context` 存 `visible/takeover_wait` 并回传；(d) 端点已强制 `allow is True`，续跑应传 `allow_high_risk=True`
- **验收**：造假 `need_human` 记录 → resume → 断言 `event_done` 在结束前为 False、`events` 收到 ≥1 step、传给假 `run_task` 的 `allow_high_risk is True`

### C-7【P2】sqlite 后端 `stats()` 从不填 `active`，`/health` 与 Prometheus 的"运行中"恒 0

- 位置：`distributed/sqlite_backend.py:253-261`；消费方 `agent_service.py:361`、`monitor.py:72-73`
- 修：258 行后加 `counts["active"] = int(counts.get("running", 0))`
- 验收：enqueue → claim 后 `stats()["active"] == 1`

### C-8【P2】闸门放行后的真实失败被误报成 `gate_denied`

- 位置：`core/board_executor.py:250-266`（执行了但失败不回填 reason）；`send_service.py:155-157/288-290` 用 `or "gate_denied"` 兜底
- 现象：写盘失败被显示成"统一出站闸门未放行…未记录、未发送"，还把 `gate_denied` 写进 `retry_queue`
- 修：operator 失败时回填 `out["reason"]=payload.error`、`blocked_by="operator_failed"`；调用方只在 `not executed` 时置 `gate_denied`
- 验收：同上脚本 reason 应为真实错误文案

### C-9【P2】`send_asset_for` 永远"没有素材提示"（`asset_match` 无人生产）

- 位置：`autoloop.py:2387`/`:3713` 读 `seen["asset_match"]`；`perception.py:868-882` 不产该键；唯一生产者 `wechat_agent.read():292-318`，autoloop 不走它
- 修：`_see_watch`/`_tick_impl` 用 `core.media_assets.MediaAssets.match(clean_customer)` 生成 `asset_match`
- 验收：用真实返回形状驱动 `_tick_impl` → 能 emit `asset_suggested`

---

## D. 剩余 P2（一行结论 + 修法）

| # | 问题 | 位置 | 修法 |
|---|---|---|---|
| D-1 | 分栏宽度持久化写读错位，重启必回默认（存的是浏览器页内部三栏，用户拖的是 `work_splitter`；且 `_restore_state` 在页面未建时执行） | `main_window.py:2960-2963` / `:2733-2737` / `:2419-2424` | 抽 `_apply_saved_splitter_sizes()` 到 `_ensure_scene_pages()` 成功后调用；closeEvent 存 `work_splitter.sizes()` |
| D-2 | 微信号绑定窗重渲染残留旧行（`addLayout` 行清理不到），"解绑"按钮 2→4→6 翻倍，可点到过期 `binding_id` | `ui/wechat_binding_dialog.py:169-193` 清理循环 | 递归清理（复用 `personal_center_page._clear_layout`）或每行包 QWidget |
| D-3 | 微信 2s 心跳在 GUI 线程 `sleep(0.2)` 并强制还原用户最小化的微信 | `ui/monitor_dock.py:1032-1035` → `wechat_embed.py:637/429-430/269` | `try_auto_embed(restore_minimized=False)`；`time.sleep` 改 `QTimer.singleShot` |
| D-4 | 待核对卡去重键无时间维度，第二张同文卡"确认已发出"直接变灰；`reset_all()` 不清确认状态 | `ui/task_pages.py:471` / `:873` / `:932-944` | token 拼 `ctx["at"]`；`reset_all()` 清三个集合 |
| D-5 | 附件 stage 态在非取消失败路径泄漏（refs=0 记录永不清、blob 永不回收） | `ui/im_workbench_page.py:1925-1927`、`im_attachment.py:157-166` | 所有失败分支统一 `_discard_pending()`；commit 按 `stage_id` 精确匹配 |
| D-6 | 带附件站内消息把「[附件] 文件名」拼进正文永久落库 | `send_service.py:41-49,110` + `ui:1906` | UI 落库用 `strip_attachment_suffix(payload)`（令牌仍绑完整 payload） |
| D-7 | 任意非当前 `jkgj:<uid>` 与空串折叠到同一目录（跨账号数据混写） | `data_source.py:296-311` + `:543-552` | 非当前账号的 `jkgj:<uid>` 保留原值或加 `__foreign__` 前缀，生成独立目录 |
| D-8 | autoloop 4 处仍把会抛 `ActionBlocked` 的 `move_click` 当 bool | `autoloop.py:1520/1711/3264/3393` | 统一 try/except → 返回 `blocked/switch_failed` 并 emit 原因 |
| D-9 | `tools/startup_profile_1204.py` 用 `setTimerType(0)` 抛 TypeError | 该脚本 | 改 `Qt.TimerType.PreciseTimer`（诊断脚本，非产品） |

---

## E. 测试污染仍在（第 1 期 P1-5 的进展）

- `data/twin_guard.json` 的 `test_cleanup_commander_chain_1207` 污染**已消失**（现 `source="resume"`）。
- 但污染**转移**到 `data/twin_policy.json`：`tenants.UNIT_T` + 8 条"新消息不要自动回"历史被写进生产策略文件 → 说明 verify/probe 仍未全部隔离 `OOA_TWIN_POLICY`。
- 仍成立：`runtime_events.jsonl` 242/325 条是 `FakePluginManager.load_all` 缺失造成的假 error。
- **结论**：第 1 期 P1-5 的三件（`verify_isolation.prepare()` 全覆盖 / `FakePluginManager.load_all` / `source` 白名单）照原计划做，且把 `OOA_TWIN_POLICY` 加入隔离清单。

---

## F. 给 WB 的批次建议

| 批次 | 内容 | 预计 | 说明 |
|---|---|---|---|
| **B1 一行修** | 第 1 期 P0-1/P0-2 + C-7 + 第 1 期 P1-3/P1-4 | 20 min | 全部是枚举/import/下标，改完跑 `pyflakes` |
| **B2 安全闸** | A-1 / A-2 / A-3 / A-4 / A-5 / A-6 | 半天 | 每条都要"更严"的验收，**不许放宽** |
| **B3 数据不丢** | B-1 / B-2 / B-3 / B-4 | 1 天 | B-1、B-2 是加锁 + 原子写；B-3/B-4 是状态判据 |
| **B4 功能复活** | C-1 ~ C-6 | 1~2 天 | C-6 续跑链要连 SSE 一起验 |
| **B5 P2 清理** | D 表 + 第 1 期 P2-6 | 1 天 | 顺手做，别单独排 |

**每批收尾统一跑**：`py_compile` 全仓 + `pyflakes` 无 undefined + `tools/smoke/regression.py` + 受影响专项；**任何判据不许为了通过而改**。

> 红线提醒（照旧）：release 一次性令牌、OCR 三态、身份严格匹配、群过滤 fail-closed、频率闸门、租户隔离、急停/接管、候选确认制——**这九条一条都不能因为修 bug 而松动**。
