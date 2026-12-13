# 云端大脑部署口径（2026-12-13）

> 定位：**云端大脑是可选增强，不是智办的必要回路。** 默认 `config.commander.closed_loop.enabled=false`
> 时，总指挥由本地 `commander_orchestrator.execute` 承担（逐步派发 + 核验 + 有界校正）；
> 即使启用外层闭环，`cloud_brain=false` 也走**零网络本地确定性降级**（`cognitive_owner=local`）。
> 未部署时对外口径只说"本地总指挥"，不宣传"云端大脑"。

## 0. 事实核查（2026-12-13 12:5x，公网实测）

先区分两件事，之前口径混在一起说，容易误判：

| 能力 | 公网实测 | 结论 |
|---|---|---|
| 云端大模型（`/api/ooa/llm/*`） | `GET https://www.quannengguanjia.com.cn/api/ooa/llm/models` → **401**（要求登录鉴权） | **已部署在用**：路由存在、服务端持 Key、客户端零明文 Key |
| 云端大脑编排（`/api/ooa/brain/*`） | 部署前：`/health`、`/plan`、`/summary` → **404**；**2026-12-13 13:06 已挂载**，现返回 **401**（未登录） | **已部署到生产 jkgj**，见下方部署记录 |

### 0.1 部署记录（2026-12-13 13:02–13:06，生产 jkgj）

| 项 | 值 |
|---|---|
| 宿主 | `jkgj-live`（root@49.233.210.220），Flask + gunicorn，`/www/wwwroot/jkgj`，127.0.0.1:8000 |
| 代码落点 | `/www/wwwroot/jkgj/brain/{__init__,engine,llm,routes}.py` |
| 注册点 | `routes/__init__.py` 的 `register_blueprints()` 内（`ooa_llm` 之后），默认开启，`OOA_CLOUD_BRAIN_ENABLED=0` 可回退 |
| 跨 worker | `OOA_BRAIN_STORE_DIR=/www/wwwroot/jkgj/data/ooa_brain`（注册块内 setdefault）；运行态原子落盘、跨 worker/重启可续 |
| 生效方式 | `systemctl reload jkgj`（HUP 平滑重载）；`systemctl restart` 被服务策略拒绝，勿用 |
| 回滚备份 | `routes/__init__.py.bak_brain_20261213_130247`、`.bak_brainenv_20261213_130644`；回滚=恢复备份 + reload |
| 验证（真机） | 公网 `/api/ooa/brain/health` → **401**；带用户 JWT 的 `plan → receipt → summary`：`cognitive_owner=cloud`、`degraded=false`、receipt `completed/verified=[1]`、summary `receipts_seen=1` |
| 日志 | `logs/app.json.log` 出现 `[ooa_brain] 蓝图已挂载（/api/ooa/brain/*）` |

> 注：brain 路由全部要求 jkgj JWT（与 `/api/ooa/llm/*` 同一闸门）；未登录 401 是预期，不是故障。

因此：
- "软件正常运行"与"brain 是否挂载"是两件独立的事——总指挥默认由**本地** `commander_orchestrator.execute` 承担，不依赖 brain；
- 已部署的是**云端大模型**，它通过 `core/llm_key_path.gateway_chat()` / `LLMGateway` 被调用，与 brain 的 `/plan|/receipt|/summary` 是两套接口；
- 在 brain 挂载前开 `cloud_brain=true` 只会每轮 10s 超时再降级 local，不产生额外能力，因此当前 `config.json` 保持 `cloud_brain=false`。


## 1. 服务端挂载

