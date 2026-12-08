# 功能说明：多微信入口串行轮转值守 + 逐窗口校准

> 版本：2026-12-08　｜　状态：代码完成、回归全绿、**待真机目视验证**
> 适用：同一全能管家账号绑定多个微信 PC 客户端的场景（用户口径：串行轮转，非并行抢焦点）

---

## 1. 诉求与产品口径

| 项 | 口径 |
|---|---|
| 账号归属 | 同一账号多微信（一个 jkgj 账号绑多个微信入口，上限 10） |
| "同时"的真实语义 | **串行轮转**：每 30 秒一个入口跑一拍，用户看起来多个号都在值守，物理上同一时刻只操作一个窗口 |
| 多开窗口摆放 | 左右并排、不重叠（这是坐标隔离与逐窗口校准的前提） |
| 指定窗口方式 | 启动时/校准时**人工现场指定**，运行期锁定 hwnd；绝不自动挑窗口 |
| 交付范围 | 核心骨架 + 探针 + GUI 入口 + 逐窗口校准；真机目视由用户本人完成 |

**为什么不并行**：一块屏幕、一个鼠标、一个前台窗口。两个代理并行会抢焦点、点错窗口——正是 2026-12-08 用户实测的"闪烁卡死"。

---

## 2. 核心能力

1. **多号自动轮转**：绑定 ≥2 个微信入口后，点现有的「启动全面代理」按钮即自动进入多号轮转，无需单独入口。
2. **逐入口隔离**：每个微信入口有独立的 `AutoChatLoop` / `WechatAgent` 实例，各自维护读屏区域、指纹、退避、确认态、语气上下文。
3. **操作精确路由**：确认/跳过/发素材/重读等操作按 binding_id 精确投给对应号，绝不把 A 号的批准投给 B 号。
4. **逐窗口校准**：每个入口可单独现场校准坐标，按 binding_id 隔离 profile，同尺寸窗口不互相覆盖。
5. **fail-closed 全链**：未绑定、未指定窗口、窗口失效、急停/接管中，一律跳过并如实回执，不猜账号、不抓全屏、不自动重发。

---

## 3. 架构与单一真源

```
绑定真源  core/wechat_account_binding.py         binding_id ↔ 账号、label、window 特征
运行期锚点 core/wechat_entry_registry.py          binding_id ↔ 现场指定 hwnd（进程内，重启失效）
校准配置  private-core/desktop_twin/calibration.py binding_id ↔ region/list_roi/input_box/send_box
句柄定位  window._binding_locked_hwnd(binding_id) ← 锚点优先，无锚点才用 hwnd_hint
调度      full_agent._start_multi_locked() → MultiBindingWatchLoop（单线程公平轮转）
```

**关键真源规则**：

- **hwnd 单一真源**：`_binding_locked_hwnd()` 优先读运行期锚点，无锚点才退回绑定时 `hwnd_hint`。`detect()` / `window_activate.activate()` / 读屏链都经此函数，保证"读屏 A、置前 B"错位不会发生。
- **校准单一真源**：`calibration.resolve(binding_id=)` 指定入口时**只按 binding_id 精确匹配**，不按分辨率/类名猜别号的 profile；未匹配返回 None 让调用方降级，不猜。
- **静态签名不作为身份**：`window_signature`（class+title+size）在多开时两个微信完全相同，只能判"是不是同一个窗"，不能判"是哪个号"。真正区分靠人工指定的 hwnd。

**调度层说明**：

- 生产路径使用 `MultiBindingWatchLoop`（在途资产）：单后台线程轮转，`run_once()` 内置置前/接管钩子/急停/OCR 三态/身份/指纹/频率/release 令牌，闸门逐字不变；单一 `claim_agent` 互斥。
- `MultiWechatScheduler`（本轮产出的备用骨架）保留但**无生产引用**，不作为第二套调度真源；其探针用于锁定候选逻辑，不构成运行时双真源。

---

## 4. 安全红线（逐字不变）

| 红线 | 落点 |
|---|---|
| 一次一条、30s/轮硬下限 | `MultiBindingWatchLoop._poll_sec()` + `guard.MIN_INTERVAL_SEC` |
| 急停/F12/点窗接管一律暂停 | `guard.KS.allow()` 每拍检查；多号暂停不空转、不自动重发 |
| 发送待核对（OCR三态） | 发送后原文+客户落盘，真人确认才恢复；不得批量跳过 |
| 不猜账号 | 未锚定/窗口失效跳过该号；`detect(binding_id)` 多个候选 fail-closed |
| 不抓全屏冒充微信 | 所有入口无 region 时拒绝启动，明确提示逐窗口校准 |
| 坐标越界退回 | 校准 profile 的 region/input_box 必须落在当前锁定窗口 rect 内，否则退回启发式，绝不拿旧坐标点别的窗 |
| 进程内锚点 | 重启即失效（hwnd 重启会变），需重新人工指定；持久化会重新引入"猜账号" |
| 操作路由 fail-closed（2026-12-08 修复） | `MultiBindingWatchLoop._route()`：明确指定 binding_id 不在值守表→直接拒绝；多号未指定且无最后弹卡号→拒绝并要求点卡。**绝不 fallback 到第一个号**（旧实现会把 A 号授权/发送投给 B 号，红线违规） |

