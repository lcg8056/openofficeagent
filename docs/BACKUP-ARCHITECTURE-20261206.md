# 备份体系架构设计与自清理方案（2026-12-06）

> 适用范围：生产服务器 `49.233.210.220` 上的 jkgj 业务数据、OOA 云端管控库、整站与代码包。
> 本文替代 `docs/ops/2026-11-20_backup_verification_1120.md` 中关于"备份健康"的结论——那份报告在 11-20 成立，但当前链路已退化，按本文判据重新验收。

---

## 一、现状盘点（实测，不是推测）

### 1. 三条备份链路并存且互不知情

| 链路 | 调度 | 产物 | 去向 | 问题 |
|---|---|---|---|---|
| A `backup_manager.sh all` | cron `13 3 * * *` | 本地 `/backups/YYYYMMDD/` 整站 tar + 所有库 `.sql` | 本地为主，12-06 起加 COS | 原注释误判 `/backups` 为独立盘，多次占满根分区 |
| B `/root/cos_backup.sh` | cron `30 3 * * *` | `/tmp/cos_bak/db_YYYYMMDD.sql.gz` + 周日 `www_*.tar.gz` | COS `mysql/`、`code/`，STANDARD_IA | **管道误判空 dump 为成功**；无清理 |
| C 人工上传 | 按需 | 12/4、12/5 整站包、ooa_cloud 快照 | COS `site/`、`mysql/ooa_cloud_snapshot_*` | 无统一命名/保留规则 |

### 2. COS 桶实际占用（2026-12-06 10:30）

| 前缀 | 对象数 | 容量 | 说明 |
|---|---:|---:|---|
| `site/` | 3 | 24.7 GB | 两份整站包 11.4G + 13.3G，另 1 个测试清单 |
| `code/` | 6 | 7.7 GB | 三个老代码包（11/19、11/23-test、11/29） |
| `mysql/` | 18 | 3.2 GB | 17 个日备 + 1 个 ooa_cloud 快照 |
| **合计** | **27** | **≈35.6 GB** | 无生命周期规则，只增不减 |

### 3. 硬故障证据

- `mysql/db_20261206.sql.gz` **只有 20 字节**，却被标记 `db upload ok / done rc=0`。
  根因：`if $DUMP ... | gzip -c > file` 判断的是管道末端 `gzip` 的退出码；mysqldump 失败时 gzip 仍成功，空包被当成有效备份上传。
- `mysql/db_20261204.sql.gz` 缺失；一个 `coscmd upload db_20261204` 进程已僵留 **2 天 7 小时**。
- `code/www_20261206.tar.gz` 周备 `code tar FAIL`（当天磁盘满），无人知晓。
- `/backups/.backup_status.json` 为 `ok:false / backup_failed`，告警无人消费。
- 桶级生命周期/版本控制查询返回 `AccessDenied`：当前 COS 密钥**没有桶管理权限**，只能列/传/删对象。

### 4. 我上一轮引入并已修复的缺陷

`backup_manager.sh` 的 `upload_to_cos_and_prune()` 原用 Python 字典正则解析 `coscmd info`，而生产实际输出表格：

```
   Content-Length            13270515712
```

导致 `remote_size` 永远为空 → 本地副本永远不删 → 磁盘仍会满。已改为 `awk '/Content-Length/{print $2; exit}'`，本地与生产 md5 均为 `271d8b51f98df988e52427f71c3fea5c`。

---

## 二、架构目标与不可放宽判据

1. **本地只做暂存，COS 才是主存**：任何成功上传并校验一致的本地副本必须删除；本地最多留 1 天失败残件。
2. **空备份不得入库**：上传前必须校验"大小达标 + gzip 完整 + SQL 头真实"，任一不过就不上传并告警。
3. **远端大小必须校验**：`coscmd info` 的 `Content-Length` 与本地 `stat` 一致才算上传成功；解析只认表格格式。
4. **清理默认只读**：清理器默认 dry-run，必须显式 `--apply` 才删；只处理白名单前缀 + 严格 `YYYYMMDD` 命名，其他对象一律不碰。
5. **清理有审计**：每次删除写对象 key、大小、删除原因、时间、执行者；失败写 status 与 `needs_human`。
6. **单实例**：上传与清理都要 flock，禁止并发跑同一前缀。
7. **可恢复性必须定期实证**：每月一次下载最新 db 包做 `gzip -t` + SQL 头校验，写演练记录；不凭"上传成功"推断可恢复。

---

## 三、分层架构

