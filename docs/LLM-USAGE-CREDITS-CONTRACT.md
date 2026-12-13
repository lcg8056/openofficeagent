# 账号级大模型用量 / 积分契约（2026-12-06）

> 🔴 前置口径（2026-12-13 用户拍板，见 [ARCHITECTURE.md §0·3](../ARCHITECTURE.md)）：
> **云端大模型只在服务端配置凭据；用户端、开发机、安装包一律不配置 Key。**
> 本地 `llm.api_key` 为空是正确状态；服务端 503/402 属服务端凭据/白名单/额度问题，不要改成本地直连。

## 目标与边界

把 jkgj 用户账号接入大模型调用统计与展示，并让后台可以管控每个用户的用量：

- 用户按订阅会员等级每月获得积分；不够时可升级会员或单独充值。
- 用户只能在后台白名单里切换官方模型，不同模型消耗倍率不同。
- 后端 LLM 由官方统一对接。**用户不能自建 LLM API**：不能填 Key、不能填接口地址、不能填模型名。
- 身份唯一真源仍是 jkgj `users` + JWT；`user_id` 只从 JWT `sub` 派生。

客户端唯一数据来源是 `/api/ooa/*`；旧 ooa-cloud / RS256 / `ooa_user_id` 方案已废弃。

## 积分口径

| 概念 | 定义 |
| --- | --- |
| 1 积分 | ¥0.01 官方云端模型成本（按高峰、缓存未命中保守计价） |
| 积分消耗 | `ceil((输入 token × input_rate + 输出 token × output_rate) / 1000)` |
| `plan_grant` | 当前账期会员赠送积分（展示用；按月档每月发，annual 档按自然年发） |
| `topup` | 累计单独充值积分（展示用，跨账期保留） |
| `balance` | 可用积分；`-1` 仅表示后台单独设置的不限量，不作为套餐默认权益 |
| `enabled` | 后台对该用户的大模型总开关，可一键停用 |

会员与积分参数（2026-12-06 用户拍板）：

| 档位 | 会员价 | 赠送积分 | 周期 |
| --- | ---: | ---: | --- |
| free | ¥0 | 50 | 每月 |
| basic | ¥49/月 | 1000 | 每月 |
| pro | ¥99/月 | 2500 | 每月 |
| annual | ¥1999/年 | 50000 | 每自然年 |

模型倍率按官方成本折算：`deepseek-chat` / `deepseek-reasoner` 均为 `input_rate=0.2`、`output_rate=0.8`（即输入 200 积分/百万 token、输出 800 积分/百万 token）。推理模型只是输出 token 更多，单价不另加价；`deepseek-reasoner` 仍限 pro / annual。

预留与结算：云端调用前 `reserve` 按预估 token 锁定积分（10 分钟 TTL）；调用后 `settle` 按实际 token 扣费，失败释放预留。重复结算幂等，不重复扣费。结算金额由服务端计算，客户端传 token 数不能自行定价。

## 接口（全部在 `/api/ooa/llm/*`，JWT Bearer）

| 方法 | 路径 | 说明 |
| --- | --- | --- |
| GET | `/models` | 官方模型白名单：`key/label/input_rate/output_rate/enabled/is_default`。**不返回 provider / model_id / Key**。 |
| GET | `/quota` | `enabled/balance/plan_grant/topup/used_today/used_month/upgrade_url/topup_url`。 |
| GET | `/usage?days=30` | `daily[{date,credits,calls}]` + `recent[...]`，按用户严格隔离。 |
| POST | `/chat` | `{messages[1..40], model_key?, feature?, reservation_id?, max_tokens?}` → `{content, model_key, credits, balance, prompt_tokens, completion_tokens, reservation_id, routed}`。用户端唯一云端模型出口：服务端用自身凭据调用上游，按白名单模型与真实 token 预留/结算，失败释放预留，重复 `reservation_id` 幂等；不返回 Key/base_url/model_id。 |
| POST | `/reserve` | `{model_key, feature, estimated_tokens}` → `{reservation_id, estimated_credits, balance}`。额度不足返回 402。 |
| POST | `/settle` | `{reservation_id, prompt_tokens, completion_tokens, success}` → `{cost_credits, balance}`。 |
| GET | `/topup/packages` | 后台维护的充值套餐：`code/label/amount_cents/credits`。客户端不能自定义金额。 |
| POST | `/topup/order` | `{package_code}` → `{order_id, out_trade_no, amount_cents, credits, scene:'native'}`。复用 jkgj PC 支付通道。 |
| GET | `/topup/order/<id>` | 查单状态；服务端主动查微信订单，SUCCESS 且金额一致才原子入账。 |
| GET | `/topup/order/<id>/qr.png` | JWT 鉴权的 NATIVE 二维码 PNG；原始 `code_url` 只存 Redis，不出后端。 |

