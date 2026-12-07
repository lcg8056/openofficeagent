# 全生态身份唯一真源（principal_id）

状态：2026-12-07 用户拍板  
适用范围：智聊、微信代理、企业微信客服、浏览器代理、桌面代理、社区、订单/积分、微信入口绑定、外部 Agent（A2A/MCP/Trae）、设备与全部本地/云端数据域。

## 1. 铁律

1. `principal_id` 是全能管家 `jkgj users` 表签发的稳定 `id` 在全生态契约中的统一名字：不是新表、不是新列、不是新注册体系，不可变、不可自报、不可枚举、不等于手机号。
2. 手机号只是一个 `principal` 的登录凭证与检索键：必须 E.164 归一化、唯一索引、加密存储；检索使用服务端 HMAC 哈希，不裸传明文。
3. JWT `sub` 只能等于 `principal_id`。客户端请求体里自报的 `user_id` / `principal_id` 一律无效。
4. 数据域唯一键为 `jkgj:<principal_id>`。当前现网 `jkgj users.id` 直接提升为 `principal_id` 语义，因此既有 `jkgj:<uid>` 继续有效，不做数据迁移。
5. 手机号不得进入 JWT `sub`、tenant key、URL、日志、trace、LLM prompt、导出主键或任何真正源字段。
6. 用户可见的「智聊号」默认显示为脱敏手机号（如 `138****8000`），并可设置全局唯一别名；对外展示与检索可用手机号，但内部关联永远用 `principal_id`。
7. 换手机号只更新该 principal 的手机号字段；好友关系、会话、积分、订单、绑定、记忆、审计全部按 `principal_id` 保留。

## 1.1 不是单独一套账号体系（防止误读）

- `principal_id` 不是新增账号表、不是新增数据库列、不是新注册接口，它只是 `jkgj users.id` 对外跨生态使用的契约名。
- 注册仍然只走 `POST /api/ooa/register` 并写入全能管家 `users` 表；登录仍然只走 `POST /api/ooa/login`；身份/会员补取仍然只走 `GET /api/ooa/me`；订单仍然只走 `GET /api/ooa/orders`。
- 客户端 `core/user_auth.py::principal_id()` 只是读取并校验 `session.user_id`，不生成新 ID、不落新库、不另开注册链路。
- 生态内其它 Agent / 设备 / 外部账号通过 `owner_principal_id` 归属到这个根，而不是另建一套用户体系。

## 2. 当前阶段兼容策略

- 现网 `jkgj users.id` 已经是服务端签发、稳定、唯一的身份值，本阶段直接把它作为 `principal_id` 对外语义使用，不新增 `principal_id` 列。
- 不另造第二套 ID，不把 `jkgj:<uid>` 改成 `jkgj:<手机号>`，否则历史会话、绑定、积分、租户策略会全量孤儿化。
- 若服务端 `users.id` 后续确认是自增整数且需要跨生态抗枚举，再加一列 ULID 别名与 `users.id` 做 1:1 映射；别名不是 `principal_id`，`principal_id` 仍指 `users.id`。这是未来可选项，不是本阶段阻塞项。
- 任何情况下都不允许用手机号补这个位置。

## 3. 全生态主体模型

`principal_id` 是「人/主体」的根标识。生态里的其它对象通过 `owner_principal_id` 归属到同一个根，不各自造手机号身份：

| 主体 | 标识建议 | 归属 |
|---|---|---|
| 自然人账号 | `principal_id` | 根主体 |
| Agent / 外部代理 | `agent_id` | `owner_principal_id` |
| 设备 / 客户端 | `device_id` | `owner_principal_id` |
| 外部平台账号 | `external_account_id` | `owner_principal_id` + 渠道 |
| 微信入口绑定 | `binding_id` | `owner_principal_id` |

一个 `principal_id` 可绑定多个手机号历史、多个微信号、多个设备、多个 Agent；反过来一个手机号/微信号在同一时刻只能归属一个 `principal_id`。

## 4. 服务端字段与索引（待服务端实施）

```text
users（全能管家既有表；`id` 对外契约名即 `principal_id`，不新增列）
- id                  服务端签发，主键，不可变（对外称 principal_id）
- phone_e164          +8613800138000，加密存储
- phone_hash          HMAC(phone_e164, server_pepper)，唯一索引
- phone_country
- phone_verified_at
- username / email    可选登录名，唯一索引
- status
```

要求：

- 手机号注册/登录时先归一化 E.164，再用 `phone_hash` 查重；重复返回统一的「该手机号已注册」，不泄露账号是否存在。
- 登录接口接受 `account`（手机号 / 邮箱 / 用户名），但只返回 `id`（契约名 `principal_id`）与 `masked_phone`，不返回完整手机号。
- 换号流程同时验证旧号与新号；旧号进入 `phone_history` 冷却期，不立即开放给新用户注册，防号码回收接管。
- 管理后台可按手机号搜索，但搜索结果落到 `principal_id`，之后所有操作按 ID 审计。

## 5. 客户端已落地的守卫

- `core/user_auth.py::principal_id()`：只返回服务端签发的稳定 ID；手机号形态的值一律视为无效身份，fail-closed 返回空串。
- `core/data_source.py::logged_in_workspace()`：数据域只由 `principal_id()` 派生，仍输出 `jkgj:<uid>`；无 principal 时返回空串，写入链继续 fail-closed。
- `core/privacy_filter.py::mask_phone()`：统一脱敏手机号，日志/UI/导出只准用脱敏值；云端出站继续由 `redact_outbound()` 掩码。
- 本地会话、微信绑定、IM 策略、社区数据全部继续以 `jkgj:<principal_id>` 隔离，不变。

## 6. 产品体验口径

- 注册：手机号 + 短信验证码 → 全能管家 `users` 表按现有链路生成 `id`（对外称 `principal_id`）→ 登录签发 JWT `sub=principal_id`。不新增注册接口、不新建用户表。
- 智聊号：默认显示脱敏手机号，可设唯一别名；好友可通过手机号精确查找，但需二次验证，且用户可关闭「允许通过手机号找到我」。
- 加好友：手机号/智聊号只用于查找，服务端解析到 `principal_id`；脱敏名片 → 申请 → 对方同意 → 才写好友关系。好友列表按 `principal_id` 关联，换号不丢好友。
- 换号：好友、会话、积分、订单、绑定零迁移；只换登录凭证。
- 跨生态：同一个 `principal_id` 登录智聊、微信代理、浏览器、桌面代理、社区和订单中心，看到的是同一个身份与权益。

## 7. 验收红线

专项探针 `verify_identity_ssot_1207.py` 锁定：

1. JWT `sub` 语义是 `principal_id`，不是手机号。
2. tenant key 只由 `principal_id` 派生，手机号形态输入返回空串。
3. 手机号在日志/prompt/导出中必须脱敏。
4. 文档与 API 契约不得出现「手机号做主键/租户键」的口径。
5. 既有 `jkgj:<uid>` 兼容性不被破坏。

## 8. 未在本仓库实施

服务端 `users` 表结构、E.164 归一化、HMAC 唯一索引、换号冷却表、管理后台脱敏展示属于服务器仓库工作，需按生产流程（先备份、精确补丁、reload、探针）另行实施。本仓库不声称已改生产库。
