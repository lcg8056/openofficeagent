# 多地域 / 多用户终端 / 多终端商业化部署能力

> 🔴 口径（2026-12-07 总纲）：OOA 是**多用户终端软件**，不是 SaaS 多租户平台。
> 本文及代码中的 `tenant_id` 一律解读为**本地用户/终端隔离键**（identity.py 的设备绑定身份），
> 不含"平台方租户/订阅租户"含义。命令参数名保持不变（`bind <tenant_id>`）。

> 结论先行：这五项此前**不是完全空白，但都是散点**——硬件/系统探测只在本地模型与安装脚本里各有一段，服务端有设备与版本表但客户端没接线，网络重试只覆盖个别模块，安装指引是单机手工流程。本次把它们串成一条可验证的闭环，并补上灰度、验签、回滚、离线降级与按机型生成的安装指引。

## 一、能力地图

| # | 需求 | 落地位置 | 状态 |
|---|---|---|---|
| 1 | 用户主机硬件适配 | `core/deployment/capability.py` | CPU/架构/核数/内存/磁盘/GPU 只读探测 + `assess()` 分档 |
| 2 | 用户主机系统适配 | 同上 | Windows 版本/build/位数/运行时组件探测 + 不支持即 blocked |
| 3 | 服务器远程升级 | `core/deployment/updater.py` + `private-cloud/terminal/routes.py` + `private-cloud/rollout.py` | 检查→灰度→下载→验签→暂存→确认后应用→回滚→上报 |
| 4 | 用户网络稳定性 | `core/deployment/network.py` | 超时/退避重试/代理/镜像/断点续传/sha256/离线缓存标记 stale |
| 5 | 安装指引 | `core/deployment/guide.py` + `tools/deployment.py guide` | 按本机真实探测结果生成，缺什么写什么，不预填"已支持" |

身份与边界：`core/deployment/identity.py`（device_id / tenant_id / region），只上报管控元数据；`docs/COMPLIANCE-REDLINES.md` 的 RPA 红线不动。

## 二、终端侧怎么用

统一入口：`tools/deployment.py`（必须用项目唯一 `.venv`）。

```bash
# 1/2 硬件与系统适配：看档位、阻断项、建议
.venv\Scripts\python.exe tools/deployment.py detect

# 5 安装指引：按本机探测结果生成
.venv\Scripts\python.exe tools/deployment.py guide
.venv\Scripts\python.exe tools/deployment.py network-guide

# 多用户终端/多终端/地域身份
.venv\Scripts\python.exe tools/deployment.py identity
.venv\Scripts\python.exe tools/deployment.py bind <tenant_id>   # 显式绑定，禁止静默切换
.venv\Scripts\python.exe tools/deployment.py enroll             # 需先在应用内登录

# 4 网络
.venv\Scripts\python.exe tools/deployment.py probe
.venv\Scripts\python.exe tools/deployment.py check              # stale 状态下拒绝升级

# 3 远程升级（四步，缺一不可）
.venv\Scripts\python.exe tools/deployment.py prepare <版本>      # 下载+sha256+Ed25519，不安装
.venv\Scripts\python.exe tools/deployment.py apply --yes         # 显式确认，逐文件备份+原子替换
.venv\Scripts\python.exe tools/deployment.py rollback            # 按 manifest 恢复
.venv\Scripts\python.exe tools/deployment.py report              # 只上报版本与状态
```

配置（都在 `config.json` 的 `deployment` 节点，环境变量优先）：

| 配置 | 作用 | 环境变量 |
|---|---|---|
| `deployment.region` | 显式地域，绝不用 IP 猜 | `OOA_REGION` |
| `deployment.channel` | stable / beta | `OOA_UPDATE_CHANNEL` |
| `deployment.network.proxy` | 代理地址 | `OOA_PROXY` |
| `deployment.network.mirrors` | 地域镜像 base URL 列表 | — |
| `deployment.network.timeout/retries` | 默认 10s / 3 次（0.5/1/2s 退避） | — |
| `deployment.update_public_key` | Ed25519 验签公钥路径 | — |

## 三、升级安全闸门（不可放宽）