管理接口（仅 `is_admin=true`）：

| 方法 | 路径 | 说明 |
| --- | --- | --- |
| POST | `/admin/user/<uid>/switch` | `{enabled}` 用户总开关，留痕 |
| POST | `/admin/user/<uid>/credits` | `{delta, reason}` 调整积分，必须填原因，留痕；`balance=-1` 的不限量账本不被调额回滚 |
| POST | `/admin/model/<key>` | `{enabled,input_rate,output_rate,min_plan_rank}` 调整模型倍率/可见档位，留痕 |
| POST | `/admin/plan/<plan_code>` | `{monthly_credits, annual_credits, enabled}` 调整会员档位积分与启停；annual 档按自然年发放，留痕 |
| GET | `/admin/usage?user_id=&limit=` | 审计用调用明细 |

### 平台管理页（2026-12-06 上线）

不在 智办 桌面端另造管理后台，复用 jkgj 云端平台级管理页：

- 入口：`/admin` → 技术中心管理台 → **智办 积分**页签。
- 平台页接口：`/admin/llm/ooa/overview`、`/admin/llm/ooa/user/switch`、`/admin/llm/ooa/user/credits`、`/admin/llm/ooa/model`、`/admin/llm/ooa/plan`、`/admin/llm/ooa/usage`。
- 平台页走管理员会话与 CSRF；智办 接口走 JWT 与 `is_admin=true`。两类入口共用 `services/ooa_llm_admin.py`，不维护两套判据。
- 页面分为 KPI 概览、模型白名单、会员档位、用户积分、调用审计；调额必须填写原因并二次确认。
- 所有写操作写 `ooa_llm_admin_audit`，审计不记 prompt 正文；模型 Key / provider / model_id 不下发前端。

## 部署步骤

1. 备份 jkgj 数据库，维护窗口执行 `private-docs/jkgj-ooa-api/llm_usage_schema.sql`。
2. 把 `private-docs/jkgj-ooa-api/routes_ooa_llm_api.py` 放到 `/www/wwwroot/jkgj/routes/ooa_llm_api.py`。
3. 在 jkgj 应用工厂注册蓝图：

```python
from routes.ooa_llm_api import ooa_llm_bp
app.register_blueprint(ooa_llm_bp)
```

4. 配置升级/充值入口（可选，未提供时个人中心不显示链接）：

```python
app.config['OOA_LLM_UPGRADE_URL'] = 'https://.../membership'
app.config['OOA_LLM_TOPUP_URL'] = 'https://.../topup'
```

> 🔴 **落地必读（2026-12-12 生产踩坑）**：上面 `app.config[...]` 只是接口契约的**语义示例**，照抄到 jkgj 不会生效——jkgj 的 `create_app()` 只做 `app.config.from_object(Config)`（`app_factory/_01_framework.py`），没有额外注入这两个键。而 `Config` 类（`config/config.py`）原本**没有定义这两个属性**，所以 `cfg.get('OOA_LLM_UPGRADE_URL')` 恒为 `None`、`/quota` 恒返回空串，个人中心始终不显示入口。**正确落地必须两步**：① 在 `config/config.py` 的 `Config` 类加属性映射 `OOA_LLM_UPGRADE_URL = os.environ.get('OOA_LLM_UPGRADE_URL', '')`（TOPUP 同理）；② 在 `.env` 写值（`config.py` 顶部已 `load_dotenv(.env)`）。只加环境变量或只改 app.config 都不够。判据：生产 `from app import app; app.config['OOA_LLM_UPGRADE_URL']` 必须非空。

5. `/chat` **复用 jkgj 既有全站模型凭据**，不另建一把 Key：`services.llm_central.load_doc()` 按 `ooa_llm_models.provider` 精确取对应 provider 的 `api_key` / `chat_completions_url`（哈希文档 → `.env` → 环境变量的既有优先级），Key 只留在服务端，绝不下发。可选覆盖只有 `OOA_LLM_PROXY_TIMEOUT`（秒，5~90）。凭据不可用时 `/chat` 返回 503，不回落用户端明文直连。