```
┌─ L0 本地暂存 /backups/YYYYMMDD ───────────────────────┐
│ 生成中 tar/sql；上传校验成功即删；最多留 1 天失败残件   │
│ 容量闸门：整站包生成前要求 ≥16GB 可用                   │
└──────────────────────┬────────────────────────────────┘
                       │ 上传 + Content-Length 校验
                       ▼
┌─ L1 COS 主存 ──────────────────────────────────────────┐
│ mysql/db_YYYYMMDD.sql.gz   业务库全量（日）             │
│ site/site_YYYYMMDD.tar.gz  整站灾难恢复（低频）         │
│ code/www_YYYYMMDD.tar.gz   代码快照（周）               │
│ mysql/ooa_cloud_snapshot_* 云端管控库（独立保留）       │
└──────────────────────┬────────────────────────────────┘
                       │ 应用层清理器（桶生命周期无权限）
                       ▼
┌─ L2 保留规则 ──────────────────────────────────────────┐
│ 日窗口全留 + 周日锚点延长 + 月初锚点延长；其余删除      │
│ 默认 dry-run，--apply 生效，删除写审计                  │
└──────────────────────┬────────────────────────────────┘
                       ▼
┌─ L3 可恢复性 ──────────────────────────────────────────┐
│ 月度演练：下载 → gzip -t → SQL 头 → 记录；失败告警     │
└────────────────────────────────────────────────────────┘
```

---

## 四、保留策略（三档可选，默认"均衡"）

| 前缀 | 激进（省钱） | **均衡（推荐）** | 保守（长恢复窗口） | 均衡档估算 |
|---|---|---|---|---|
| `mysql/db_*` | 7 天 | **14 天 + 周日 8 周 + 月初 6 月** | 30 天 + 周日 12 周 + 月初 12 月 | ≈28 份 / 5.4 GB |
| `site/site_*` | 最近 2 份 | **3 天 + 周日 4 周 + 月初 3 月** | 7 天 + 周日 8 周 + 月初 6 月 | ≈10 份 / 120 GB |
| `code/www_*` | 2 周 | **4 周 + 月初 3 月** | 8 周 + 月初 6 月 | ≈8 份 / 25 GB |
| `mysql/ooa_cloud_snapshot_*` | 7 天 | **30 天** | 90 天 | 30 份 / 0.1 MB |

说明：
- "周日锚点"指落在周日的对象额外保留 N 周；"月初锚点"指每月 1 日的对象额外保留 N 月。
- 整站包 11–13 GB/份是容量大头；若要进一步省钱，正道是**优化打包排除项**（日志、node_modules、ASR 依赖已在 code 包排除，site 包尚未），而不是缩短保留期。
- 以上为对象存储费用量级，均衡档约 150 GB；按低频存储单价估算每月十元级，具体以账单为准。

---

## 五、自清理机制（核心）

因桶生命周期 API 无权限，实现应用层清理器 `/root/cos_backup_retain.py`：

```bash
# 默认只读，输出"将删除/将保留"清单，不改动任何对象
/usr/bin/python3.11 /root/cos_backup_retain.py

# 显式生效
/usr/bin/python3.11 /root/cos_backup_retain.py --apply
```

关键判据：

1. **前缀白名单**：只处理 `mysql/db_`、`site/site_`、`code/www_`、`mysql/ooa_cloud_snapshot_`；命中 `manifest`、`test`、未知前缀一律跳过并计数。
2. **命名白名单**：必须从文件名解析出合法 `YYYYMMDD`；解析失败跳过并告警，绝不"猜测"删除。
3. **保留判定顺序**：日窗口 → 周日锚点 → 月初锚点 → 命中任一即保留；否则进入删除候选。
4. **两阶段**：先列全量对象并计算决策，打印报告；`--apply` 才逐个删除，删完复核剩余清单。
5. **审计**：每次运行写 `/var/log/cos_backup_retain.jsonl`，字段含 `ts/key/size/action/reason/apply`；删除失败写 `needs_human_YYYYMMDD.json`。
6. **单实例锁**：`flock -n /var/lock/cos_backup_retain.lock`，拿不到锁直接退出，不排队。
7. **失败不放大**：单个对象删除失败只记数并继续；若失败数 >0，进程退出码非 0，便于 cron 告警。

调度建议：`20 4 * * *`（在 03:13 本地备份、03:30 COS 日备之后），默认 dry-run 不方便无人值守，因此 cron 使用 `--apply`，但审计文件完整保留。

---

## 六、上传侧修复

### `/root/cos_backup.sh`

- 取消管道判断：dump 先落临时文件，`gzip -t` 校验；
- 解压后读前 200 字节，必须包含 `-- MySQL dump` 且 `grep -q 'CREATE TABLE'`；
- 最小大小阈值 10 MB（历史正常值 190–205 MB，20 字节必为坏包）；
- 上传后 `coscmd info | awk '/Content-Length/{print $2}'` 校验一致；
- 失败：不上传、删除坏临时文件、写 `needs_human`、退出码非 0；
- 清理 `/tmp/cos_bak/*.gz`、`m.cnf`、`dump.err`；处理僵留进程前先 `flock`。

### `backup_manager.sh`（12-06 已改造，继续加固）

- 已做：COS 优先、大小校验、表格解析、16GB 闸门、1 天本地保留；
- 待做：DB `.sql` 也要最小大小校验（不能只看非空）；与 B 链路合并为"同一份数据只传一次"。

