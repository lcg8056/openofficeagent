# ⚠️ 已废弃（2026-12-06）

本文方向（OOA 做身份源、jkgj 用 RS256 公钥验 OOA token）已被用户推翻。
最新口径：**jkgj 是唯一身份源**，OOA 注册/登录/会员/订单全走 jkgj 公网 API。
请改用 `docs/JKGJ-OOA-API-CONTRACT.md`。本文仅留档，不得据以实现。

---

# 全能管家（jkgj）统一身份与业务 API 契约

状态：**待服务端实现**（本轮只完成 OOA 客户端，未触碰服务器）
日期：2026-12-06
客户端落点：`core/jkgj_api_client.py`、`ui/jkgj_console_page.py`

## 0. 边界与硬约束

1. **唯一身份源是 `ooa-cloud` 的 `users` 表**。jkgj 不复制口令、不建第二套账号体系，只保留一条 `ooa_user_id` 关联和自身业务数据。
2. **身份只认 JWT**：`sub` = OOA `users.id`；`tenant_id` / `role` 服务端回查数据库派生，不信客户端自报、不信请求体。
3. **RS256 非对称验签**：私钥只在 ooa-cloud，jkgj 只持公钥，无法伪造 OOA 身份。
4. **权限服务端判定**：客户端只展示，不自己判权限。
5. **写操作逐条、显式确认、幂等**：不批量、不自动重试；接单重复提交不得重复生效。
6. **不记录 token 明文**：访问日志只记 `sub` 前缀与 `kid`。

---

## 1. RS256 密钥对

### 生成（在 ooa-cloud 服务器执行，一次）

```bash
mkdir -p /etc/ooa-cloud/jwt
openssl genpkey -algorithm RSA -out /etc/ooa-cloud/jwt/ooa_jwt_private.pem -pkeyopt rsa_keygen_bits:2048
openssl rsa -in /etc/ooa-cloud/jwt/ooa_jwt_private.pem -pubout -out /etc/ooa-cloud/jwt/ooa_jwt_public.pem
chmod 600 /etc/ooa-cloud/jwt/ooa_jwt_private.pem
chmod 644 /etc/ooa-cloud/jwt/ooa_jwt_public.pem
```

- 私钥**绝不进 git、绝不进安装包、绝不复制到 jkgj**。
- 公钥通过带外方式放一份到 jkgj 配置目录（如 `/etc/jkgj/ooa_jwt_public.pem`）。
- `kid` 用文件名后缀区分版本，例如 `jwt-2026-12`；轮换时新旧公钥并存，旧 token 自然过期后删旧公钥。

### JWT claims

沿用现有 `private-cloud/security.py::issue_access_token` 的字段，改为 RS256 并加 `kid`：

```json
{
  "sub": "0e6f...-uuid",
  "tenant_id": "tenant_xxx",
  "username": "zhangsan",
  "role": "user",
  "iat": 1765000000,
  "exp": 1765003600,
  "kid": "jwt-2026-12"
}
```

签发改造要点：

```python
# ooa-cloud/private-cloud/security.py
from cryptography.hazmat.primitives import serialization

_PRIVATE_KEY = open("/etc/ooa-cloud/jwt/ooa_jwt_private.pem", "rb").read()

def issue_access_token(user, *, expires_seconds=3600, kid="jwt-2026-12"):
    payload = {...}  # 同上，iat/exp 用 datetime timezone-aware
    payload["kid"] = kid
    return jwt.encode(payload, _PRIVATE_KEY, algorithm="RS256", headers={"kid": kid})
```

### 上线顺序（不能颠倒）

1. jkgj 先上线 RS256 验签与 `/api/jkgj/*` 接口。
2. ooa-cloud 再切换签发为 RS256。
3. 旧 HS256 token 最多再活 1 小时（exp），期间 jkgj 会拒签——这是预期行为，前端显示"需重新登录"即可。
4. 不建议双算法混验（`alg` 混淆风险）；如必须过渡，jkgj 显式 `algorithms=["RS256"]`，不接受 HS256。

---

## 2. jkgj 用户映射

### 方案 A（推荐，不动现有 users 表结构太多）

给 jkgj 现有用户表加唯一列：

