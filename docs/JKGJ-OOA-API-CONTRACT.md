# jkgj → 智办 统一账号/会员/订单 API 契约

状态：**服务端已实现并部署（2026-12-06 16:46）**；公网 HTTPS 端到端闭环已验证通过（2026-12-06 16:53）
日期：2026-12-06

> 🔴 部署结果：新增 `routes/ooa_api.py`（蓝图 `/api/ooa/*`），在 `routes/__init__.py`
> 注册；`systemctl reload jkgj.service` 已生效。服务器本机 `127.0.0.1:8000`
> 全接口实测通过。端到端闭环实测：注册 0 / 重复注册 409 / 登录 200 / me 0 /
> orders 0 / logout 0（测试账号已清理）。
>
> ✅ **公网连通性已复核通过（2026-12-06 16:53）**：正式域名是
> `www.quannengguanjia.com.cn`（解析到 `49.233.210.220`，证书 SAN 覆盖
> `quannengguanjia.com.cn` / `www.quannengguanjia.com.cn`）。此前误把不带
> `.cn` 的 `www.quannengguanjia.com` 当成正式域名——它是另一个域名，解析到
> `191.124.237.27`，与本项目无关，客户端代码从未使用它，无需改注册商 A 记录。
> 公网 HTTPS 实测闭环：注册 `code:0` → 登录 `code:200` 拿到 JWT →
> me `code:0`（含 membership/permissions）→ orders `code:0` →
> logout `code:0` → 旧 token 再访问 me 返回 `401`。测试账号已清理（复查 0）。
主身份源：**jkgj 的 `users` 表**（服务端签发的稳定 id 即全生态 `principal_id`）
硬性纪律：**全程公网 HTTPS API，禁止 SSH / 直连数据库 / 本地库拷贝**

## 0.0 全生态身份真源（2026-12-07 用户拍板）

- `principal_id` 不是新账号体系/新表/新列，只是全能管家 `users.id` 在全生态契约中的统一名字；注册仍走 `/api/ooa/register`，登录仍走 `/api/ooa/login`，身份补取仍走 `/api/ooa/me`。
- JWT `sub` 只能等于 `principal_id`；请求体自报的 `user_id` / `principal_id` 一律无效。
- 手机号只是登录名与检索键，必须 E.164 归一化、唯一索引、加密存储；检索用服务端 HMAC 哈希。
- 客户端数据域仍为 `jkgj:<principal_id>`，兼容既有 `jkgj:<uid>`；手机号不得进入 tenant key、URL、日志或 prompt。
- 对外只返回 `id` / `principal_id` 与脱敏手机号 `masked_phone`（如 `138****8000`），不返回完整手机号。
- 详见 `docs/IDENTITY-SSOT-20261207.md`。服务端字段/索引/换号冷却按该文档另行实施。

---

## 0. 背景与为什么需要新接口

公网实测（2026-12-06）：

| 现有接口 | 实测结果 | 不能直接用 |
|---|---|---|
| `POST /api/login` | 正常：`{code:0,data:{token,user}}`，JWT 7 天 | ✅ 可直接复用 |
| `POST /auth/register` | 400 `CSRF_MISSING`；带 Bearer 变 302 → 登录页 | ❌ CSRF 挡死 |
| `POST /api/phone-register` | 需短信验证码 | ❌ 桌面端无验证码入口 |
| `GET /user/api/membership/overview` | 301 跳裸域；带 Bearer 401 | ❌ 域名 + 会话映射问题 |
| 订单 | 无面向外部客户端的统一 API | ❌ 需新增 |

因此新增一组 `/api/ooa/*` 接口：`/api/` 前缀在 `services/session_csrf.py::EXEMPT_PREFIXES` 中天然豁免 CSRF，且复用现有登录防刷与 JWT 签发。

---

## 1. 接口清单

Base：`https://www.quannengguanjia.com.cn`
统一响应：HTTP 200 + `{"code": 0, "message": "...", "data": {...}}`
统一错误：HTTP 200 + `{"code": <非0>, "message": "中文原因", "data": {...}}`
鉴权：`Authorization: Bearer <jkgj JWT>`（登录/注册除外）

### 1.1 `POST /api/ooa/register` — 用户名密码注册

请求：
```json
{"username": "zhangsan", "password": "至少6位", "nickname": "可选", "email": "可选"}
```