1. 包地址必须 HTTPS（仅 `127.0.0.1` 回环可例外），sha256 必须与服务端元数据一致；
2. **默认必须 Ed25519 验签**。没有公钥一律拒绝安装；确实需要 sha256-only 的离线部署，必须 `trust-sha256 --operator <姓名>` 显式接受风险并留痕；
3. 解压防路径穿越（zip slip），禁止覆盖升级器自身、`private-state/`、`private-core/`、`private-cloud/`、`.git/` 与 `installer/version.json`；
4. `apply` 必须 `--yes`，且终端忙时拒绝；逐文件备份写 manifest 后才替换，任何一步失败立即回滚；
5. 🔴 **热更边界（2026-12-05 纠正，旧表述"重启生效"是错的）**：冻结态 Python 从 exe 内的 PYZ 加载核心代码（`core.*`/`ui.*`/`plugins.*`/`integrations.*` 实测 18133 模块全在 PYZ），`_internal` 下的同名 `.py` 只是 datas 副本——**替换磁盘 `.py` 重启也不会生效**。因此升级通道对代码类资产（`.py/.pyc/.pyd/.dll/.exe/.so` 及 PYZ 内代码目录）fail-closed 拒绝，只有不进 PYZ 的数据文件（插件产物、知识、配置、规则、`market/`/`community/`/`docs/`）可安全热替换。核心代码变更必须走整包发布（L1 基线镜像 / L2 代码增量），不得用升级通道冒充热更。状态里的 `restart_required` 仅对数据层有意义，绝不谎报代码已生效。

## 四、服务端（private-cloud）新增内容

新增表（**不改已上线旧表语义**，`create_all` 会自动建表）：

- `device_capabilities`：终端硬件/系统画像、地域、渠道、档位；
- `upgrade_states`：升级状态与截断后的错误摘要；
- `rollout_policies`：按版本的放量比例、地域白名单、最低档位门槛。

新增/扩展接口：

- `POST /terminal/capability`：上报能力画像（客户端白名单字段）；
- `POST /terminal/upgrade/status`：上报升级状态；
- `POST /terminal/heartbeat`：返回按灰度策略过滤后的 `latest_version`，附带 `rollout` 判定；无策略=全量，向后兼容旧发布记录；
- `GET /terminal/versions/<v>/download`：增加 `signature_url`（`<download_url>.sig`）。

灰度分桶为 `sha256(device_id|version) % 100`，稳定、不随机、不按 IP；blocked 终端、地域不在白名单、档位不足一律放量排除。

**部署动作（尚未执行）**：把新表与接口发布到 `/www/wwwroot/ooa-cloud` 并重启 `ooa-cloud`；在 ops 后台写入 `rollout_policies` 记录；发布包时同时上传 `.sig` 且保证 `download_url` 与 `sha256` 正确。当前 ops 控制台**还没有灰度策略的可视化配置页**，需直接写库或用接口，这是已知缺口。

## 五、验证

```bash
.venv\Scripts\python.exe tools/smoke/verify_deployment.py
.venv\Scripts\python.exe tools/smoke/regression.py
```

`verify_deployment.py` 17 项全离线：探测分档、隐私字段、用户切换闸门、HTTPS 下载、离线 stale、版本比较、zip slip、确认闸门、无公钥拒绝、备份/原子替换/回滚、灰度门槛、云端新表、安全边界。全部用临时目录，不污染真机 `private-state`。

## 六、已知缺口（如实列出，不要当成已完成）

| 缺口 | 影响 | 建议 |
|---|---|---|
| 启动器未读取 `pending_activation.json` | 升级需重启才生效，当前靠 CLI/人工重启 | 在启动入口加一次性激活检查，不动 RPA 红线 |
| ops 后台无灰度策略 UI | 灰度需写库/接口 | 后续补管理页 |
| 无 macOS / Linux 安装包 | 探测会判 blocked，不会误装 | 有真实需求再做 |
| 无增量包/差分升级 | 每次全量下载 | 包体变大后再做 |
| 未做真实远端灰度发布 | 只验证了本地闭环与服务端纯函数 | 上线前用一台测试终端走完整链路 |
| 地域镜像具体地址未配置 | 默认只有一个 base URL | 由运维按实际网络填写 mirrors |