```sql
ALTER TABLE users
  ADD COLUMN ooa_user_id VARCHAR(36) NULL COMMENT 'OOA cloud users.id (JWT sub)',
  ADD COLUMN ooa_tenant_id VARCHAR(64) NULL,
  ADD UNIQUE KEY uk_ooa_user_id (ooa_user_id);
```

### 方案 B（独立映射表，完全不碰现有表）

```sql
CREATE TABLE ooa_user_bindings (
  id BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
  ooa_user_id VARCHAR(36) NOT NULL COMMENT 'JWT sub',
  tenant_id VARCHAR(64) NOT NULL,
  jkgj_user_id BIGINT UNSIGNED NOT NULL COMMENT 'jkgj 本地用户 id',
  display_name VARCHAR(64) DEFAULT '',
  role_hint VARCHAR(16) DEFAULT '',
  status TINYINT NOT NULL DEFAULT 1 COMMENT '1=active 0=disabled',
  created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  UNIQUE KEY uk_ooa_user (ooa_user_id),
  KEY idx_tenant (tenant_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
```

### JIT 首次建档流程

1. 验签通过 → 取 `sub` / `tenant_id` / `role`。
2. 查绑定：存在且 `status=active` → 继续。
3. 不存在 → 在一个事务内插入绑定并建/关联 jkgj 本地用户；唯一键冲突时回滚后重新查（并发安全）。
4. `tenant_id` 不一致：以 JWT 为准更新绑定，不信任请求参数。
5. 账号在 OOA 被禁用：jkgj 每次请求都查 ooa-cloud 用户状态，或接受 1 小时内的状态窗口（需在验收清单里明确勾选）。

---

## 3. 鉴权中间件（jkgj 侧伪代码）

```python
def require_ooa_auth(request):
    auth = request.headers.get("Authorization", "")
    if not auth.lower().startswith("bearer "):
        return error(401, "unauthorized", "缺少 Bearer access token")
    token = auth[7:].strip()
    kid = jwt.get_unverified_header(token).get("kid", "")
    pub = PUBLIC_KEYS.get(kid)            # 只认白名单 kid
    if pub is None:
        return error(401, "invalid_token", "未知 kid")
    try:
        claims = jwt.decode(token, pub, algorithms=["RS256"])
    except jwt.PyJWTError:
        return error(401, "invalid_token", "token 无效或已过期")
    sub = str(claims.get("sub") or "")
    tenant = str(claims.get("tenant_id") or "")
    if not sub or not tenant:
        return error(401, "invalid_token", "身份字段缺失")
    binding = find_or_create_binding(sub, tenant)   # 事务 + 唯一键
    if not binding or binding.status != "active":
        return error(403, "forbidden", "账号无访问权限")
    request.ooa_user_id = sub
    request.tenant_id = tenant
    request.jkgj_user_id = binding.jkgj_user_id
    request.role = claims.get("role") or "user"
```

---

## 4. 接口清单

根路径：`/cloud/api/jkgj/*`（经 nginx 反代到后端 `/api/jkgj/*`，见 §6）
统一请求头：`Authorization: Bearer <OOA access_token>`

### 4.1 `GET /me`

```json
{
  "ok": true,
  "user": {
    "id": "jkgj 本地用户 id",
    "display_name": "张三",
    "ooa_user_id": "uuid",
    "tenant_id": "tenant_xxx"
  },
  "role": "user",
  "permission": {
    "can_view": true,
    "can_accept": true
  }
}
```

### 4.2 `GET /overview`

```json
{
  "ok": true,
  "stats": {
    "pending_matches": 12,
    "today_orders": 34,
    "today_deals": 7,
    "today_amount": "1280.00"
  }
}
```

### 4.3 `GET /matches?status=`

```json
{
  "ok": true,
  "items": [
    {
      "id": "M20261206001",
      "demand": "空调维修",
      "provider": "李师傅",
      "status": "pending",
      "amount": "120.00",
      "updated_at": "2026-12-06 14:30:00"
    }
  ]
}
```

### 4.4 `GET /orders?status=`

```json
{
  "ok": true,
  "items": [
    {
      "id": "O20261206001",
      "subject": "上门快修",
      "status": "serving",
      "amount": "120.00",
      "created_at": "2026-12-06 14:00:00"
    }
  ]
}
```