| 项 | 值 |
|---|---|
| 代码 | `private-cloud/brain/engine.py`（确定性回执状态机 + 可选 LLM note）、`routes.py`（5 条路由） |
| 路由前缀 | `/api/ooa/brain`：`POST /plan`、`POST /receipt`、`GET /next`、`GET /summary`、`GET /health` |
| 挂载开关 | `OOA_CLOUD_BRAIN_ENABLED=1`（`private-cloud/app.py:110-112`）；默认**不挂载**，避免与承载 `/api/ooa/*` 的服务同名路径冲突 |
| 依赖 | 数据库（`OOA_CLOUD_DB`，默认 `sqlite:///data/cloud.db`，建 app 即建表）+ 鉴权（`OOA_CLOUD_SECRET` 本地 JWT，或 `JKGJ_VERIFY_BASE_URL` 在线验票；两者都没有时 brain 请求一律 503） |
| LLM | 不读模型 Key；把**已鉴权的同一用户 token** 转发给账号级 `/api/ooa/llm/chat`，Key 只在服务端。失败只降级 `mode=deterministic`，不改安全决策 |
| 健康检查 | `GET /api/ooa/brain/health` → `engine.describe()` |

## 2. 客户端调用与开关

| 项 | 值 |
|---|---|
| 客户端 | `core/cloud_brain_client.py`（`plan/receipt/summary`，`/next` 未使用） |
| base_url | `OOA_JKGJ_BASE_URL` > `OOA_JKGJ_API_BASE` > `config.json:jkgj_console.api_base_url` > `https://www.quannengguanjia.com.cn` |
| 鉴权 | `Authorization: Bearer <jkgj JWT>`；未登录直接 401，不伪造 |
| 超时 | `JkgjApiClient._request` 默认 10s，无重试 |
| 开关 | `config.commander.closed_loop.enabled`（外层闭环）+ `config.commander.closed_loop.cloud_brain`（是否允许联网），两者默认 false |

## 3. 必须知道的三个硬限制

1. **运行态可持久化**：默认内存；设置 `OOA_BRAIN_STORE_DIR` 后按 run 原子落盘（生产已设 `/www/wwwroot/jkgj/data/ooa_brain`），跨 worker / 重启可续，仍只存哈希与四态元数据。未设置时多 worker 会出现 `plan` 与 `receipt` 落到不同进程 → `RUN_UNAVAILABLE`（已修复并验证）。
2. **挂载点已对齐**：生产把 brain 挂在 jkgj（承载 `/api/ooa/*` 的服务），客户端默认域名即命中；`/cloud/` 前缀是 ooa-cloud 私云控制面，不用于 brain。若改挂 ooa-cloud，需在客户端 base 显式加 `/cloud` 前缀并确认反代剥前缀行为。
3. **传输未脱敏**：`plan()` POST 的是目标原文（≤500 字），服务端只存 hash；"只发摘要"是服务端口径，不是传输层事实。需要传输层脱敏时在客户端加摘要，属于口径变更，需单独拍板。

## 4. 启用/回滚步骤

```jsonc
// config.json
"commander": {
  "closed_loop": { "enabled": true, "cloud_brain": true }
}
```

1. 服务端：配好 `OOA_CLOUD_DB` 与鉴权，`OOA_CLOUD_BRAIN_ENABLED=1` 重启；`GET /api/ooa/brain/health` 通。
2. 客户端：登录账号 → 打开上面两个开关 → 跑一条只读多步任务，确认 `cognitive_owner=cloud`。
3. 回滚：任一开关改回 false 即可；`enabled=false` 回到内层 `execute`，`cloud_brain=false` 回零网络本地降级。

## 5. 验收清单（未跑过不得宣称已部署）

- [ ] `/health` 返回 200 且 `mode`/`duties` 字段正常
- [ ] `/plan` 返回 `run_id`、`allocation`、`decision`
- [ ] `/receipt` 回灌后 `decision.action` 随回执变化（needs_human / replan / completed）
- [ ] `/summary` 返回 `report_level=result_only`
- [ ] 断网/未部署时客户端显式 `degraded=true, cognitive_owner=local`（有日志/可观测，不是静默）
- [ ] 多 worker / 重启后的行为已记录（当前会 `RUN_UNAVAILABLE`）
