# LLM 对话异步化改造方案（2026-12-07，结论：不需要做）

## 状态：经核实，原瓶颈判断有误，本方案不实施

> 🔴 **2026-12-07 更正**：本文初稿判断"gunicorn 无 monkey patch、urllib 同步阻塞 worker"是**错误的**。
> 经查 gunicorn 源码 `GeventWorker.patch()` 内部调用 `monkey.patch_all()`，且在 worker 初始化时执行；
> 运行时实测 `monkey.patch_all()` 后 `socket.socket.__module__` 从 `socket` 变为 `gevent._socket3`。
> 因此生产环境所有 socket IO（urllib/requests/PyMySQL）**已是协作式**，`/llm/chat` 等上游时不独占 worker，
> gevent 会在等待期调度其它请求。**基于错误前提的"异步化改造"不成立，不实施。**

---

## 一、为什么最初以为它是瓶颈（已推翻）

初稿观察：`/api/ooa/llm/chat` 端到端同步——预留积分 → `urllib.request.urlopen` 调上游 → 按 usage 结算 → 返回；上游 p50≈1.07s、p95≈2.24s。

初稿据此推断"同步调用独占 worker，2 worker 下第 3 个请求排队"。**该推断错误**，原因：

| 初稿假设 | 实测真相 |
| --- | --- |
| gevent worker 未 monkey patch | gunicorn `GeventWorker.patch()` 自动 `monkey.patch_all()` |
| urllib 真阻塞，独占 worker | socket 已换成 `gevent._socket3`，等上游时 yield 给其它协程 |
| 2 worker = 最多 2 并发对话 | 单 worker 可并发处理多个等待中的 IO 请求 |
| LLM 是全系统最紧瓶颈 | 真实 LLM 调用仅 25 次、0.6 rps，远未触瓶颈 |

**结论**：LLM 同步写法在当前 gevent 架构下并不构成吞吐瓶颈。真正的架构瓶颈另有所指（见容量评估文档 2026-12-07 更新版）。

---

## 附：为何保留本文

保留以记录这次技术核查的结论与纠错过程，避免后续再基于"无 monkey patch"的错误前提立项。`docs/CAPACITY-ASSESSMENT-20261207.md` 已同步更正。

## 二、改造目标与不可回退边界

### 目标
把"请求期间独占 worker 等上游"改成"提交后立即释放 worker，后台完成上游调用与结算"，提高并发对话吞吐。

### 不可回退的红线（照抄现有判据）
1. **不重复扣费**：同一 `reservation_id` 只能结算一次；幂等由 usage 表唯一约束 + `status` 状态机保证。
2. **不假成功**：上游未成功返回内容前，绝不能回 `success=true`；空内容/异常按现有逻辑按实结算或释放预留。
3. **余额不为负**：沿用 `_charge_reservation` 的 `max(0, balance-cost)` + shortfall 审计。
4. **身份严格匹配**：任务只认 JWT `sub` 派生的 user_id；异步任务结果只能回给本人。
5. **取消/急停有效**：用户取消或切账号时，在途 LLM 任务必须能被识别且不误结算。
6. **不泄露服务端凭据**：provider Key/base_url 只在服务端，异步任务同样不下发。

---

## 三、候选方案对比

| 方案 | 做法 | 优点 | 风险 | 结论 |
| --- | --- | --- | --- | --- |
| A. gevent monkey patch | 入口 `monkey.patch_all()` 让 urllib 变协作式 | 改动最小 | 全局改写 socket/ssl，影响所有模块；需全量回归；对 CPU 密集段无益 | 可作为低风险前置，但 alone 不够 |
| B. 服务端任务队列 + 轮询 | 新增 `/llm/chat/submit` 与 `/llm/chat/result`；上游调用丢 celery，worker 立即返回 job_id；客户端轮询 | 彻底释放 web worker；复用现有 celery | 客户端契约变更；要新建任务表、状态机、超时/取消；资金幂等跨进程 | 收益最大，改动最大 |
| C. 线程池 + 长轮询 | web 进程内起有界线程池跑上游，请求在池内等待 | 不改客户端契约 | 池满仍排队；进程重启丢任务；GIL 下收益有限 | 过渡方案 |

**推荐**：先做 A（gevent patch + 全量回归）作为低风险止血；确认收益不足再做 B。B 是彻底方案，但要显式立项。

---

## 四、方案 B 详细契约（若立项）

### 服务端新增

