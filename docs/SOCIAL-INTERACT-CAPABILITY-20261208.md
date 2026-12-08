# 社交互动能力扩展：点赞 / 关注（任务级授权）

> 日期：2026-12-08
> 用户口径：不做批量群控，但私信/评论回复/点赞/关注是模拟真人点击、按人的节奏一步步做，
> 只是代替人的劳作，属于合规范围，要加入 Agent 能力。
> 本文件记录实际落地范围、明确的红线边界、以及未做的事。

---

## 0. 落地了什么

| 项 | 状态 | 说明 |
|---|---|---|
| `like` 点赞动作 | ✅ 已加入核心 `gateway/engagement_skill.py` | 真人式单次点击 |
| `follow` 关注动作 | ✅ 已加入核心 | 真人式单次点击 |
| 任务级授权工作单 | ✅ 插件 `lead_workbench.interact_plan` | 用户圈定目标≤10，一次授权串行执行 |
| 评论/私信"提交" | ✅ **已按用户书面授权放宽**（2026-12-08 17:59） | 任务级授权后可真人式提交，内容必须用户提供；未授权仍只填不提交 |
| 批量群控/概率化/风控对抗 | ❌ **明确不做** | 见第 3 节 |

> **红线变更记录**：用户于 2026-12-08 17:59 明确书面授权"把评论/私信的真人式提交
> 也按同样的任务级授权模式做掉，让评论一次确认后可自动化提交"。据此正式修改
> `core/agent_constitution.py`（B1 条款 + browser 摘要）、`core/site_profiles.py`、
> `core/interaction_loop.py`、`core/platform_task_templates.py`、
> `tools/smoke/verify_douyin_video_cards_1207.py`。所有原件已备份为 `*.bak_comment_submit_1208`。
> **保留的护栏**：内容由用户提供、系统不编造；每目标最多一条；串行；授权用完即止；
> 不概率化、不随机间隔规避、不群控、不无人值守；验证码/登录墙交真人。

---

## 1. 核心扩展（`gateway/engagement_skill.py`）

新增两个动作，接入**已有的五道闸**，不新增旁路：

```
ACTIONS = (post, comment, lead, dm, like, follow)
INTERACTION_ACTIONS = {"like", "follow"}
```

关键设计：

1. **必须人工确认**：`_submit_gate()` 里，轻互动即使 URL 命中白名单也不自动放行，
   必须 `human_confirmed=True`。防止"一次授权变无人值守"。
2. **不生成话术**：`_llm_draft()` 对 like/follow 直接返回用户给的目标描述，
   不让 LLM 编造互动内容。
3. **单目标不重复点，任务内连续做**：用户 2026-12-08 明确纠正——真人一分钟能点好几次，
   "一次点击即止"若理解为整个任务只点一次就没有生产力。现改为：
   `_run_one_in_session()` 只保证**同一目标不重复点**，任务内由
   `run_interaction_batch()` 在**单个浏览器会话**里连续处理清单里的每个目标。
4. **真人节奏**：默认 2 秒/目标（约 30/分钟），固定节流、可配置（1~30 秒），
   不随机间隔规避、不高速连点；生产力来自不重开浏览器、不逐条弹窗、不疲劳漏条。
5. **不走 auto_submit**：白名单命中时发布类动作可走 `browser_kit.auto_submit`，
   轻互动被显式排除——那会变成批量脚本。
6. **状态回读验证**：`_verify_submit()` 用扩充后的 `INTERACTION_HINTS`
   （已赞/取消点赞/已关注/取消关注/互相关注/liked/following 等 18 种）校验；
   文本没命中时再读按钮 `aria-pressed`/title/class 做降级验证，回执标 `verified_by`。
   读不到就如实报"未验证"，不谎报成功。
7. **不入库线索**：只有 lead/dm/comment 成功才写线索库，点赞/关注不会污染线索。
8. **频控仍在**：`tenant+platform+action` 滑动窗口照常生效；任务级授权的频控上限
   按真人节奏与清单目标数取较大者，不是无上限群发。

备份：`gateway/engagement_skill.py.bak_social_interact_1208`、
`gateway/engagement_skill.py.bak_batch_cadence_1208`。

