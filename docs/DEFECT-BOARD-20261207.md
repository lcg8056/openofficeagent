# 运行缺陷黑板报 · 第 1 期（2026-12-07 19:0x）

> **报送对象**：WB（WorkBuddy）　**来源**：OOA 当前工作树（19:00 快照）+ 真实运行日志（`app.log` 38,930 行 / `runtime_events.jsonl` 325 条）
> **口径**：只列**已复现或已用日志/实测证实**的运行缺陷；架构问题不进本板。修复一律**只收紧、不放宽**任何闸门。
> **本报只覆盖我亲手核实的项**；四个并行深度审计（core / ui / desktop_twin / IM）回来后出「第 2 期·补充」。

---

## 头条 · 三颗必炸的雷（今天代码里还在）

### 【P0-1】首次配置向导永远弹不出来，新用户拿不到配置引导

- **位置**：`main.py:496`　`accepted = wizard.exec() == wizard.Accepted`
- **证据**：
  - 真实日志 `app.log` 2026-12-07 09:21:13：`WARNING __main__:main:495 - 配置向导启动失败（已跳过）: 'SetupWizard' object has no attribute 'Accepted'`
  - 实测：`SetupWizard(QDialog)` 实例没有 `Accepted` 属性；PyQt6 中 `hasattr(QDialog, 'Accepted') == False`，只有 `QDialog.DialogCode.Accepted`
- **触发**：首次启动或 `needs_setup()` 为真（未登录/未配置）
- **现象**：向导不弹，直接进主窗；日志一句"已跳过"；用户不知道要配什么
- **根因**：PyQt5 写法残留，且被 `except Exception` 吞掉（`main.py:505-507`），失败被记成"跳过"
- **最小修复**：
  ```python
  # main.py 顶部已导入 QApplication 等，补 QDialog
  from PyQt6.QtWidgets import QApplication, QDialog
  ...
  accepted = wizard.exec() == QDialog.DialogCode.Accepted
  ```
  同时把 `except` 里的 `logger.warning` 升级为 `runtime_status.report("degraded", "setup.wizard_failed", ...)`，不再伪装"跳过"
- **验收**：临时把 `OOA_SKIP_SETUP` 去掉、用空 `config.json` 启动 → 向导出现；点「完成」进主窗并写入配置；点「取消」日志应为"用户跳过"，不是"启动失败"

### 【P0-2】「新建任务」对话框点了没反应（入口级功能死）

- **位置**：`ui/main_window.py:5794`　`if dialog.exec() != QDialog.Accepted:`
- **证据**：实测 `hasattr(QDialog,'Accepted') == False`；**同一个文件** `main_window.py:991`、`:2868` 用的都是正确写法 `QDialog.DialogCode.Accepted` → 属漏改
- **触发**：点「新建任务/任务编排」入口
- **现象**：对话框弹一下或直接抛 `AttributeError: type object 'QDialog' has no attribute 'Accepted'`；crash_guard 记 fatal，进程活着但 composer 永不返回，**后续 `_run_agent()` 不会执行**
- **根因**：PyQt5 → PyQt6 枚举迁移漏一处
- **最小修复**：`if dialog.exec() != QDialog.DialogCode.Accepted:`
- **验收**：点「新建任务」→ 取消无副作用；填入文案 → 对话框 accepted → 走 `_show_browser_workbench()` + `_run_agent()`
- **顺手扫**：全仓 `QDialog.Accepted` 仅此 1 处；`Qt.AlignLeft` 0 处；`exec_()` 0 处 → **PyQt6 迁移就剩这一颗**

### 【P1-3】headless 的视觉兜底从未生效（NameError 被吞成"兜底异常"）

