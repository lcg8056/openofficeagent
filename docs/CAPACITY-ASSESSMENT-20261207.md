# OOA 容量评估与承载量级（2026-12-07 实测）

## 结论先行

当前生产部署（jkgj-live，单机 2 核 7.5G）属于"小马拉轻车"。**决定体验的不是注册用户数，而是同时并发数。**

| 维度 | 安全量级 | 说明 |
| --- | --- | --- |
| 注册账号总数 | 数千 ~ 1 万+ | 只占数据库行，不活跃零成本 |
| 同时在线（开着客户端） | 100 ~ 200 | 轻读接口可持续 10–15 rps |
| 同时活跃（正在下指令） | 30 ~ 50 | 桌面 RPA 30s/轮、1 条/轮 |
| 同时 LLM 对话 | 受 nginx 1r/s per IP 成本闸约束 | gevent 已 patch，socket IO 协作式，非worker瓶颈 |

**一句话**：放心接 100–200 人规模、其中同时对话 10–20 人；超过就该扩容。注册数几乎无上限。

**边缘限流边界（生产实测，不可放宽）**：nginx 通用动态请求按单 IP 8r/s、全站总闸 120r/s、LLM 对话按单 IP 1r/s（成本闸）。单用户正常操作远低于此；压测时多个虚拟用户共用单一 IP 会误触 429，不代表系统容量不足。

---

## 一、实测服务器配置（生产 jkgj-live）

| 项目 | 实测值 | 影响 |
| --- | --- | --- |
| CPU | 2 核 Intel Xeon 8255C @ 2.5GHz | 并发计算上限低 |
| 内存 | 7.5 GB（用 4.2G，可用 3.3G） | 制约 worker 数量 |
| 磁盘 | 79 GB，剩 24G（69%） | 日志/备份需关注增长 |
| Web 栈 | nginx → Gunicorn（gevent，**2 worker**，超时 120s） | **硬瓶颈：worker 锁死 2 个** |
| 数据库 | MySQL 同机（占内存 13.2%） | 与 gunicorn 抢 CPU/内存 |
| 常驻负载 | celery 2 worker + night_code_tasks 定时脚本 | 持续占 CPU |
| 基线 load | ~1.0（2 核约 50%） | 压测前的常态 |

`gunicorn_config.py` 注释明确：worker 上限设为 2 是"2 核 3.6G 小机，>2 worker 易 OOM"的防护，`GUNICORN_WORKERS=2` 由 systemd 环境强制。这是容量天花板的主因。

---

## 二、压测方法与数据

### 2.1 短时并发探针（2026-12-06）

`tools/smoke/probe_concurrency_1206.py`：GET `/api/ooa/me`、`/llm/quota`、`/community/boards`，并发 1/2/4/8/16/32，每档每端点 12 次。只发 GET，不测 `/llm/chat` 与任何写操作，token 只在内存。

18 档全部 200、零错误：

| 端点 | c=16 RPS / p95 | c=32 RPS / p95 |
| --- | --- | --- |
| `/api/ooa/me` | 24.1 / 491ms | 29.0 / 407ms |
| `/api/ooa/llm/quota` | 28.8 / 376ms | 26.1 / 455ms |
| `/api/ooa/community/boards` | 32.5 / 367ms | 42.4 / 274ms |

结论：轻读接口可持续 24–42 rps，p95 均 < 500ms，短时 32 并发不报错。

### 2.2 长时稳定性压测（2026-12-07）

`tools/smoke/probe_sustained_1207.py`：20 个虚拟用户 × 300 秒，每用户 think time 0.6–1.6s，贴近真实节奏。服务器侧每 15 秒采样 load、可用内存、gunicorn worker 数。

**结果（重要修正）**：

| 指标 | 实测 |
| --- | --- |
| 总请求 | 3435（302 秒，平均 11.36 rps） |
| 成功 / 429 | 2464 / 971（**28.3% 被限流**） |
| p50 / p95 / p99 | 259ms / 1309ms / 1582ms |
| 错误码 | 全部 429，无 5xx |
| 服务器 load | 0.66 – 2.11（2 核，峰值约 100%） |
| 可用内存 | 3479 – 3765 MB（波动 286MB，**无泄漏**） |
| gunicorn worker | 恒为 2，无崩溃重启 |
| MySQL 连接 | 34 / 200（17%），Threads_running=1 |