服务端要求：
1. 复用 `models.user.User` + `user.set_password()`（werkzeug 哈希），**不得明文/弱哈希**。
2. 复用 `routes/auth.py::register` 的校验：用户名非空、密码≥6、用户名/邮箱唯一。
3. 复用 `services.security_config` 的注册防刷（按 IP 日上限），失败阶梯与现有 `/api/phone-register` 一致。
4. 建号元数据：`services.personal_data_writer.record_origin(user, SOURCE_REGISTER, 'app')`（桌面端入口记 `app`）。
5. 分配默认 `family` 角色（与现有注册一致）。
6. 注册成功**不自动登录**（客户端会紧接着调 login），但也可在 `data` 里带 token 让客户端省一跳。
7. 禁止把 `is_admin` / `is_staff` / `status` 等敏感字段从请求体写入。

返回：
```json
{"code":0,"message":"注册成功","data":{"user":{"id":123,"principal_id":"123","username":"zhangsan","nickname":"张三"}}}
```
错误码：`400` 参数/密码过短、`409` 用户名已存在、`429` 注册过频。

### 1.2 `POST /api/ooa/login` — 登录（可直接代理现有 `/api/login`）

请求：`{"username": "用户名/邮箱/手机号", "password": "..."}`
服务端：直接复用 `routes/api.py::api_login` 的实现（含防爆破 5 次→验证码 / 10 次→锁定、设备指纹、游客记忆迁移），只做路径别名；**不要复制一份登录逻辑**。

返回（保持现有字段，新增 `membership` 聚合）：
```json
{
  "code":0,"message":"登录成功",
  "data":{
    "token":"<JWT>",
    "user":{"id":123,"principal_id":"123","username":"zhangsan","nickname":"张三",
            "masked_phone":"138****8000","role":"family",
            "is_provider":false,"is_butler":false,"avatar":"..."},
    "membership":{"plan_code":"free","expire_at":"2027-01-01T00:00:00",
                  "monthly_deal_quota":0,"remaining_deals":0,
                  "allow_long_term_memory":false,"allow_permanent_memory":false}
  }
}
```

### 1.3 `GET /api/ooa/me` — 身份 + 会员 + 权限聚合（启动全局登录用）

请求头：`Authorization: Bearer <JWT>`
服务端：`decode_token` 验签 → 取 `sub`（即 `principal_id`）→ 查 `User`（status 必须 active）→ `MembershipService.get_user_overview(user_id)` → 返回。`sub` 不得是手机号；客户端自报身份无效。

返回：
```json
{
  "code":0,"message":"ok",
  "data":{
    "user":{"id":123,"principal_id":"123","username":"zhangsan","nickname":"张三",
            "masked_phone":"138****8000","role":"family",
            "is_provider":false,"is_butler":false},
    "membership":{"plan_code":"pro","plan_name":"专业版","expire_at":"...",
                  "monthly_deal_quota":20,"remaining_deals":13,
                  "allow_long_term_memory":true,"allow_permanent_memory":false,
                  "deposit_balance":"0.00"},
    "permissions":{"can_chat":true,"can_use_memory":true,"can_create_deal":true,
                   "can_apply_butler":false},
    "server_time":"2026-12-06T07:45:00Z"
  }
}
```
错误：`401` token 无效/过期、`403` 账号禁用。

### 1.3.1 `POST /api/ooa/contact/lookup` — 智聊加好友查号（已实施）

请求体：`{"kind":"phone|alias|invite","value":"+8613800138000 或 @别名 或 邀请码"}`。  
服务端按手机号尾号有界候选 + 完整归一化、别名/昵称、服务端邀请码解析到 `principal_id`，只返回脱敏名片：

```json
{"code":0,"data":{"found":true,"contact":{"principal_id":"123","display_name":"张三","masked_phone":"138****8000","source":"phone"}}}
```

查不到返回 `{"found":false}`；手机号只做查找，绝不返回完整手机号。服务端实现位于 `routes/ooa_im_api.py`，表 `ooa_im_friend_request / ooa_im_friend_link / ooa_im_invite` 精确 `CREATE TABLE IF NOT EXISTS`，不改 User 表。

个人生态名片二维码内容固定为 `ooa://im/add?code=<INVITE_CODE>`，只含短码，不含手机号或 `principal_id`；扫码后走 `kind="invite"` 的同一查找接口解析。邀请码由 `POST /api/ooa/friend/invite` 服务端生成，`IM-` + 6 位十六进制，1 小时有效。

### 1.3.2 好友申请/关系接口（已实施）