---

## 5. 使用说明（面向测试/用户）

1. 登录两个微信 PC 客户端，拖成**左右并排不重叠**。
2. 绑定窗给每个微信号分别点「选择微信窗口」人工指定并完成绑定。
3. 微信页 →「更多 ▾」→「⚙ 校准当前微信窗口（多开专用）」，**对每个入口各自做一次**：框选会话列表 → 验证红点（设红点阈值）→ 点输入框/发送坐标 → 保存。
   - 保存后该 profile 只对这个 binding_id 生效；另一个号必须重新校准。
4. 点「启动全面代理」（≥2 个绑定入口时自动进入多号轮转）。
5. 观察左栏：每轮只处理一个号的一条消息；点微信窗口或按 F12 随时接管。
6. 若某号窗口被关：该号跳过并提示，其它号继续，**不跳到另一个微信**。
7. 软件重启后：锚点清空，需重新执行第 2、3 步。

---

## 6. 验证结果

- 回归探针全绿：核心 14 项 **239 PASS / 0 FAIL**；本轮新增路由 fail-closed 专项 **15 PASS / 0 FAIL**。含：在途多号 17、GUI 接入 14、逐窗口校准隔离 17、显式 hwnd 锁定 21、锚点写入 12、单一 hwnd 真源 7、取句柄优先级 6、双开捕获 10、唯一窗口 28、绑定风险 18 等。
- `py_compile` 全过；两个 git 仓库精确 `git add -f` 暂存，**未 commit / push / 出包**。
- 探针覆盖"两个同尺寸窗口 profile 不串用" "锚点优先于 hwnd_hint" "锁定窗口失效 fail-closed 不跳窗" "坐标越界退回启发式" "无效 binding_id 不串号" "多号未指定不猜号"等关键红线。

**2026-12-08 架构审查补充（路由串号红线修复）**：深审发现 `MultiBindingWatchLoop._route()` 在目标入口无效/未指定时静默 fallback 到第一个号，覆盖 approve/skip/send_customer_reply/send_asset_for 四类操作——多开下会把 A 号授权或真实发送投到 B 号微信。红探针复现 9 FAIL，修复后 15 PASS；单号未指定仍兼容投唯一号、有确认卡仍按卡精确回投，既有语义零回退。排查同时确认 guard 急停读失败 fail-closed、两把锁无 ABBA 反转、各 loop 状态实例级隔离——均无需改动。

---

## 7. 已知限制与待办

| 限制 | 说明 / 责任方 |
|---|---|
| 真机目视未做 | 两微信交替值守是否串号、F12 急停、窗口关闭跳过——需用户本人登录真实账号目视确认 |
| 发送坐标靠现场校准 | 代码只保证隔离与越界退回，不保证坐标本身准确；必须逐窗口现场框选 |
| 锚点重启失效 | 设计如此，重启后需重新指定窗口；切勿为省事改回持久化（会重新引入猜账号） |
| 单窗口路径不变 | 0/1 个绑定入口仍走原 `FullAgentController` 单号路径，行为逐字不变 |
| 未出包 | 交付到 git 暂存区，发布/安装待单独决策 |

---

## 8. 变更文件清单

**主仓（H:/ooa）**
- `core/wechat_entry_registry.py`（新增）— 运行期 hwnd 锚定
- `ui/monitor_dock.py` — 逐窗口校准入口、锚点写入链路、取句柄优先级
- `ui/wechat_binding_dialog.py` — 绑定成功后写入锚点
- `tools/smoke/verify_wechat_{multi_gui,calib_binding,single_hwnd_source,explicit_hwnd_lock,anchor_write,hwnd_source_priority,multi_roundrobin}_1208.py`、`verify_unique_window_1205.py`

**私域仓（H:/ooa/private-core）**
- `desktop_twin/autoloop.py` — `set_explicit_hwnd` 锁定、坐标隔离、校准优先且越界退回
- `desktop_twin/window.py` — `_binding_locked_hwnd` 单一真源（锚点优先）
- `desktop_twin/window_activate.py` — 按 binding 锁定 hwnd 置前
- `desktop_twin/calibration.py` / `calibrate_wizard.py` — binding_id 维度 profile
- `desktop_twin/multi_wechat_scheduler.py` — 备用骨架（无生产引用）
- `desktop_twin/multi_binding_watch.py` — **路由 fail-closed 修复**（`_route()` 不再 fallback 第一个号；`describe()` 声明 `binding_route_fail_closed`）

**路由修复探针（主仓）**
- `tools/smoke/verify_wechat_route_failclosed_1208.py`（新增）— 15 项：无效 binding_id 四类操作拒绝、多号无卡不猜号、有卡精确回投、单号兼容、控制器层透传

> 备份：`_backup_autoloop_multiframe_20261208_173557/`
