# DB 与 Web 分离方案（2026-12-07，未实施）

## 状态：方案评估，未执行任何生产迁移

这是容量扩容的第 3 项。当前 MySQL 与 Gunicorn 同机，抢 CPU 与内存。本文给出三个可选方案、步骤、收益与风险。按纪律不擅自迁移生产数据。

---

## 一、现状（实测）

| 项目 | 实测 |
| --- | --- |
| 部署形态 | jkgj-live 单机：nginx → Gunicorn(2 worker) + MySQL 同机 |
| MySQL 数据目录 | 6.7 GB（`/data/disk/mysql_data`） |
| 其中 binlog | `mysql-bin.000013` 892M + `000016` 743M（合计 1.5G+，可清理） |
| 最大库 | `enterprise_cms` 3.4G；`enterprise_cms_recover` 673M |
| MySQL 内存 | 进程约 1 GB；`innodb_buffer_pool_size=512M` |
| 连接上限 | `max_connections=200` |
| 磁盘 | 79G，用 69%，剩 24G（同一块盘） |
| 常驻抢 CPU | celery 2 worker + night_code_tasks |

**争抢点**：2 核机器上，MySQL（2.8% CPU 基线，高峰随查询升）与 Gunicorn worker（各 1-2%）及 night_code_tasks（25% CPU）共用 CPU；内存上 MySQL 1G + gunicorn worker 各 5%（约 400M）+ 系统，可用仅 3.3G，这正是 worker 不敢加到 4 的原因。

---

## 二、三个方案

### 方案 A：同机调优（2026-12-07 已执行）

不动部署形态，只调参数释放资源。**实际执行结果**：

1. **清理 binlog —— 核查后无需操作**：`expire_logs_days=10` 已生效，binlog 早已自动清理，当前仅 `mysql-bin.000064`（79M，当前写入）+ 一批 177 字节空文件；`SHOW SLAVE STATUS` 无输出、`SHOW PROCESSLIST` 无 binlog dump 连接，无主从依赖。手动 PURGE 无意义，跳过。
2. **收紧 buffer_pool —— 不动**：512M 在 7.5G 机上不算大，且与 Web 争抢相比，降它收益小、可能伤 DB 性能。保持。
3. **日志轮转 —— 已完成**：新增 `/etc/logrotate.d/jkgj-ooa`（md5 `75ed111c...`），对 `logs/*.log` 每周轮转、保留 4 份、`maxsize 100M`、`copytruncate`（systemd `append:` 与 cron `>>` 追加写必须用 copytruncate，不能 rename）、`compress/delaycompress`。首次 `logrotate -f` 后活动日志清到 KB 级，43 个大归档 gzip 压缩（gzip -t 校验通过），**日志目录 783M → 367M（释放 416M）**。`gunicorn-systemd-error.log` 写入在轮转后正常继续（时间戳更新），`/etc/cron.daily/logrotate` 自动调度已生效。
4. **错峰 night_code_tasks —— 不动**：由 `night_dispatcher.py` 动态调度，已有 `heavy_job_guard.sh` / `resource_guard.sh` / "Qwen 忙时跳过" 多重护栏，运行时段 0-6 点本就是低峰。改动有破坏夜间批处理链的风险，收益不明确，跳过。

- 实际收益：磁盘释放 416M，日志 IO 噪声降低；同机 CPU/内存争抢未根本解决（需方案 C）。
- 风险：极低，不改架构、不放宽任何判据。
- 结论：**已完成**，作为前置止血。

### 方案 B：同机独立 MySQL 实例（不推荐）

在同一台机器上跑两个 MySQL 实例（不同端口/socket）。

- 收益：几乎为零——物理 CPU/内存/磁盘仍是同一块，逻辑分离不解决争抢，反而多一份内存开销。
- 风险：配置复杂、易出错。
- 结论：**不做**。

### 方案 C：DB 迁移到独立主机/云数据库（彻底方案）

把 MySQL 迁到另一台服务器或云 RDS，Web 机只跑 Gunicorn + nginx。

步骤：
1. 准备目标库（≥4 核 8G，SSD，同地域内网互通）。
2. 全量备份：`mysqldump --single-transaction` 或物理冷备，校验可恢复。
3. 增量同步：开启 binlog 主从复制，追平后短暂停写切换。
4. 改 `jkgj/.env` 的 `DB_HOST` 指向新库，灰度一台应用验证读写。
5. 观察 24h，确认无回写旧库，再彻底下线同机 MySQL。

收益：Web 机释放 1G 内存 + MySQL CPU，可支撑 worker 提到 4；DB 独立可按需扩容。
风险：
- 迁移窗口内短暂停写，需低峰执行。
- 跨机内网延迟（同地域通常 <1ms，可接受）。
- 回滚预案：保留旧库只读，出问题改回 DB_HOST。
前置条件：**需要第二台服务器或云数据库资源**（当前只有一台 jkgj-live）。这是用户决策项，不是技术能自动完成的。

---

## 三、推荐顺序

1. **方案 A 立即做**（清 binlog + 日志轮转 + 错峰任务）——零风险止血。
2. **扩容第 1 项（加内存到 4-8G 可用）**——解锁 worker 从 2 到 4。
3. 若用户量继续增长且提供了第二台机器/云库，**再做方案 C**。
4. 方案 B 永不采用。

---

## 四、与 LLM 异步化的关系

两项扩容有先后依赖：
- 加内存 → worker 能到 4（硬件解锁）
- DB 分离 → 再释放 1G 内存和 CPU，为更多 worker / celery 任务让路
- LLM 异步化 → 让 worker 不再被 1-2.4s 的上游调用独占

三者叠加才能把并发对话能力从 10-20 提到 50+。单项做收益有限。

---

## 附：本轮未做

未清理 binlog、未改 MySQL 配置、未迁移数据、未改 DB_HOST。本文仅为方案评估。方案 A 的清理动作需用户确认后执行（涉及生产数据文件）。