- `POST /api/ooa/friend/request`：`{from_principal_id, to_principal_id, source, note}` → `{request_id, duplicate}`。`from_principal_id` 只做一致性校验，身份严格取 JWT sub；同对 pending 去重；申请 7 天有效。
- `GET /api/ooa/friend/requests`：只返回发给当前 JWT `principal_id` 的 pending 申请，带 `from_principal_id / display_name / masked_phone / source / note`。
- `POST /api/ooa/friend/respond`：`{request_id, accept}` → 只有接收方本人可处理；同意后才写 `ooa_im_friend_link(owner_uid, friend_uid)`，拒绝只作废当前申请。
- `GET /api/ooa/friend/links`：返回当前账号作为 owner 的好友关系，含 `alias / sticky / muted`，供跨设备同步。
- `POST /api/ooa/friend/profile`：`{friend_principal_id, alias, sticky, muted}` → 只改当前 owner 名下的关系偏好；服务端权威，客户端备注不放进会话/发送键。

客户端只有服务端返回成功后才写本地缓存；服务端未上线时如实失败，不伪造好友。

### 1.3.3 `GET /api/ooa/private/snapshot?since=<cursor>&include_messages=<0|1>` — 账号私有快照 P0/P2（已实现，待部署）

请求头：Bearer。身份只取 JWT `sub`，服务端所有行按 `owner_uid=JWT sub` 过滤；客户端自报归属一律不采信，跨用户返回空分区而不是"存在但无权"。

返回信封：

```json
{"code":0,"data":{"account_key":"jkgj:42","cursor":5,"partial":false,
  "bindings":[{"binding_ref":"<不可逆短引用>","account_label":"工作微信","binding_ref_tail":"BEEFCA","is_default":true,"bound_at":1700000000,"status":"active","version":3}],
  "sessions":[{"channel":"wechat","session_ref":"<短引用>","contact_masked":"张三","last_text_masked":"在吗","last_ts":1700000100,"source":"conversations.db::turns","origin_channel":"wechat","actor_type":"human","version":5}],
  "grants":[],"work_orders":[],"friends":[],"messages":[],
  "notice":"账号快照含摘要；P2 正文为服务端字段级加密（非端到端），微信代理启动仍需本机一次性码+只读核对。"}}
```

判据：

- `since=0` 返回全量（含 `friends`）；`since>0` 只回 `version>since` 的增量，不再重复带好友全量。
- `include_messages=1` 才解密并返回 `messages`；默认不返回正文。每条消息含 `message_uuid / channel / origin_channel / session_ref / role / text / at / actor_type / external_send / scenario_kind / status / version`。
- 绑定只回用户备注、不可逆 `binding_ref` 与 6 位尾号，**不回 binding_uuid / wxid / uin / 手机号**。
- 会话只回脱敏最后一句，来源 `channel/source` 由服务端校验，微信原始聊天正文 / OCR 截图 / 窗口特征永不入库。
- 新设备能看到"账号已绑定"摘要，但启动微信代理仍必须有本机一次性码 + 只读核对证明。
- 精确建表 `ooa_private_wechat_binding / ooa_private_session_index / ooa_private_consent_grant / ooa_private_work_order / ooa_private_sync_cursor / ooa_private_message`，不改 User 表。

服务端实现：`private-docs/jkgj-ooa-api/routes_ooa_private_api.py`（部署路径 `routes/ooa_private_api.py`）；注册补丁 `deploy_private_p0_patch.py`。

### 1.3.4 P1 带版本号写入回传（已实现，待部署）

统一前缀 `/api/ooa/private/*`，Bearer；身份只取 JWT `sub`。客户端不传 `owner_uid`，也不自报 `version`；服务端对同一账号维护全局单调递增版本，按唯一键 upsert，成功返回新 `version`。同一内容重复写只更新同一行，不产生第二份。

| 接口 | 关键请求字段 | 服务端收口 |
| --- | --- | --- |
| `POST /binding/upsert` | `client_uuid`、`account_label`、`binding_ref_tail`、`is_default`、`bound_at`、`status` | `client_uuid` 哈希后存 `binding_uuid`；`status ∈ {active, deleted}`；标签/尾号脱敏 |
| `POST /session/upsert` | `channel`、`session_ref`、`contact_masked`、`last_text_masked`、`last_ts`、`source`、`origin_channel`、`actor_type`、`status` | `channel` 只允许 `wechat/im`；`source` 由服务端固定；微信来源强制 `origin_channel=wechat` |
| `POST /work-order/upsert` | `task_uuid`、`objective_masked`、`target`、`risk_level`、`status`、`receipt_masked` | `target ∈ {browser,wechat,desktop,im}`；`status ∈ {pending,running,done,failed,canceled,need_human}`；目标/风险非法时保守回落 |
| `POST /sync/ack` | `device_id`、`cursor` | 只记录本账号该设备的游标，不回写别的设备 |

客户端对接：`core/private_snapshot.py` 的 `push_*`（同步写入）与 `enqueue_*`（本地 JSONL 持久队列）；后台线程 `flush_push_queue()` 逐条 flush。**离线或服务端拒绝时事件保留并带原因，不静默丢弃、不谎报已同步**。