**429 根因（关键）**：不是系统容量不足，是 **nginx 边缘防护按单 IP 限流**。`0.jkgj_ddos_zones.conf` 当前生效配置：`limit_req_dry_run off`（真拦截）、通用动态请求 `rate=8r/s`、全站总闸 `rate=120r/s`、`limit_req_status 429`。压测的 20 个虚拟用户共用本机一个公网 IP，持续 >8r/s 必然触发 429；`127.0.0.1` 在白名单内可绕过。单独验证：单线程 60 次请求全 200；100 并发中 18 个 429，响应头 `Server: nginx` + `Content-Type: text/html`（非应用 JSON），确认是 nginx 层。

**结论修正**：
- 这个 8r/s 单 IP 闸门是**正确的安全配置，不放宽**。真实用户分散在不同 IP，正常操作远低于 8r/s，不受影响。
- 长时压测测到的是"单 IP 上限"，不是"系统上限"。真实系统在此负载下（load 峰值 2.11）仍稳定、无内存泄漏、无 5xx。
- **全站总闸 120r/s 才是真正的系统级 HTTP 上限**；LLM 对话另有 `rate=1r/s` 的 nginx 成本闸（按 IP）。

详细数据见 `data/sustained_probe_1207.json`。

### 2.3 生产真实流量基线

| 指标 | 实测 |
| --- | --- |
| LLM 对话累计 | 25 次 |
| `/api/ooa/me` | 约 390 次 |
| `/api/ooa/llm/quota` | 约 363 次 |
| 峰值请求率 | 约 36 请求/分钟（0.6 rps） |
| `/llm/chat` 服务端耗时 | p50 ≈ 1.07s，p95 ≈ 2.24s |

真实流量离容量上限有两个数量级距离。

### 2.4 零成本架构优化（2026-12-07 00:4x 已生产）

用户纠偏："所有增加机器增加成本的优化项都不考虑……从我们整体架构上做优化"。据此不改限流、不加机器、不迁 DB、不做异步化，只消除架构层无效查询：

1. `_plan_code()` 原为取一个 `plan_code` 字段调用 `MembershipService.get_user_overview()`；该方法内部还要查两个 deposit 余额、`remaining_deals`、4 个 `can_xxx` 权益、2 个 memory 权限（10+ 次查询）。改为 `MembershipService.get_user_membership()`——它已有 30s LRU 缓存且直接带 `plan_code`，真源不变、不可用时仍 fail-closed。缓存命中 0 次查询、未命中 1 次，替代原来的 10+ 次。
2. `/api/ooa/llm/quota` 原本两次调用 `_usage_totals()` 分别扫描今日与本月；合并为 `_usage_totals_pair()` 一次条件聚合，表、过滤条件、口径完全一致，`today_since` 晚于 `month_since` 保证今日行必然计入本月。

生产闭环证据：

| 项 | 结果 |
| --- | --- |
| 备份 | `/www/wwwroot/jkgj/data/ops/backups/ooa_arch_opt_20261207_004235/ooa_llm_api.py` |
| 补丁 | 基于生产原版精确 4 处替换；保留生产领先修复 `biz_status_map`、`granted < 0 or old < 0`、`grant_month=:period WHERE user_id`，禁整文件覆盖 |
| 编译/重载 | 远端 `py_compile` OK；`systemctl reload jkgj.service` 后 `active` |
| 等价性验收 | `tools/smoke/verify_arch_opt_1207.py` 15/15 PASS；API uid=1349 返回 `plan_code=free / used_today=0 / used_month=16`，DB 直查同为 `free / 0 / 16` |
| 部署后探针 | 只读并发探针 18 档 216/216 全 200；`/llm/quota` c=32 p95 350.9ms；`healthz=200`；近 10 分钟无 traceback/error |

未放宽任何限流、资金或权益判据；未增加机器与成本。生产与本地暂存均已清理。

> 补充核对（00:4x）：当前 `ps` 实际 gunicorn worker=2；`/etc/systemd/system/jkgj.service.d/workers.conf` 已设为 4，但运行中的 master 仍持有旧环境值 2，`reload` 会按 master 环境重建 worker。要真正启用 4 需要受控 `restart`（维护窗口另行确认），本轮未做。