- **位置**：`run_headless.py:1144`　`("ooa_vl_%d.png" % int(time.time() * 1000))`
- **证据**：`pyflakes` 报 `undefined name 'time'`；全文件无 `import time`，`time.` 仅此 1 处
- **触发**：DOM 快照失败（`BROWSER_SNAPSHOT_JS` 抛错）且配置了 vision provider
- **现象**：进入兜底块立刻 `NameError: name 'time' is not defined`，被内层 `except Exception as ve` 捕获，打印「视觉兜底异常」→ **VL 定位这条能力从未跑通过**，但日志看着像"视觉模型失败"
- **最小修复**：文件顶部 `import time`（注意别与局部变量重名；已确认无同名局部）
- **验收**：`python -m pyflakes run_headless.py` 无 undefined；构造"快照失败 + 假 vision"单测，断言 `vpath` 生成且 `snapshot["vision_hint"]` 被写入

---

## 快讯 · 其余已证实缺陷

### 【P1-4】租户限流 `stats()` 一调就崩

- **位置**：`distributed/tenant_limiter.py:74-76`
  ```python
  "tenants": {tid: {"submit_per_min": v[0], "concurrency": v[1], ...} for tid in self.overrides},
  ```
- **证据**：`pyflakes` 报 `undefined name 'v'` ×2；且 `self.overrides` 的实际结构是 `dict[tid] -> {"submit_per_min":…, "concurrency":…}`（见 `_cfg()` / `configure()`），`v[0]` 即使定义了也是错的（dict 不能按下标）
- **触发**：`TenantLimiter.stats()` 不带 tenant 调用（监控/自检/后台页）
- **现象**：`NameError: name 'v' is not defined`；分布式队列一启用，限流指标永远拿不到
- **最小修复**：
  ```python
  "tenants": {tid: {"submit_per_min": self._cfg(tid)[0],
                    "concurrency": self._cfg(tid)[1],
                    "running": self.backend.slot_count(tid, self.slot_ttl)}
              for tid in self.overrides},
  ```
- **验收**：`TenantLimiter(MemoryBackend(), tenant_overrides={"t1": {"submit_per_min": 5}}).stats()` 返回含 `tenants.t1.submit_per_min == 5.0`

### 【P1-5】生产状态与审计被测试污染（导致"真实故障被淹没"）

- **证据（刚取的现场）**：
  - `data/runtime_events.jsonl` 共 325 条，其中 **242 条**是 `plugins.load_failed`，detail 全是 `'FakePluginManager' object has no attribute 'load_all'`，最近一条 18:57:48
  - `data/twin_guard.json`：`"source": "resume_state:test_cleanup_commander_chain_1207"`（急停/值守状态被测试脚本写成）
  - `data/desktop_agent.log`：同一分钟内多个 `session` 全部来自验证脚本
  - `data/` 顶层常驻 `twin_guard_verify*.json`、`_verify_*` 截图与 db
- **影响**：① 用户看到"插件加载失败，浏览器 Agent 不可用"其实是测试脚本；② 真 fatal 只有 18 条，被 242 条噪声压掉；③ 急停状态被测试改写 → 下次真机启动行为不可预期
- **最小修复（三件，按顺序）**：
  1. 所有 `verify_*.py / probe_*.py` 开头统一 `from core.verify_isolation import prepare; prepare()`（已有现成函数）
  2. `FakePluginManager` 补 `load_all()`（空实现返回 0）——否则每个测试都必抛
  3. `runtime_status.report(...)` 增加 `source=<脚本名>` 字段，GUI 只展示 `source in (main, agent_service, worker_service)` 的事件
- **验收**：跑任一 `tools/smoke/verify_*.py` 前后，`data/runtime_events.jsonl`、`data/twin_guard.json`、`data/desktop_agent.log` 的 mtime 与内容不变

### 【P2-6】手工核对回报未保护懒加载页