### 1.3.5 P2 正文加密同步（智聊站内 + 微信；已部署）

`POST /api/ooa/private/message/upsert`：

```json
{"message_uuid":"<本机消息ID>","channel":"im|wechat","origin_channel":"im|wecom_kf|wechat",
 "contact":"<会话对象>","role":"customer|assistant|owner|user","text":"正文",
 "at":1700000123,"actor_type":"human|agent","external_send":false,
 "scenario_kind":"ecommerce","status":"sent"}
```

> **2026-12-12 变更（用户书面拍板）**：取消"微信个人号正文永不进智聊正文表"这条内部数据流向红线——`channel=wechat` 的正文允许进服务端字段级加密消息表，`session_ref` 按实际 channel 生成（微信正文挂微信会话，不串到 im 会话）。本变更**仅此一条**：协议 hook / 读微信数据库 / 模拟登录 / 自动加好友 / 群发 / confirm 外发 / 租户隔离 / PII 标记红线全部保留；客户端上传仍须逐次 confirm（`wechat_memory_bridge.upload_to_im_service(confirm=True)`），不自动上传。真源 `private-docs/DECISION-20261212-微信智聊消息互通_接收消息记忆与分类.md`。

红线：

- `channel` 只允许 `im` / `wechat`；OCR 截图、窗口特征、凭证等其它来源一律拒绝。
- `channel=wechat` 时 `origin_channel` 强制 `wechat`（与 session/upsert 既有口径一致）；站内 `im` 的 `origin_channel` 只认 `im` / `wecom_kf`，来源由本机 `bindings.json` 判据决定，消息自称无效。
- 正文用 `OOA_PRIVATE_DATA_KEY`（hex/base64 32 字节）做 AES-GCM 字段级加密；密钥未配置或格式错返回 503，**不写明文**。
- AAD 绑定 `uid|session_ref|message_uuid|role|actor_type`；结构化审计字段明文，正文密文。
- 🔴 这是**服务端字段级加密，不是端到端加密**：服务端在授权服务内可解密；客户端必须明示这一边界，不得宣称"只有用户能看"。
- 快照合并按 `message_uuid` 幂等；本机已存在的终态消息不被远端旧状态覆盖。

验收：`verify_private_snapshot_p0_1207.py` 41/41、`verify_private_snapshot_p1_p2_1207.py` 55/55。均未做生产部署与真机跨设备目视。

### 1.4 `GET /api/ooa/orders?status=&limit=&offset=` — 订单列表

请求头：Bearer。服务端按 `current_user.id` 过滤，**禁止跨用户/跨账号**。
返回：
```json
{"code":0,"data":{"items":[{"id":9001,"subject":"上门快修","status":"serving",
  "amount":"120.00","created_at":"2026-12-06T14:00:00"}],"total":12}}
```
订单数据源：jkgj 现有交易/服务订单表；字段缺失时用空串，**不得伪造金额/状态**。

### 1.5 `POST /api/ooa/logout` — 退出（吊销 JWT）

请求头：Bearer。服务端调用 `services.jwt_blacklist.revoke_jwt(token)`，与 `/api/logout` 一致。

---

## 2. JWT 与 CSRF 口径

- 签发：`flask_jwt_extended.create_access_token(identity=str(user.id))`，沿用现有 `JWT_SECRET_KEY` 与 7 天有效期；**不另起一套密钥**。
- 智办 客户端只保存 token，不从 token 解析身份、不伪造、不自报 `user_id`。
  例外（2026-12-06 账号全链路）：允许读取服务端签发的 `exp` 声明，仅用于本地"何时静默重登"的时机判断；
  不得据此判定身份/权限，身份与会员一律以 `/api/ooa/me` 和服务端校验为准。无 `exp` 时客户端留空，不臆造过期时间。
- 所有 `/api/ooa/*` 走 `/api/` 前缀豁免 CSRF；不要依赖 `Authorization: Bearer` 头做 CSRF 豁免（这是全局兜底，不是设计依赖）。
- 会员数据一律服务端聚合，客户端不自己判权限。

---

## 3. 安全要求（不可放宽）

1. 注册接口禁止接收 `is_admin` / `is_staff` / `status` / `role_id` / `tenant_id`。
2. 登录防刷、注册防刷必须复用现有 `services.security_config`，不得绕开。
3. `/api/ooa/me` 与 `/api/ooa/orders` 必须校验 JWT 且按 `sub` 取用户，禁止从请求体取 `user_id`。
4. 日志不记口令与 token 明文，只记 `sub` 前缀 + IP 摘要。
5. 所有接口必须 HTTPS；nginx 不得把 `/api/ooa/*` 反代到明文后端。