---

## 七、恢复演练

每月 1 日 05:00（低峰）执行 `/root/cos_backup_restore_drill.py`：

1. 列 COS 最新 `mysql/db_*.sql.gz`，按均衡档保留规则确认它在保留期内；
2. 下载到 `/var/tmp`，`gzip -t`；
3. 解压头 200 字节，确认 `-- MySQL dump` + `CREATE TABLE`；
4. 写 `/var/log/cos_backup_drill.jsonl`，含对象 key、大小、耗时、结论；
5. 任一失败写 `needs_human`，不自动导入生产库（避免误恢复）。

---

## 八、告警与审计出口

统一写 jkgj 既有 `/www/wwwroot/jkgj/data/night_tasks/needs_human_YYYYMMDD.json`，类型：

- `backup_artifact_invalid`：空包/坏包/大小不达标
- `backup_upload_failed`：上传或远端校验失败
- `backup_cleanup_failed`：清理器删除失败
- `backup_restore_drill_failed`：月度演练失败

禁止只写日志不告警；禁止把失败标记成成功。

---

## 九、落地结果（2026-12-06 10:56 实测）

用户拍板：**均衡档 + 授权存量清理 + 应用层清理器（不申请桶权限）**。

| 项 | 状态 | 证据 |
|---|---|---|
| 修 `backup_manager.sh` COS 大小解析 | 已完成 | `awk '/Content-Length/{print $2}'`；md5 `271d8b51f98df988e52427f71c3fea5c` |
| 修 `/root/cos_backup.sh` 空包误判 | 已完成 | `PIPESTATUS` 一次性捕获 + 10MB/gzip/SQL 头/CREATE TABLE 四重校验 + 远端大小校验 |
| 代码周包膨胀根因 | 已定位并修复 | `.git` 15G + `jkgj/backups` 4.6G 被误打包；改源码快照（排除 .git/backups/logs/data/venv），加 2GB 膨胀闸门 |
| 暂存目录 | 已修复 | `/tmp` 3.8G tmpfs → `/var/tmp/cos_bak`（根分区） |
| 僵留上传进程 | 已清理 | kill PID 654903（僵留 2 天 7 小时的 db_20261204 上传） |
| `cos_backup_retain.py` | 已部署 | 默认 dry-run；`--apply` 才删；前缀+日期白名单；审计 `/var/log/cos_backup_retain.jsonl` |
| 存量清理 | 已执行 | 删除 7 个对象（3 个过期 db、2 个老代码包、20 字节坏包、用户点名的 12/4 整站包），全部成功 |
| 调度 | 已接入 | `20 4 * * *` 清理；`0 5 1 * *` 恢复演练；crontab 备份 `/root/crontab.bak_1206_before_backup_architecture` |
| 恢复演练 | 已通过 | 下载 `mysql/db_20261206.sql.gz`（204,009,955 B）→ gzip → SQL 头 → CREATE TABLE，4.43s，未导入生产库 |
| 12/6 数据库备份 | 已补回 | 旧 20 字节坏包已删，新包 204,009,955 B 上传并校验一致 |

**稳态实测**：

- COS 对象：27 → 21；容量：约 35.6 GB → 约 19.0 GB（`site/` 2 个 13.3 GB、`code/` 4 个 2.9 GB、`mysql/` 15 个 2.8 GB）。
- 清理器复跑 dry-run：待删 0，说明保留规则进入稳态。
- 根分区：56G/79G 已用，可用 20G（75%）；`/tmp` 144M/3.8G。
- 源码快照排除规则实测：未压缩 638,914,560 B（≈639 MB），压缩后预计 150–250 MB，远低于 2GB 膨胀闸门；全脚本 `bash -n` / `py_compile` 均通过。

**过程中发现并处理的自身缺陷**（如实记录）：

1. 清理器初版正则要求日期在文件名开头，导致 27 个对象全部 `skip_unknown`；改为按前缀剥离后解析。
2. `cos_backup.sh` 首版 `set -u` 下 `${PIPESTATUS[1]}` unbound；第二次赋值又重置了 PIPESTATUS；改为 `PIPE_RCS=("${PIPESTATUS[@]}")` 一次性捕获。
3. 恢复演练首版用了 `LocalFilePath=` 参数，SDK 实际要求 `DestFilePath=`；已修正。
4. 上述三次失败产生的 1 条 `needs_human` 告警已归档到 `archive/needs_human_20261206_drill_selftest_resolved.json`，未静默删除。

---

## 十、拍板结论

1. **保留档位**：均衡。
2. **存量对象清理**：授权，且已执行完成。
3. **清理实现**：应用层清理器为唯一手段；本次不申请 COS 桶生命周期权限。
   - 若将来拿到桶管理权限，可切原生生命周期；届时 `cos_backup_retain.py` 可退化为核对器，但判据（白名单、审计、失败告警）不得放宽。