### 4.5 `POST /matches/{id}/accept`

请求体：`{"confirm": true}`

```json
{
  "ok": true,
  "match": {"id": "M20261206001", "status": "accepted"},
  "message": "已接单"
}
```

幂等要求：同一 `id` 重复提交返回 `ok:true` 且状态不变，不得创建第二条记录。

### 4.6 错误格式

```json
{"ok": false, "reason": "中文原因", "code": "unauthorized"}
```

| code | HTTP | 含义 |
|---|---|---|
| `unauthorized` | 401 | 缺 token / 未登录 |
| `invalid_token` | 401 | 签名错/过期/kid 未知 |
| `forbidden` | 403 | 账号禁用/无权限 |
| `invalid_id` | 400 | 缺少或非法记录 ID |
| `need_confirm` | 400 | 未带 confirm=true |
| `not_found` | 404 | 记录不存在 |
| `conflict` | 409 | 状态已变更 |
| `rate_limited` | 429 | 操作过频（低频闸门，服务端也要有） |
| `upstream_error` | 502 | 上游业务库异常 |

---

## 5. 权限映射（服务端判定）

| OOA role | 套餐 feature | jkgj 权限 |
|---|---|---|
| `superadmin` | 任意 | 全部 |
| `admin` | 任意 | 查看 + 接单 |
| `user` | `features.jkgj_match=true` | 查看 + 接单 |
| `user` | 无 | 只读（接单返回 403） |
| `disabled` / `banned` | 任意 | 全部拒绝 403 |

租户隔离：所有查询必须带 `tenant_id = request.tenant_id`，禁止跨租户读。

---

## 6. nginx 路由（注意踩过的坑）

`proxy_pass` 带尾斜杠会**剥掉 location 前缀**。现有 `/cloud/` 就是这么把 `/cloud/ops/login` 变成后端 `/ops/login` 的。两种正确写法选一：

**写法 A（推荐，后端注册在根路径）**

```nginx
location ^~ /cloud/api/jkgj/ {
    proxy_pass http://127.0.0.1:8781/api/jkgj/;
    proxy_set_header Host $host;
    proxy_set_header X-Real-IP $remote_addr;
    proxy_set_header Authorization $http_authorization;
    proxy_ssl_verify on;
}
```

**写法 B（后端保留 /cloud 前缀）**

```nginx
location ^~ /cloud/api/jkgj/ {
    proxy_pass http://127.0.0.1:8781;   # 不带 URI，原样透传
    proxy_set_header Authorization $http_authorization;
}
```

客户端拼的是 `api_base_url + /api/jkgj/...`，默认 `https://www.quannengguanjia.com.cn/cloud`，因此**写法 A 必须把 `/cloud/` 剥掉后后端能接到 `/api/jkgj/*`**。部署前用 `curl` 验证一次实际到达路径。

---

## 7. 验收清单（服务端实现方逐条打勾）

- [ ] 无 `Authorization` → 401 `unauthorized`
- [ ] 篡改签名 / 过期 token / 未知 `kid` → 401 `invalid_token`
- [ ] 禁用账号 → 403 `forbidden`
- [ ] 首次请求 JIT 建档，并发 10 次只产生一条绑定
- [ ] `tenant_id` 只从 JWT/DB 取；请求体伪造 tenant 无效
- [ ] 跨租户查询返回空，不串数据
- [ ] 接单重复提交幂等，不重复生效
- [ ] 日志无 token 明文，只记 `sub` 前缀 + `kid`
- [ ] `GET /overview` 四个统计字段与客户端卡片对得上
- [ ] `curl -H "Authorization: Bearer <token>" https://www.quannengguanjia.com.cn/cloud/api/jkgj/me` 返回 `ok:true`

## 8. OOA 客户端联调开关

```bash
export OOA_JKGJ_API_BASE="https://www.quannengguanjia.com.cn/cloud"
```

未设置时读 `config.json` 的 `jkgj_console.api_base_url`，再回退到上面默认值。客户端**只接受 https**；本地 stub 只能通过代码注入 `base_url`，避免正式包把 Bearer token 发给明文 http。