---

## 4. 智办 客户端行为（我会按此实现）

- 登录面板：`POST /api/ooa/login`（失败回落到 `/api/login` 兼容期）→ 存 token + 会员快照。
- 注册面板：`POST /api/ooa/register` → 成功后自动登录。
- 启动全局登录：只存 DPAPI 加密的口令（`CryptProtectData`, `CRYPTPROTECT_UI_FORBIDDEN`），启动时解密 → 静默 `POST /api/ooa/login` → 成功恢复会话；失败显示原因，绝不伪造登录态。用户可在设置里关闭自动登录并清除本地口令。
- 套餐/订单：启动与登录成功后拉 `/api/ooa/me`，页面显示 jkgj 会员档位；管家页订单读 `/api/ooa/orders`。
- 订单中心（2026-12-06 17:xx 新增）：`GET /api/ooa/orders/detail?limit=&offset=` 走 jkgj 统一订单视图（`services.order_view.list_user_orders`，合并 `orders` + `trade_orders` 并去重），返回 uid/source/order_no/title/status_text/amount/created_at/trade_order_id/payable/pay_page_path。**只给 PC 端订单详情页相对路径 `/trade/order/<id>`，不返回 prepay_id/支付参数**；智办 仅二次确认后 openUrl，密码/验证码/最终确认一律用户本人完成，不代填不代付不批量不自动重试。个人中心「订单与账单」页同时展示 jkgj 真实订单与 智办 本地 `gateway.db` 用量账单（明确标注非支付订单）。服务端 LLM 接口组 `/api/ooa/llm/*` 已按 `docs/LLM-USAGE-CREDITS-CONTRACT.md` 部署上线。
- 停用 ooa-cloud 账号：智办 不再调用 `/cloud/auth/*`；旧 `data/user_session.json` 失效提示重新登录。

---

## 5. 验收清单（服务端实现方逐条打勾）

- [ ] `POST /api/ooa/register` 新用户 → `code:0`，数据库 `password_hash` 非明文，`source='register'`, `entry='app'`
- [ ] 重复用户名 → `code:409`，不产生第二条记录
- [ ] 弱密码（<6）→ `code:400`
- [ ] 同 IP 短时大量注册 → `code:429`
- [ ] `POST /api/ooa/login` 正确口令 → `code:0` 且 `data.token` 能验签，`sub` = 用户 id
- [ ] 错误口令 5 次 → 要求验证码；10 次 → 锁定（复用现有防刷）
- [ ] `GET /api/ooa/me` 无 token → `code:401`；带有效 token → 返回真实会员档位
- [ ] `GET /api/ooa/orders` 只返回本人订单，跨用户 id 参数无效
- [ ] `POST /api/ooa/logout` 后旧 token 立即失效
- [ ] 全部接口公网 `https://www.quannengguanjia.com.cn/api/ooa/*` 可达，无 CSRF 400、无 302 跳裸域

## 6. 联调开关

```bash
export OOA_JKGJ_BASE_URL="https://www.quannengguanjia.com.cn"
```

未设置时 `core/user_auth.py` 回退到上述默认地址。客户端只接受 https，避免把口令发给明文 http。

---

## 7. 智办 社区（账号级论坛，2026-12-06 新增，已部署）

状态：**服务端已部署并冒烟通过（2026-12-06 18:13 首版；18:53 扩展为 15 板块 + 官方说明帖；19:04 同步帮助中心 12 篇文档帖）**。生产 `routes/ooa_community.py`
已安装，`routes/__init__.py` 在 `ooa_llm_bp` 之后注册社区蓝图，7 条建表/种子语句已执行；
`systemctl reload jkgj.service` 后健康检查 `blueprint_register_fail_count=0`。公网无 token
访问 `/api/ooa/community/boards` 返回 HTTP 401。备份见
`/www/wwwroot/jkgj/data/ops/backups/ooa_community_20261206_180923/routes_init.py.bak`，
冒烟脚本 `private-docs/jkgj-ooa-api/verify_community_prod.py` **18/18**，临时账号与数据已清理
（复查 probe_users=0、threads=27、replies=0、boards=15、guides=15、help_posts=12）。
板块扩展脚本 `private-docs/jkgj-ooa-api/community_seed_posts.py` 幂等二次执行验证：
首次插入 15 篇、二次更新 15 篇，无重复帖。

### 7.0 板块清单（2026-12-06 18:4x 扩展为 15 个）