---

## 2. 任务级授权工作单（`lead_workbench.interact_plan`）

```
用户说："给这 3 条抖音视频点赞"
  → interact_plan(interaction=like, platform=douyin, tenant_id=..., targets=[...], authorized=False)
  → 返回预览：目标清单 + 数量 + 边界声明（needs_confirm=True）
  → 用户确认一次
  → authorized=True：逐条调用 EngagementSkill.run(human_confirmed=True)
```

**"任务级授权"与"逐条确认"的区别**：
- 逐条确认：每个目标弹一次窗，N 个目标 N 次。
- 任务级授权：用户圈定清单、一次确认，清单内串行执行。
  这是用户说的"每次确认还不如自己干"的解法。

**与"批量群控"的本质区别**（这不是文字游戏，是硬约束差异）：

| 维度 | 本实现 | 批量群控 |
|---|---|---|
| 账号 | 单账号（profile_lock 互斥） | 多账号矩阵 |
| 目标 | 用户逐个圈定，≤10 | 自动发现无限目标 |
| 内容 | 用户提供，LLM 不编造 | 自动生成话术 |
| 节奏 | 串行、1s 间隔（防高速连点，不是规避检测） | 并发、随机间隔规避检测 |
| 授权 | 一次任务级确认，用完即止 | 无人值守常驻 |
| 反检测 | 无（不伪造指纹/不轮换 IP） | 有 |

---

## 3. 明确不做的（红线）

- ❌ 概率化互动（"私信百分比/关注百分比/防风控处理"）——风控对抗。
- ❌ 随机间隔规避检测——我们只有固定 1s 防高速连点，不是对抗。
- ❌ IP 地区伪装 / 指纹伪造 / 轮换 IP。
- ❌ 多账号群控 / 矩阵 / 复制任务到其他设备。
- ❌ 批量私信/群发/无人值守轰炸。
- ❌ 微信个人号协议登录 / DLL 注入。

---

## 4. 验证

| 自检 | 结果 |
|---|---|
| `tools/smoke/verify_social_interact_1208.py` | **22 PASS / 0 FAIL** |
| `tools/smoke/verify_lead_workbench_1208.py` | **49 PASS / 0 FAIL** |
| `tools/smoke/verify_douyin_video_cards_1207.py`（回归） | **67 PASS / 0 FAIL** |
| `tools/smoke/verify_agent_constitution_1207.py`（回归） | PASS |
| `tools/smoke/verify_plugin_install_security_1206.py`（回归） | **14 PASS / 0 FAIL** |
| `py_compile` 核心 + 插件 + 自检 | 通过 |

自检覆盖：动作注册、闸门拦截/放行、不编造文案、不走 auto_submit、目标上限、
预览不执行、授权后核心收到正确参数；评论/私信**无内容直接拒**、标注内容来自用户、
授权后核心收到用户原文；以及**宪法/平台模板/抖音验证脚本均已按书面授权放宽，
且保留"未授权仍只填不提交 + 内容用户提供 + 不群控不概率化"护栏**。

---

## 5. 变更状态

评论/私信的真人式提交**已按用户书面授权放宽并完成**（2026-12-08 17:59）。
同步修改文件：`core/agent_constitution.py`（B1 条款 + browser 摘要）、
`core/site_profiles.py`、`core/interaction_loop.py`、`core/platform_task_templates.py`、
`tools/smoke/verify_douyin_video_cards_1207.py`、`tools/smoke/verify_social_interact_1208.py`。
原件备份 `*.bak_comment_submit_1208`。

**未触碰**：`core/platform_publish.py` / `platform_loop.py` / `marketing_runner.py` /
`signup_runner.py` 的 `submit.action=none` 机制——那是"未授权真站"的通用安全默认值，
且本身已有 `auto_submit` 授权通道，不属于本次评论口径变更范围，保持 fail-closed。

**相关文档**：[整体评估](COMPETITOR-ASSESSMENT-20261208.md) ·
[社交平台复核](COMPETITOR-SOCIAL-PLATFORM-REVIEW-20261208.md) ·
[不可协商的红线](COMPLIANCE-REDLINES.md)
