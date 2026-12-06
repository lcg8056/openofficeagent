# jkgj → OOA 统一账号/会员/订单 API 契约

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
主身份源：**jkgj 的 `users` 表**（UUID/Integer id 均以服务端返回为准）
硬性纪律：**全程公网 HTTPS API，禁止 SSH / 直连数据库 / 本地库拷贝**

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
{"code":0,"message":"注册成功","data":{"user":{"id":123,"username":"zhangsan","nickname":"张三"}}}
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
    "user":{"id":123,"username":"zhangsan","nickname":"张三","role":"family",
            "is_provider":false,"is_butler":false,"avatar":"..."},
    "membership":{"plan_code":"free","expire_at":"2027-01-01T00:00:00",
                  "monthly_deal_quota":0,"remaining_deals":0,
                  "allow_long_term_memory":false,"allow_permanent_memory":false}
  }
}
```

### 1.3 `GET /api/ooa/me` — 身份 + 会员 + 权限聚合（启动全局登录用）

请求头：`Authorization: Bearer <JWT>`
服务端：`decode_token` 验签 → 取 `sub` → 查 `User`（status 必须 active）→ `MembershipService.get_user_overview(user_id)` → 返回。

返回：
```json
{
  "code":0,"message":"ok",
  "data":{
    "user":{"id":123,"username":"zhangsan","nickname":"张三","role":"family",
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

### 1.4 `GET /api/ooa/orders?status=&limit=&offset=` — 订单列表

请求头：Bearer。服务端按 `current_user.id` 过滤，**禁止跨用户/跨租户**。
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
- OOA 客户端只保存 token，不从 token 解析身份、不伪造、不自报 `user_id`。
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

## 4. OOA 客户端行为（我会按此实现）

- 登录面板：`POST /api/ooa/login`（失败回落到 `/api/login` 兼容期）→ 存 token + 会员快照。
- 注册面板：`POST /api/ooa/register` → 成功后自动登录。
- 启动全局登录：只存 DPAPI 加密的口令（`CryptProtectData`, `CRYPTPROTECT_UI_FORBIDDEN`），启动时解密 → 静默 `POST /api/ooa/login` → 成功恢复会话；失败显示原因，绝不伪造登录态。用户可在设置里关闭自动登录并清除本地口令。
- 套餐/订单：启动与登录成功后拉 `/api/ooa/me`，页面显示 jkgj 会员档位；管家页订单读 `/api/ooa/orders`。
- 订单中心（2026-12-06 17:xx 新增）：`GET /api/ooa/orders/detail?limit=&offset=` 走 jkgj 统一订单视图（`services.order_view.list_user_orders`，合并 `orders` + `trade_orders` 并去重），返回 uid/source/order_no/title/status_text/amount/created_at/trade_order_id/payable/pay_page_path。**只给 PC 端订单详情页相对路径 `/trade/order/<id>`，不返回 prepay_id/支付参数**；OOA 仅二次确认后 openUrl，密码/验证码/最终确认一律用户本人完成，不代填不代付不批量不自动重试。个人中心「订单与账单」页同时展示 jkgj 真实订单与 OOA 本地 `gateway.db` 用量账单（明确标注非支付订单）。服务端 LLM 接口组 `/api/ooa/llm/*` 已按 `docs/LLM-USAGE-CREDITS-CONTRACT.md` 部署上线。
- 停用 ooa-cloud 账号：OOA 不再调用 `/cloud/auth/*`；旧 `data/user_session.json` 失效提示重新登录。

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

## 7. OOA 社区（账号级论坛，2026-12-06 新增，已部署）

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
- 不按 OOA 本地工作空间分库；本地缓存按 `user_id` 分键，退出登录/换账号立即清空。
- 官方标识 `is_official` 只能由服务端 `is_admin/is_staff` 判定，客户端不能自封；
  置顶/加精/隐藏只有官方账号可调用。

### 7.2 接口清单

Base：`https://www.quannengguanjia.com.cn/api/ooa/community`
鉴权：除健康检查外全部 Bearer JWT；统一 `{code,message,data}` 信封。

| 方法 | 路径 | 说明 |
|---|---|---|
| GET | `/boards` | 板块 + 主题计数 |
| GET | `/threads?board=&sort=&q=&limit=&offset=&mine=` | 主题列表，`sort=latest|hot|essence`，`limit<=50` |
| GET | `/threads/<id>` | 主题详情 + 回复 + 我是否点赞 |
| POST | `/threads` | 发帖，body `{board_code,title,body,actor_type,agent_name,idempotency_key}` |
| POST | `/threads/<id>/replies` | 回复，body `{body,actor_type,agent_name,idempotency_key}` |
| POST/DELETE | `/threads/<id>/like` | 点赞/取消点赞（幂等） |
| POST | `/report` | 举报，body `{target_type, target_id, reason}` |
| PATCH | `/threads/<id>` | 官方运营：`pin|unpin|essence|unessence|hide|restore` |

### 7.3 写入硬约束

- `actor_type` 只允许 `user` / `agent`；`agent` 表示"由我的私人 Agent 代发"，
  **不代表服务端授权 Agent 自主发布**。用户确认闸门在 OOA 客户端 `board_executor`
  执行（一次性令牌 + 急停 + 登录统一授权 + who|when|text 去重），服务端只如实记录。
- 写操作服务端限频：60 秒 6 次、24 小时 50 次；同一 `(user_id, idem_key)` 重试
  返回既有内容 ID，不重复写库。
- 标题 ≤120 字、正文 ≤5000 字；控制字符过滤，客户端按纯文本渲染，不执行社区内容里的 HTML。
- 举报与隐藏只改状态，不物理删除；审计留痕由 jkgj 侧现有日志承担。

### 7.4 验收清单（部署后逐条打勾）

- [x] 无 token → `code:401`；有效 token → `/boards` 返回 5 个板块（18:13 生产实测）
- [x] 发帖带自报 `user_id` → 返回内容的 author.id 仍等于 JWT sub（生产实测）
- [x] 同 `idempotency_key` 连发两次 → 只有一条主题（生产实测）
- [x] 60 秒内第 7 次写入 → `code:429`（生产实测）
- [x] 普通用户 PATCH 官方动作 → `code:403`（生产实测）
- [x] `actor_type=agent` 的帖子在列表显示 Agent 徽标，不等同官方（生产实测）
- [x] 退出登录后 OOA 客户端社区缓存清空，不残留上一账号内容（离屏客户端回归 31/31）