| code | 名称 | 用途 |
|---|---|---|
| `announce` | 官方公告 | 版本公告、更新日志与官方说明 |
| `community` | 社区事务 | 社区规则、发帖规范与站点事务 |
| `wechat` | 微信代理 | 微信读屏、草拟、确认与代发 |
| `browser` | 浏览器代理 | 网页导航、点击、填表与提取 |
| `desktop` | 全桌面代理 | 本机桌面按能力授权与单步执行 |
| `im` | IM 工作台 | 本地会话 + 全能管家数据工作台 |
| `jkgj` | 全能管家 | 撮合工作台、订单与账号权益 |
| `commander` | 总指挥 | 统一对话、单点派发与验收本地智能体 |
| `profile` | 个人中心 | 账号身份、会员、数据与订单只读汇总 |
| `llm` | 大模型与积分 | 账号模型白名单、用量与积分充值 |
| `settings` | 设置中心 | 跨板块配置与安全边界 |
| `exchange` | 使用交流 | 功能讨论、使用技巧与互助问答 |
| `feedback` | 需求反馈 | 功能需求与问题反馈，官方在此闭环 |
| `experience` | 经验分享 | 可复现的真实使用经验与案例 |
| `agent` | Agent 玩法 | 私人 Agent 读帖发帖与协作玩法 |

每个板块都有一篇服务端官方账号 `ooa_official` 发布的置顶【使用说明】帖，
由 `private-docs/jkgj-ooa-api/community_seed_posts.py` 幂等种子化（按
`board_code + user_id + title` 去重，重复执行只更新正文与状态）。官方账号
`status=disabled`，不允许登录；`is_official` 由服务端判定。

帮助中心文档同步为官方帖：由 `private-docs/jkgj-ooa-api/build_help_posts.py`
从公开用户文档生成 `community_seed_help_posts.py`，过滤 token/口令/本地模型 Key 配置、
内部地址与高风险动作段落后按板块发布，标题以 `【帮助中心】` 开头。当前 12 篇：
`announce` 2、`community` 1、`browser` 2、`exchange` 1、`settings` 1、`agent` 5；
长文档按行分片并标 `(i/N)`。帮助帖只进精华、不置顶，不淹没各板块【使用说明】帖。
社区帖子即后续用户帮助的数据源；内部契约/架构/合规/部署/私域文档不发布。

### 7.1 数据归属

- 社区是**账号级**数据，身份继承 jkgj `users`；服务端从 JWT `sub` 取 `user_id`，
  请求体里的 `user_id` 一律忽略。
- 不按 智办 本地工作空间分库；本地缓存按 `user_id` 分键，退出登录/换账号立即清空。
- 官方标识 `is_official` 只能由服务端 `is_admin/is_staff` 判定，客户端不能自封；
  置顶/加精/隐藏只有官方账号可调用。

### 7.2 接口清单

Base：`https://www.quannengguanjia.com.cn/api/ooa/community`
鉴权：除健康检查外全部 Bearer JWT；统一 `{code,message,data}` 信封。

| 方法 | 路径 | 说明 |
|---|---|---|
| GET | `/boards` | 板块 + 主题计数 + `official_only`（仅官方可发标记） |
| GET | `/threads?board=&sort=&q=&limit=&offset=&mine=&include_pending=` | 主题列表，`sort=latest|hot|essence`，`limit<=50`；`include_pending=1` 仅官方有效；`mine=1` 作者回看待审/未通过/隐藏主题 |
| GET | `/threads/<id>` | 主题详情 + 回复（含楼层/审核状态） + 我是否点赞；作者/官方可看待审回复 |
| POST | `/threads` | 发帖，body `{board_code,title,body,actor_type,agent_name,idempotency_key}` |
| POST | `/threads/<id>/replies` | 回复，body `{body,actor_type,agent_name,idempotency_key}` |
| POST/DELETE | `/threads/<id>/like` | 点赞/取消点赞（幂等） |
| POST | `/report` | 举报，body `{target_type, target_id, category, reason}`；未处理重复举报合并计数 |
| PATCH | `/threads/<id>` | 官方运营：`pin|unpin|essence|unessence|hide|restore` |
| GET | `/me/moderation` | 当前账号是否官方、是否社区禁言；客户端据此显隐管理入口 |
| GET | `/notifications?limit=30` | 轻量消息：新回复/新点赞/审核结果/举报处理，从现有数据派生 |
| POST | `/notifications/read` | 按当前时间标记消息已读，未读数清零 |
| GET | `/reports?status=pending|wip|resolved|rejected|all` | 官方举报工单队列 |
| PATCH | `/reports/<id>` | 官方举报四态流转：`wip|resolve|reject` + `result|note` |
| GET | `/review` | 官方统一审核队列：待审主题 + 待审回复 + 待处理举报 |
| PATCH | `/threads/<id>/review` | 官方人工审核主题：`approve|reject` + `reason` |
| PATCH | `/replies/<id>/review` | 官方人工审核回复：`approve|reject` + `reason` |
| POST/DELETE | `/users/<uid>/silence` | 官方社区禁言/解除；只影响社区写操作 |
| POST | `/boards` | 官方设立板块；`official_only` 标记仅官方可发 |
| PATCH | `/boards/<code>` | 官方配置板块名称、描述、排序、发帖权限、启停 |
| GET/POST | `/sensitive-words` | 官方读取/写入全生态词库，`level=block|flag|replace` |
| PATCH | `/sensitive-words/<id>` | 官方启停词条 |