6. `systemctl reload jkgj.service`，按契约逐项验证 `/models`、`/quota`、`/usage`、`/reserve`、`/settle`、`/chat` 与管理接口。
7. 支付回调的积分入账需单独接：管理员 `credits` 接口是人工调额入口，不能替代支付回调。
8. 管理界面：把 `private-docs/jkgj-ooa-api/ooa_llm_admin_service.py` 部署为 `/www/wwwroot/jkgj/services/ooa_llm_admin.py`；把 `admin_llm_management.py` 的 `/admin/llm/ooa/*` 路由并入 `routes/admin/llm_management.py`；把 `OoaLlmAdmin.vue` 放到 `admin_frontend/src/views/gov/`，并在 `DevDept.vue` 注册「智办 积分」页签；前端执行 `npm run build` 后 reload 服务。

> ✅ 2026-12-06 17:2x 已在 jkgj 生产环境部署并实测：`routes/ooa_llm_api.py` 已落到 `/www/wwwroot/jkgj/routes/ooa_llm_api.py`，`routes/__init__.py` 已注册 `ooa_llm` 蓝图（url_prefix=/api/ooa/llm），SQL 已建 6 张表并写入模型 2 条 / 档位 4 条；`/models`、`/quota`、`/usage` 真实账号实测 200，`/admin/usage` 非管理员 403。未上线前客户端会如实显示“后台大模型用量接口未接入”，不会伪造余额。
>
> ✅ 2026-12-06 18:48 `/chat` 已在生产重载并实测：无 token 请求 401；用临时探针账号 + DeepSeek 官方凭据真实调用 `deepseek-chat`，HTTP 200、返回 `OK`、按实际 token 扣 1 积分并写 `ooa_llm_usage`；探针账号/用量/预留/积分记录已由 `services.account_lifecycle.purge_user()` 清理，复查 `ooa_chat_probe_%` 账号数为 0。`healthz`  Blueprint 注册失败数 0。
>
> ✅ 2026-12-06 18:xx 新增 `/api/ooa/llm/chat`（用户授权真实付费模型后实现）：JWT 判身份；模型只能来自 `ooa_llm_models` 白名单，`model_id/provider` 只在服务端；服务端按模型 provider 从 jkgj 官方凭据库取 Key，绝不返回给客户端；1~40 条文本消息、单条 ≤20000 字、总量 ≤80000 字、`max_tokens` 服务端硬上限 4096；调用前预留积分，调用后按上游真实 usage 结算，失败释放预留，重复/reservation_id 复用走幂等结算；逐条写 `ooa_llm_usage` 与 `ooa_llm_admin_audit`，审计不记 prompt 正文。客户端 `core/llm_accounting._normalize_models()` 同步修正为只依赖服务端下发的稳定 `key`，不再把未下发的 `model/provider` 当准入硬条件。
>
> 🔴 2026-12-06 18:4x 参数重做：积分改为「1 积分 = ¥0.01 云端成本」，会员价改为 free ¥0 / basic ¥49 / pro ¥99 / annual ¥1999，赠送改为 50 / 1000 / 2500 / 50000（annual 按年发）；充值改为 ¥20/50/100/500 对应 500/1250/2500/12500 积分。生产备份目录 `data/ops/backups/ooa_membership_credits_20261206_184555`。
>
> 🔴 2026-12-06 19:4x 会员全链路深度质检修复：生产备份 `data/ops/backups/member_qa_fix_20261206_194309`。`ooa_llm_credits` 新增 `grant_plan`，同账期切档只更新展示口径、绝不重复发积分；annual 与月付格式统一按“同一自然年已发即不发”判定。结算余额绝不为负，不足差额写 `llm_shortfall` 审计；独立 `/settle` 严格限制 token 数超过预留单 4 倍或 1 万 token 的结算，防客户端自报价格。充值业务失败返回真实 400/404，不再把字符串错误码 `int()` 成 500。管理员改档未提交 `annual_credits` 时保留原值，避免 annual 50000 被清零。账期统计统一服务器本地时间。
>
> ✅ 2026-12-06 19:0x 管理员操作界面已上线：复用云端「技术中心管理台 → 智办 积分」页签，平台页 `/admin/llm/ooa/*` 与 智办 JWT 接口 `/api/ooa/llm/admin/*` 共用 `services/ooa_llm_admin.py`。生产已部署并构建前端，URL 映射、未登录 401、管理员会话读写、缺失 CSRF 被拒、带 CSRF 写入成功均已验证，探针数据已清理。独立 `/reserve` 与 `/settle` 不建议客户端拆分调用，真实付费闭环由 `/chat` 内部完整覆盖；管理员 `credits` 仍是人工调额入口，不能替代支付回调。