- **位置**：`ui/main_window.py:3738`（`_report_manual_check_context()` 内 `chat = self.wechat_page.chat`）——同类未保护点还有 3738/4007/4126/4192/4221/4273/4280/4334/4383/5178/6206/6224
- **触发**：值守在懒页建好之前自动恢复、或建页异常（`_scene_pages_built` 仍 False）时触发 manual-check 回报
- **现象**：`AttributeError: 'NoneType' object has no attribute 'chat'` → crash_guard fatal；用户看不到"上一条发给谁/怎么选"，但暂停状态还在
- **最小修复**：
  ```python
  page = getattr(self, "wechat_page", None)
  if page is None:
      self._ensure_scene_pages()
      page = getattr(self, "wechat_page", None)
  if page is None:
      return
  chat = page.chat
  ```
- **验收**：在 `_scene_pages_built=False` 状态下直接调 `_report_manual_check_context()`，不抛异常

---

## 已修·勿重复修（但每项要补一条回归锁）

| 项 | 旧证据 | 现状 |
|---|---|---|
| `community_page._on_drafts` 裸 list 崩 | 12-06 三次 `'list' object has no attribute 'get'` | 已按 list/dict 双形状处理（`community_page.py:2080-2092`） |
| `IMWorkbenchPage.generate_work_order` 缺失 | 12-07 12:41 建窗崩 | 已有方法 |
| `MainWindow._on_im_work_order_requested` 缺失 | 12-07 12:42 两次建窗崩 | 已接线（`main_window.py:1312`） |
| `IMWorkbenchPage.toggle_advanced` 缺失 | 12-07 13:29 两次建窗崩 | 已有方法 |
| `main_window` `workspace` NameError | 12-07 13:30 建窗崩 | 已移除该行 |
| `task_pages._live_state` 改名残留 | 12-07 16:22/16:23 两次 | 已统一 `live_state` |

## 待确认·先别动代码

| 项 | 证据 | 说明 |
|---|---|---|
| `wechat.capture_failed` ×65 | 真实 `wechat.capture_failed`，detail 一律"未找到匹配窗口；可见窗口样例：Trae CN / OOA / WorkBuddy…" | 多数是微信未启动/被多开拦截。先按 `ARCHITECTURE.md` 第十八节口径确认"最小化恢复 / 多开 fail-closed"是否按预期，再决定改不改 |
| `tools/startup_profile_1204.py` `setTimerType(int)` | 12-05 fatal，TypeError | 诊断脚本自身问题，不属于产品；要修就把 `setTimerType(0)` 改 `Qt.TimerType.PreciseTimer` |
| `main.py:501` 期待 `inject_llm_keys_from_config()` 返回个数 | 该函数已恒返回 0 | 只是日志文案失真（"本次补注入 1 个"永远不会出现），非功能缺陷 |

---

## 复现命令（都不写生产数据）

```powershell
# 三颗雷的机器判定
.venv\Scripts\python.exe -m pyflakes run_headless.py distributed/tenant_limiter.py
.venv\Scripts\python.exe -c "from PyQt6.QtWidgets import QDialog; print(hasattr(QDialog,'Accepted'))"   # 期望 False

# 真实日志取证
Select-String -Path C:\Users\Administrator\.openofficeagent\logs\app.log -Pattern '向导启动失败|QDialog.Accepted' -Encoding UTF8
```

---

## 给 WB 的处理顺序（建议）

1. **P0-1 / P0-2**：两行枚举修复（10 分钟），修完全仓再跑一遍 `pyflakes` 确认无 `QDialog.Accepted`。
2. **P1-3 / P1-4**：补 import + 修 stats 列表推导（10 分钟），各补一条纯函数单测。
3. **P1-5**：测试隔离三件（半天，但收益最大：之后所有日志都能信）。
4. **P2-6**：懒页守卫（一次性把 12 处统一成 `_chat_or_none()` 帮助函数）。
5. 修完统一跑：`py_compile` + `tools/smoke/regression.py` + 三个相关专项，**不许改判据通过**。

> 红线提醒：以上全部是"修 bug"，**不得**顺带放宽 release 令牌、OCR 三态、身份校验、频率闸门、租户隔离、急停任何一处。