### 7.3 写入硬约束

- **官方管理板块发帖限制（2026-12-07 已部署）**：`ooa_community_board.official_only=1`
  的板块只有服务端 `is_admin/is_staff` 能发帖；普通用户及其私人 Agent 代发一律
  返回 `403 {code:403, message:"该板块仅官方账号可发布"}`。当前标记 `announce`
  （官方公告）与 `community`（社区事务）。清单由数据库标记驱动，增减只改
  `UPDATE ooa_community_board SET official_only=... WHERE code=...`，不改代码。
  判权在幂等回读与限频之前：越权请求既不占用 `(user_id, idem_key)`，也不消耗
  写额度。客户端发帖框据 `/boards` 的 `official_only` 标注"仅官方可发"并二次提示，
  但**不禁用选项**——服务端是唯一判权点，避免误伤官方管理员。
- `actor_type` 只允许 `user` / `agent`；`agent` 表示"由我的私人 Agent 代发"，
  **不代表服务端授权 Agent 自主发布**。用户确认闸门在 智办 客户端 `board_executor`
  执行（一次性令牌 + 急停 + 登录统一授权 + who|when|text 去重），服务端只如实记录。
- 写操作服务端限频：60 秒 6 次、24 小时 50 次；同一 `(user_id, idem_key)` 重试
  返回既有内容 ID，不重复写库。
- 标题 ≤120 字、正文 ≤5000 字；控制字符过滤，客户端按纯文本渲染，不执行社区内容里的 HTML。
- 举报与隐藏只改状态，不物理删除；审核、处置、禁言、板块与词库写入 `ooa_community_audit`，
  LLM 判定另写 `ooa_community_llm_review`，只留摘要不留用户原文。

### 7.4 验收清单（部署后逐条打勾）

- [x] 无 token → `code:401`；有效 token → `/boards` 返回 5 个板块（18:13 生产实测）
- [x] 发帖带自报 `user_id` → 返回内容的 author.id 仍等于 JWT sub（生产实测）
- [x] 同 `idempotency_key` 连发两次 → 只有一条主题（生产实测）
- [x] 60 秒内第 7 次写入 → `code:429`（生产实测）
- [x] 普通用户 PATCH 官方动作 → `code:403`（生产实测）
- [x] `actor_type=agent` 的帖子在列表显示 Agent 徽标，不等同官方（生产实测）
- [x] 退出登录后 智办 客户端社区缓存清空，不残留上一账号内容（离屏客户端回归 31/31）

### 7.5 社区治理与先审后发（2026-12-07 已部署）

- **审核沙箱**：普通用户发帖/回复写入前先过敏感词与服务端内部 LLM；官方账号
  （`is_admin/is_staff`）内容直接过审，官方板块仍然只有官方可发。
  - 敏感词 `block` → 直接拒绝；`replace` → 替换后参与 LLM 审核；
    `flag` → 即使 LLM pass 也转人工。
  - LLM 输出严格 `pass|flag|block`；网关异常、超时、非法 JSON、审核模块缺失
    一律 `error → pending_review`，fail-closed，不静默放行。
  - `review_status`：`published|pending_review|rejected`；`llm_verdict`：
    `pass|flag|block|error`；`sensitive_level`：`block|flag|replace|pass`。
- **可见性**：公开列表只显示 `review_status=published`；待审内容仅作者与官方可见，
  官方可用 `include_pending=1` 查看，作者可用 `mine=1` 回看自己的待审/未通过/
  隐藏主题。`threads/<id>` 详情里作者与官方可看到自己的待审回复；待审回复不提前
  增加公开回复数，人工通过后按变更前的 `review_status` 快照补计 +1（快照必须在
  审核 UPDATE 之前读取）。隐藏主题仍允许作者/官方回看，避免处置后无法核验。
  回复列表按公开顺序返回 `floor` 楼层及 `review_reason/llm_verdict/llm_reason`。