- `POST /api/ooa/llm/chat/submit`
  - 入参：现有 `/chat` 的 messages/model_key/feature/max_tokens，外加客户端 `idempotency_key`（uuid）。
  - 行为：鉴权 → 预留积分（复用 `_ensure_account` 与预留逻辑）→ 生成 `job_id` → 写 `ooa_llm_chat_jobs(user_id, job_id, reservation_id, status=pending, idempotency_key, created_at)` → **立即返回** `{job_id, reservation_id, estimated_credits}`，不调用上游。
  - 幂等：同一 `(user_id, idempotency_key)` 唯一，重复提交返回同一 job_id，不重复预留。
- `GET /api/ooa/llm/chat/result?job_id=`
  - 行为：只查本人 job；`pending/running` 返回 `{status}` 无 content；`done` 返回 `{status, content, credits, balance, prompt_tokens, completion_tokens}`；`failed` 返回真实原因。
  - 绝不伪造：未 done 时 content 字段缺失，不返回空串冒充。
- 后台 worker（celery）：取 job → 调上游 → 成功按真实 usage 结算（复用 `_settle_reservation`）→ 写回结果；异常/空内容按现有分支释放或按实结算；更新 job 状态。
- 超时与取消：`job` 超过 TTL（建议 10 分钟，与 `RESERVE_TTL_MINUTES` 对齐）由清理任务置 failed + 释放预留；用户取消需新增 `POST /chat/cancel`（仅 pending 可取消）。

### 客户端改动

- `core/jkgj_api_client.py`：新增 `contract_llm_chat_submit` / `contract_llm_chat_result`。
- `gateway/llm_gateway.py`：账号云端分支改为 submit → 轮询 result（有界次数 + 间隔 + 超时抛错），拿到 done 才返回 `success=true`；`cancelled` 守卫保留。
- 契约文档 `docs/JKGJ-OOA-API-CONTRACT.md` 同步更新。

### 资金幂等（最关键）

- 一张 `ooa_llm_chat_jobs` 表，`ux(user_id, idempotency_key)` 唯一。
- 结算仍以 `reservation_id` 唯一：`_settle_reservation` 现有幂等（usage 查询 + status）继续作为最后防线，worker 崩溃重启不重复扣。
- 只有 worker 明确拿到上游成功内容且结算 ok，job 才置 `done` 并写 content；其它路径一律 failed/canceled，不写 content。

---

## 五、风险清单（实施前逐条消项）

1. **进程重启丢任务**：web 提交后 worker 未取到就重启 → job 卡 pending。需启动时扫描超 TTL pending job，释放预留并置 failed。
2. **轮询风暴**：客户端轮询过频。需服务端限频（如每 job 最快 1 次/秒）+ 客户端退避。
3. **内容体积**：content 存 DB（≤12000 字符）会增大表；考虑只存短 TTL，或存对象存储指针。
4. **取消语义**：LLM 上游调用发出后无法真正取消，只能"用户不再等待"；不能谎称已取消。需 UI 文案明确。
5. **多端一致性**：同一账号两处提交，靠 idempotency_key 区分；不同 key 各自独立任务。
6. **回归范围**：llm_fix、llm_user_usage、order_billing、account_chain、并发专项全部重跑；生产用一次性探针账号验证幂等与不透支。

---

## 六、投入产出判断

- 收益：彻底方案 B 可把并发 LLM 对话能力从 10–20 提到接近 worker 池/celery 并发上限（受上游 API 限流约束）。
- 成本：跨端契约变更 + 新表 + 状态机 + 全量回归 + 生产灰度，属于一次中型项目。
- 前置条件：**先完成扩容第 1 项（加内存、worker 提到 4）**；否则即便异步化，4 个 worker 也不够，收益被硬件吃掉。
- 决策建议：当前真实 LLM 调用仅 25 次、峰值 0.6 rps，**离瓶颈很远**。在用户量起来之前，优先做 A（gevent patch）作为低成本止血；B 作为用户量突破 20 并发对话后的立项项。

---

## 附：本轮未做

未改任何服务端/客户端代码、未建表、未上生产。本文仅为方案评估。

---

## ⚠️ 以下第三、四、五节基于错误前提，已作废（保留仅作历史记录）

因 gunicorn gevent worker 已自动 `monkey.patch_all()`（见文首更正），socket IO 本就协作式，
"提交任务+轮询"的方案 B 不再有吞吐收益，反而引入资金幂等跨进程、客户端契约变更、
进程重启丢任务等重大风险。**结论：不实施 LLM 异步化。** 第三、四、五节的契约设计与风险清单
在"无 monkey patch"假设下成立，在真实架构下不成立，请勿据此立项。
