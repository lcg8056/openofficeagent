# 互动执行链稳定性审查（2026-12-08）

> 目标：找出**运行时才会暴露**的执行缺陷，确保评论/私信/点赞/关注任务级授权稳定运行。
> 方法：静态审查 + 纯逻辑复现（不启动真浏览器、不发真实互动）。
> 范围：`lead_workbench.interact_plan` → `EngagementSkill.run/publish` → `_run_browser` → `_verify_submit`。

---

## 0. 结论

发现并修复 **7 个真实缺陷**，其中 2 个会直接导致错误结果（假成功、任务大部分失败）。
全部修复后有**专门的稳定性自检 23/23**，且 5 套既有回归全绿。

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

---

## 3. 验证

| 自检 | 结果 | 说明 |
|---|---|---|
| `verify_interaction_stability_1208.py` | **23 PASS / 0 FAIL** | 本次新增，逐条验证 D1~D7 |
| `verify_social_interact_1208.py` | **22 PASS / 0 FAIL** | 轻互动核心 |
| `verify_lead_workbench_1208.py` | **49 PASS / 0 FAIL** | 工作台 |
| `verify_douyin_video_cards_1207.py` | **67 PASS / 0 FAIL** | 抖音长任务回归 |
| `verify_agent_constitution_1207.py` | PASS | 宪法单一真源 |
| `verify_plugin_install_security_1206.py` | **14 PASS / 0 FAIL** | 插件安全 |

全部 `py_compile` 通过。备份：`gateway/engagement_skill.py.bak_stability_1208`、
`plugins/tools/lead_workbench/main.py.bak_stability_1208`。

---

## 4. 仍需真机确认的事项（离屏无法覆盖）

1. **状态回读准确率**：`INTERACTION_HINTS`（已点赞/已关注/互相关注/已取消）是否覆盖目标平台
   实际文案。读不到会 correctly 报"未验证"，但会让成功率偏低——需真机采样后补充词表。
2. **浏览器崩溃/OOM**：`_run_browser` 已有截图+reload 自愈机制（在 browser_engine），
   但互动任务的长循环是否触发需真机观察。
3. **登录态持久化**：`profile_lock` 与 `profile_dir` 按 scope 隔离；任务级授权连续执行时
   profile 是否稳定复用，需真机验证。
4. **频控桶累积后的用户提示**：同一任务重试被频控挡时，`error_code=rate_limited`
   已透出到工作台结果，但 UI 层如何展示需后续接。

**相关文档**：[社交互动能力](SOCIAL-INTERACT-CAPABILITY-20261208.md) ·
[不可协商的红线](COMPLIANCE-REDLINES.md)