- **举报闭环**：`pending → wip → resolved/rejected`，支持 `spam|abuse|illegal|
  privacy|other` 分类；同目标未处理举报合并计数并写 `target_snapshot`；
  处置动作可隐藏目标或禁言作者，处理人与时间写回工单。
- **社区禁言**：`ooa_community_user_state` 只拦社区发帖/回复，不改 智办 账号状态、
  角色或其它板块权限；解除禁言是独立写操作。
- **判权唯一真源**：`/me/moderation` 只返回服务端判定的 `is_official/silenced`；
  客户端据 `is_official` 显隐「管理」入口，403 立即收起，不做本地角色推断。
  `user_id`、`is_official` 等请求体自报字段一律忽略。
- **全生态词库**：`ooa_community_sensitive_word` 是共用词库表；客户端组件
  `core/sensitive_word_filter.py` 与服务端 `services/ooa_moderation.py` 同三档语义，
  社区、IM、微信、管家、浏览器后续可复用同一表与规则。
- **轻量通知中心**：`GET /notifications?limit=30` 从现有社区数据派生新回复、新点赞、
  主题/回复审核结果、举报处理结果，不新增消息正文表；`POST /notifications/read`
  把已读时间写入 `ooa_community_user_state.notify_read_at`，未读数据此清零。两者均需 JWT。
- **生产验收（2026-12-07）**：治理 schema 累计加列 21（含 `notify_read_at`）、
  索引 3、新表 4、种子词 12；`verify_community_moderation_prod.py` **34/34**；
  `routes/ooa_community.py` 生产 SHA256 `70a6e088…93640e4`，热重载后服务 active；
  公网 boards / notifications / me-moderation / notifications-read 未登录均 401；
  审计、LLM 留痕、用户状态、测试主题全部为 0，种子词 12 条保留。
  本轮发现并修复「人工通过待审回复补计」顺序 bug：原实现先 UPDATE 再 SELECT 判断
  `pending_review`，真实 MySQL 下恒不成立；已改为变更前取快照，并用状态感知假库
  做双向验证（错误顺序 50/52、修复后 52/52）。

## 8. 智办 公网帮助中心（主站 SEO，2026-12-07 新增，已部署）

状态：**公网已可访问**。把社区里 15 篇官方【使用说明】+ 12 篇【帮助中心】帖
（共 27 篇源帖）转成 25 篇公开文章：两组 `(1/2)`、`(2/2)` 分片合并，避免薄页。
公开内容与账号级社区解耦，只读取生产生成的
`/www/wwwroot/jkgj/data/public/ooa_help_articles.json`，**不查社区表、不接 JWT**。

### 8.1 公开路由

Base：`https://quannengguanjia.com.cn`（裸域为 canonical；`www` 301 到裸域）

| 方法 | 路径 | 说明 |
|---|---|---|
| GET | `/help/ooa/` | 帮助中心首页，按板块分组展示 25 篇文章 |
| GET | `/help/ooa/<slug>.html` | 文章页，含 canonical、JSON-LD、面包屑 |
| GET | `/sitemap_ooa_help.xml` | 帮助中心 sitemap 分片（25 个 URL） |

`sitemap_index.xml` 已收录帮助中心分片，`sitemap_core.xml` 已加入 `/help/ooa/`。
robots.txt 仍指向 sitemap 索引，未改动。

### 8.2 权限边界（不可放宽）

- 社区 API `/api/ooa/community/*` 仍全部 JWT 鉴权，未登录访问 `/threads` 返回 HTTP 401。
- 公开帮助中心只发布 `ooa_official` 的官方内容，不发布任何普通用户社区数据。
- 数据生成脚本逐行脱敏；安全提示中的「不要贴 token/口令」保留，内部地址、
  默认口令、本地管理页链接、未知外链一律剔除或拒绝。
- `routes/ooa_help_public.py` 不 import 社区鉴权、不读 `ooa_community_*` 表；
  社区权限模型完全不变。

### 8.3 部署文件与验收

- 生成：`private-docs/jkgj-ooa-api/build_public_help_data.py`
- 路由：`private-docs/jkgj-ooa-api/routes_ooa_help_public.py`
- 模板：`private-docs/jkgj-ooa-api/templates/ooa_help/{index,article}.html`
- 精确补丁：`private-docs/jkgj-ooa-api/deploy_help_patch.py`
  （仅插入蓝图注册与 sitemap 条目；备份 `routes/__init__.py.bak_ooa_help_*`、
  `routes/seo.py.bak_ooa_help_*`）
- 验收：`private-docs/jkgj-ooa-api/verify_public_help_prod.py` **13/13**
  （首页 25 卡片、canonical、25 篇文章全 200、sitemap 分片与索引、
  Article JSON-LD、敏感串 0、社区 API 401）。