### PC 端支付通道（2026-12-06 17:3x 已部署）

智办 积分充值**不新建支付通道**，复用 jkgj PC/H5 微信支付 NATIVE 二维码链路：

1. `services/ooa_llm_topup.py::create_order()` 按后台套餐创建 `trade_orders`（`service_type='ooa_llm_credits'`），再调 `services/order_native_payment::create_qr_payment()` → `UnifiedGateway.create_order(prefer_scene='native')`。
2. `code_url` 只写 Redis（30 分钟 TTL）；客户端凭 JWT 从 `/qr.png` 取图，原始支付链接不下发。
3. 到账由服务端 `UnifiedGateway.query_order('wxpay', out_trade_no)` 主动查单判定：只认 `trade_state=SUCCESS` 且实付金额与套餐一致；`pending → credited` 原子更新保证重复查单不重复入账，并逐条写审计。
4. 套餐表 `ooa_llm_topup_packages` 由后台改价/上下架；当前四档：¥20/500、¥50/1250、¥100/2500、¥500/12500 积分。客户端不能自定义金额。

新增部署物：`private-docs/jkgj-ooa-api/llm_topup_schema.sql`（2 张表 + 3 档套餐）、`private-docs/jkgj-ooa-api/ooa_llm_topup.py`（服务层），以及新增 4 条充值端点的 `routes_ooa_llm_api.py`。

实测记录：生产网关 `is_configured=True`；公网未登录 401、已登录 `/topup/packages` 返回 3 档套餐；创建单（mock 网关）、二维码 PNG（本人 200 / 他人 403）、到账幂等（首次 +10000、重复查询不再加）均用探针账号验证并清理。**真实扫码付款未做**（不能替用户付款）。

## 客户端行为

- `core/llm_accounting.py`：把上述契约封装为白名单、预留/结算、用量查询；失败如实抛错，不本地加积分。
- `gateway/llm_gateway.py`：已登录用户走账号积分闸门（保留租户开关/到期检查，跳过本地 token 额度）；未登录维持旧链路。
  `usage_log` 新增 `user_id/model_key/credits/settle_status`，结算失败如实标记。
- `ui/setup_wizard.py`：不再接收 Key / 接口地址 / 模型名，写 `llm.managed_by_platform=true`；模型选择只接受后台白名单。
- `ui/llm_topup_dialog.py`：设置中心「模型与算力 → 大模型积分充值」入口；后台套餐、扫码、服务端查单到账，客户端不自定义金额。
- `core/personal_center.py` + `ui/personal_center_page.py`：个人中心展示积分余额、今日/本月用量、模型倍率表与升级/充值入口。
- `ui/llm_model_dialog.py`：用户从后台白名单切换模型（只写本地 `user_id -> model_key`）；真实模型与倍率仍由后台判定。
- 本地小模型（L1 / Ollama）是可选增强，不消耗积分；简单任务本地路由时不发起后台预留。

## 回归与安全

- `tools/smoke/verify_llm_user_usage_1206.py`：离屏 57/57，验证账号闸门、生产形状白名单、服务端 `/chat` 路由与凭据边界、结算/失败留痕、自配入口关闭、模型切换、充值对话框与个人中心展示。
- `tools/smoke/verify_llm_admin_ui_1206.py`：离屏 33/33，验证平台页与 智办 API 共用服务层、六类管理接口齐全、写操作逐条审计、不限量账本不被调额回滚、前端二次确认与页签入口、桌面端不另造后台。
- 禁用账号闸门：`OOA_LLM_ACCOUNTING=0`（仅用于开发/离屏验证）；`=1` 强制启用。
- 绝不把 token 或个人凭据写进快照、选择文件或日志；模型选择文件只含 `user_id -> model_key`。
- 客户端不得出现任何 `api_key` / `base_url` 输入控件；不得把后台返回的 provider/model_id 展示或落盘。
