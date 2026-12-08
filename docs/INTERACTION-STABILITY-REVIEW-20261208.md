# 互动执行链稳定性审查（2026-12-08）

> 目标：找出**运行时才会暴露**的执行缺陷，确保评论/私信/点赞/关注任务级授权稳定运行。
> 方法：静态审查 + 纯逻辑复现（不启动真浏览器、不发真实互动）。
> 范围：`lead_workbench.interact_plan` → `EngagementSkill.run/publish` → `_run_browser` → `_verify_submit`。

---

## 0. 结论

发现并修复 **11 个真实缺陷**，其中 2 个会直接导致错误结果（假成功、任务大部分失败），
3 个属于"真机才会暴露但代码层可先加固"的回读、崩溃自愈、频控提示问题，
另 1 个是用户明确纠正的**生产力设计问题**：逐目标重开浏览器不符合真人连续劳作。
全部修复后有**专门的稳定性自检 50/50**，且 8 套既有回归全绿。

---

## 1. 缺陷清单与修复

| # | 严重度 | 缺陷 | 复现证据 | 修复 |
|---|---|---|---|---|
| D1 | **P0** | 任务级授权 10 个目标，默认频控 3次/60s 导致第 4 个起全部 `rate_limited` | 实测 `[True,True,True,False,...]` | 工作台注入 `rate_config(max_per_minute=len(items))` + **独立频控桶** `{action}_task{N}` |
| D2 | **P0** | `"success": bool(verify.success) if submitted else True` 会把提交失败/校验异常误标为**假成功** | 代码审查：异常路径 submitted=False → success=True | 引入 `final_success` 显式判定：只读=True；轻互动需 done+提交+验证；发布类需提交+验证 |
| D3 | P1 | 决策器 12 步未输出 done 时静默继续，可能没点到却算完成 | 代码审查 | 记录 `reached_done`，轻互动成功判据必须含它 |
| D4 | P1 | 工作台 tenant 与核心归一化后的 tenant 不一致会串用频控/草稿 scope | 代码审查 | 执行前核对 `skill.tenant_id`，不一致立即停止并报错 |
| D5 | P2 | 确认闸错误文案硬编码"点赞/关注"，评论/私信显示错误 | 代码审查 | 改用 `ACTION_LABEL.get(action)` 动态生成 |
| D6 | P1 | 轻互动点击失败后继续下一步，可能错点/重复点 | 代码审查 | 轻互动动作异常立即 `break` |
| D7 | P1 | `run()` 中 `prepare()` 在 try 外抛 `EngagementBlocked` 未捕获 | 代码审查 | prepare 纳入 try，返回结构化错误回执 |
| D8 | P1 | `INTERACTION_HINTS` 只有 6 个词，按钮已变"已赞/已关注"但文案不同就报未验证；成功率被低估 | 代码审查 | 词表扩充到 18 个平台常见写法；新增 `_button_state_hit()` 读 aria-pressed/title/class 做**降级验证**，并在回执标 `verified_by` |
| D9 | P1 | 页面崩溃/失联会笼统 `browser_failed`；profile 被占用也不给具体提示；登录墙/验证码没阻断 | 代码审查 + 既有登录感知真源 | 新增 `_profile_available()`、`_ensure_page()` 截图+一次 reload 自愈、`_login_gate()` 交真人；点击后失联**不重载续跑**，避免重复提交；`profile_busy` 结构化 |
| D10 | P2 | 工作台只透出 `rate_limited`，用户不知道等多久、重试哪些目标 | 代码审查 | 汇总命中频控目标数/URL，给出"等待约 N 秒后仅重试这些目标"的可执行提示 |
| D11 | **P0（生产力）** | 逐目标 `run()` 每个都重开浏览器/重新导航，且提示词写"点完立即停止、不连续操作其他对象"——用户真人一分钟能点好几次，这等于把 Automation 做成手动 | 用户明确纠正 | 新增 `run_interaction_batch()` + `_run_browser_batch()`：一次授权、单会话、按固定真人节奏连续处理≤10目标；单目标不重复点，任务内连续多目标；默认 2 秒/目标（约 30/分钟） |

**另外发现**：频控文件按 scope+action 持久化累加，测试/重试会污染后续运行（D1 复现时 10 次全 False 就是历史记录导致）。用独立频控桶解决——**不改 scope，只改频控文件名**，登录态/草稿/回执隔离不受影响。

---

## 2. 关键修复细节

### D1 独立频控桶（最重要的稳定性修复）

```python
# 工作台
rate = {"max_per_minute": len(items), "window_seconds": 60}
bucket = f"{interaction}_task{len(items)}"   # 如 like_task10
skill = EngagementSkill(tenant_id=..., rate_config=rate, rate_bucket=bucket)

# 核心 _rate_gate
bucket = self.rate_bucket or action
f = RATE_DIR / self.scope / f"{bucket}_{platform}.jsonl"
```

效果：
- 手动单次互动仍走原桶（3次/60s），不受任务影响；
- 任务级授权走独立桶，上限=清单目标数，节奏由工作台 `min_interval`（≥1s）控制；
- 重试同一任务会累积计数，仍有上限保护，不是无限放行；
- 不伪造指纹、不轮换 IP、不随机间隔规避——仍是真人式串行点击。

### D2 假成功修复