---

## 三、分级承载量级的推导

| 层级 | 上限推导 |
| --- | --- |
| 注册账号 | 只写 users 表一行，登录才产生请求；不活跃用户零成本。受磁盘与账号表行数限制，数千到一万无压力。 |
| 同时在线 | 每个在线客户端周期性轻读（/me、/quota）。可持续 10–15 rps ÷ 每用户约 0.05–0.1 rps ≈ 100–200。 |
| 同时活跃 | 桌面 RPA 硬闸门：30s/轮、1 条/轮、每 Windows 会话单进程。受人工确认节奏限制，30–50 已是密集使用。 |
| 同时 LLM 对话 | gunicorn gevent worker 启动时自动 `monkey.patch_all()`，socket（urllib/requests/PyMySQL）已是 `gevent._socket3` 协作式，等上游时 yield 给其它请求，不独占 worker。**实测更正初稿的"同步阻塞"判断**。真实约束是 nginx `rate=1r/s` per IP 成本闸与上游 API 限流，非 worker 数。见 `CAPACITY-LLM-ASYNC-PLAN-20261207.md` 更正说明。 |

---

## 四、扩容顺序（收益从大到小；当前"零增成本"约束下均不执行）

1. **加内存到 4–8G 可用** → 才敢把 Gunicorn worker 从 2 提到 4，并发直接翻倍。属增成本项，当前不执行；`workers.conf` 已设为 4，但运行中的 master 仍是 2，需受控 `restart` 才生效。
2. **LLM 对话异步化 — 已核实不需要做** → gevent worker 已自动 monkey patch，socket IO 本就协作式，异步化无吞吐收益且引入资金幂等风险。见 `CAPACITY-LLM-ASYNC-PLAN-20261207.md` 更正。
3. **DB 与 Web 分离** → 方案 A 同机调优已做（日志轮转释放 416M）；独立主机属增成本，当前不执行。见 `CAPACITY-DB-SPLIT-PLAN-20261207.md`。
4. **多机 + 负载均衡** → 持续超过 16 并发、或需要异地容灾时；当前不执行。

---

## 五、产品红线（不因扩容放宽）

以下硬上限属于安全判据，扩容时不改：

- 每 Windows 登录会话只允许一个 cockpit 进程。
- 客户端 30s/轮、1 条/轮，发送 ≤ 20 条/分。
- IM 每会话 48h/5 条。
- 社区写 6 次/分、50 次/天/用户。
- 注册 10 次/天/IP（异常时 fail-open）、登录 5 次验证码/10 次锁定。
- 买卖需双方授权、身份严格匹配、逐条确认；急停/F12/点窗/切租户立即停。

---

## 六、未纳入本次评估的风险

- **代码层竞态**：社区 `_rate_ok` 仍是 COUNT 后 INSERT；同一幂等键并发可能双写。高并发正确性需在扩容前补唯一约束。
- **真实扫码付款**：充值金额单位仍需小额真实支付验证。
- **磁盘**：79G 用 69%。日志轮转已于 2026-12-07 配好（`logrotate -f` 后日志目录 783M→367M），但 binlog 与 `enterprise_cms` 库仍是主要占用，长期需关注。

---

## 附：数据文件与复现

- 短时并发探针：`tools/smoke/probe_concurrency_1206.py` → `data/concurrency_probe_1206.json`
- 长时稳定性探针：`tools/smoke/probe_sustained_1207.py` → `data/sustained_probe_1207.json`
- 限流配置：`/www/server/panel/vhost/nginx/0.jkgj_ddos_zones.conf`（生产，只读查看）

复现长时压测：

```bash
OOA_SKIP_SCENE_PACK=1 OOA_PROBE_USERS=20 OOA_PROBE_DURATION=300 \
  .venv/Scripts/python.exe tools/smoke/probe_sustained_1207.py
```

注意：从本机单一公网 IP 跑会触发 8r/s 单 IP 限流闸，出现 429 属预期；要测系统真实极限需从白名单地址（如服务器本机 127.0.0.1）发起，且不建议放宽生产限流配置。