```python
if action in NON_PUBLISH_ACTIONS:
    final_success = True                       # 只读：观察完成即可
elif action in INTERACTION_ACTIONS:
    final_success = bool(reached_done and submitted and verify.get("success"))
else:
    final_success = bool(submitted and verify.get("success"))
```

这是"接口成功≠送达"原则在轻互动上的落实：**点了不等于成功，必须回读到状态变化**。

### D8 状态回读降级判据

```python
# 强证据：正文/站点配置命中
hit_text = [h for h in INTERACTION_HINTS if h in body]
# 降级证据：按钮 aria-pressed / title / class 已是"已赞/已关注"状态
state_hit = self._button_state_hit(page, action)
verified = bool(hit_text or hit_url or state_hit["hit"])
return {"success": verified, "verified_by": "text|url|button_state|none", ...}
```

普通"点赞/关注"按钮不算成功；失败/验证码文案直接排除。**降级证据不等于放宽**：
没有状态时仍如实报"未验证，请勿重复点击"。

### D9 崩溃自愈与真人闸门

- 执行前探测 profile 目录可写，`profile_lock` 被占用返回 `profile_busy`；
- 页面失联先写 `{draft_id}.crash.png`，再尝试一次 reload/新 page；
- **点击/提交后失联不再自动重载续跑**，只停下交人工核对，避免重复点赞/重复提交；
- 登录墙、登录 URL、验证码/安全验证文案一律 `login_required`，不代登录、不绕验证码。

### D10 频控提示

工作台把 `error_code=rate_limited` 汇总成 `rate_limited{count,targets,message}`，
明确等待时长和重试范围；不提供自动重试、不改成群发。

### D11 真人式连续生产力（用户口径修正）

```python
# 核心：一次会话，连续目标
for idx, (draft, auth) in enumerate(items):
    evidence, page = self._run_one_in_session(page, ctx, draft, auth, human_confirmed)
    if idx < len(items) - 1:
        page.wait_for_timeout(int(cadence_seconds * 1000))   # 固定节流，不随机

# 工作台：写一次内容，批量复用
out = skill.run_interaction_batch(
    interaction, platform, items, content=user_content,
    human_confirmed=True, cadence_seconds=self.min_interval)
```

修正口径：
- **单目标不重复点**（防重复点赞/重复提交）；
- **任务内连续多目标**（真人式连续劳作，生产力高于逐条手点）；
- 生产力来源是不重开浏览器、不逐条弹窗、不疲劳漏条，不是无限提速；
- 速度上限是可解释的真人节奏（默认 2 秒/目标，1~30 秒可配），不随机规避、不群控。

---

## 3. 验证

| 自检 | 结果 | 说明 |
|---|---|---|
| `verify_interaction_stability_1208.py` | **50 PASS / 0 FAIL** | 本次扩充，逐条验证 D1~D11 |
| `verify_social_interact_1208.py` | **22 PASS / 0 FAIL** | 轻互动核心 |
| `verify_lead_workbench_1208.py` | **57 PASS / 0 FAIL** | 工作台（批量节奏契约） |
| `verify_douyin_video_cards_1207.py` | **67 PASS / 0 FAIL** | 抖音长任务回归 |
| `verify_borrowed_plugins_1208.py` | **28 PASS / 0 FAIL** | 借鉴插件 |
| `verify_agent_constitution_1207.py` | PASS | 宪法单一真源 |
| `verify_plugin_install_security_1206.py` | **14 PASS / 0 FAIL** | 插件安全 |
| `verify_login_autosense_1208.py` | **20 PASS / 0 FAIL** | 登录翻转判据 |
| `verify_login_autosense_wiring_1208.py` | **13 PASS / 0 FAIL** | 登录感知接线 |

全部 `py_compile` 通过。备份：`gateway/engagement_skill.py.bak_stability_1208`、
`gateway/engagement_skill.py.bak_stab_harden_1208`、
`plugins/tools/lead_workbench/main.py.bak_stability_1208`、
`plugins/tools/lead_workbench/main.py.bak_stab_harden_1208`、
`tools/smoke/verify_interaction_stability_1208.py.bak_stab_harden_1208`、
`docs/INTERACTION-STABILITY-REVIEW-20261208.md.bak_stab_harden_1208`，
以及批量口径改造备份 `*.bak_batch_cadence_1208`。

---

## 4. 仍需真机确认的事项（离屏无法覆盖）

1. **状态回读词表仍需真机采样**：已扩到 18 个常见写法 + 按钮状态降级判据，
   但各平台改版快；读不到仍会如实报"未验证"，不会谎报成功。真机采样后继续补词表。
2. **浏览器崩溃/OOM 的触发频率**：代码层已加截图 + 一次 reload 自愈；
   点击后失联已改为停止而非续跑。是否频繁触发仍需真机长循环观察。
3. **登录态持久化**：`profile_lock` 与 `profile_dir` 按 scope 隔离，
   执行前新增可写探测；任务级授权连续执行时 profile 是否稳定复用，仍需真机验证。
4. **频控提示的 UI 呈现**：工作台已生成 `rate_limited{count,targets,message}`，
   左侧对话/结果卡如何高亮展示需后续接 UI；Agent 不会自动重试。

**相关文档**：[社交互动能力](SOCIAL-INTERACT-CAPABILITY-20261208.md) ·
[不可协商的红线](COMPLIANCE-REDLINES.md)
