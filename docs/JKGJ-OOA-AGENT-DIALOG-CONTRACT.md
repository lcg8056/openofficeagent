# OOA ↔ 全能管家官方 Agent 受控对话契约（P1 / P2）

日期：2026-12-07
生产域名：`https://www.quannengguanjia.com.cn`
服务端文件：`/www/wwwroot/jkgj/routes/ooa_agent_api.py`
客户端入口：`core/jkgj_api_client.py::JkgjApiClient.contract_agent_dialog()`

## 1. 背景与边界

P0 已完成“官方 H5 回复只读回流 + 左栏候选确认”，确认后只填入右栏输入框，
由本人亲自发送。P1 在其之上新增**服务端受控对话通道**，P2 新增**标准 A2A v1**
入口，让外部 Agent 也能以同一套只读边界接入。

不可放宽的红线：

1. jkgj 是唯一身份源；身份只从 Bearer JWT 的 `sub` 派生，请求体 `user_id` 一律忽略。
2. 回复由 jkgj 既有 `/ai/api/chat/stream` 同一条链产出；不重造模型链路、不伪造回复。
3. 官方卡片、按钮、表单、`booking_state` 只做只读展示，**绝不自动执行**；
   写操作一律 `need_human=true`，由本人在 PC/H5 完成。
4. 一次只处理一条候选；逐条确认；不自动排队、不无人值守批量。
5. 凭据不入 Agent 上下文；外部 Agent 只有 `context_authorized` 为真才带只读上下文。
6. 租户/账号切换立即清空候选、去重与在途结果。

## 2. P1：`POST /api/ooa/agent/dialog`

鉴权：`@ooa_jwt_required()`，未登录统一返回
`{"code":401,"message":"未登录或登录已过期","data":null}`（HTTP 401）。

请求体：

```json
{
  "message": "要咨询的内容，1~4000 字",
  "history": [{"role": "user", "content": "..."}],
  "conversation_id": "可选，字母数字/-/_，<=120"
}
```

- `history` 最多 20 轮、累计 12000 字；超长截断，不扩权。
- 不接受 `user_id`；服务端永远以 JWT `sub` 为准。
- 若官方签名守卫 `REQUEST_SIGN_ENABLED` 已开启，受控桥直接 fail-closed，绝不绕过。

成功响应：

```json
{
  "code": 0,
  "message": "success",
  "data": {
    "reply": "官方 Agent 文本回复",
    "conversation_id": "原样回显",
    "engine": "SIMPLE_QA_EXACT 等真实引擎",
    "need_human": false,
    "source": "jkgj_official_agent",
    "structured": {
      "cards": [], "cards_html": "", "form": null,
      "actions": [], "booking_state": null, "engine": ""
    },
    "trace_id": "官方链路 trace",
    "note": "回复仅供参考；卡片/按钮不会自动执行"
  }
}
```

失败：HTTP 502 + 非 0 `code`，不返回空字符串冒充成功。
审计：`data/ops/ooa_agent_dialog.jsonl`，只记 `user_id / trace / 字数 / 状态`，
不记消息正文。

### 客户端接线

- 管家页候选卡新增第三个按钮「服务端通道提问」。
- 点「填入右栏输入框」：保持 P0 行为，只填不发送。
- 点「服务端通道提问」：后台线程调用本接口，把回复作为**只读事实**回流左栏；
  **不操纵右栏 H5、不点发送、不执行卡片按钮**。
- 两个按钮共用同一 token 去重；一次只能选一个。

## 3. P2：标准 A2A v1

Agent Card（公开只读）：

```text
GET /api/ooa/agent/.well-known/agent-card.json
```

只声明一个技能 `jkgj_dialog_readonly`（只读咨询），
`capabilities.streaming=false`、`pushNotifications=false`、`stateTransitionHistory=false`。
不声明任何写技能、不伪造能力。

JSON-RPC 入口：

```text
POST /api/ooa/agent/a2a
Authorization: Bearer <OOA JWT>
A2A-Version: 1.0
```

支持方法：

- `SendMessage`：从 `message.parts[].text` 取文本，走 P1 同一受控链；
  `configuration.returnImmediately=true` 时返回直接 `ROLE_AGENT` 消息，
  否则返回已终态 task。
- `GetTask` / `CancelTask`：服务端内存任务表，5 分钟 TTL、上限 256 条。
- 其它方法返回 `-32601`。

客户端注册（`core/commander_registry.py`）：

```python
{
    "id": "jkgj_official", "type": "a2a",
    "url": "https://www.quannengguanjia.com.cn/api/ooa/agent",
    "auth_source": "ooa_session", "enabled": True,
    "capabilities": ["a2a", "jkgj", "read", "dialog"],
}
```

`auth_source=ooa_session` 由 `A2AAdapter._token()` 读**当前 OOA 会话 JWT**
（`current_session(auto_refresh=False)`，绝不在 GUI 线程刷新）；未登录时为空串，
服务端 401，适配层如实失败。

所有外部派发仍走 `CommanderKernel` 单飞锁与 `authorized_prompt()`：
未逐次授权只发 goal，不携带任何用户上下文；`allow_always` 一律不采纳。

### ACP 现状（如实说明）

jkgj 官方 Agent 目前只有 Web/H5 对话入口，**没有官方 ACP stdio CLI**。
OOA 现有 ACP 适配器（Trae / Qoder）保持原样，不为 jkgj 伪造 ACP 通道。
若后续 jkgj 官方提供 ACP 命令，再按同一授权口径新增注册项。

## 4. 部署留痕（2026-12-07）

- 备份：`routes/__init__.py.bak_agent_20261207_114935`；新文件此前不存在。
- 使用生产解释器 `/usr/bin/python3.11` 编译通过后，`kill -HUP` gunicorn master 滚动重载。
- 公网实测：
  - Agent Card `GET` → 200；
  - 未授权 `POST /dialog` → 401 统一信封；
  - 一次性探针账号 `POST /dialog` → 200，`engine=SIMPLE_QA_EXACT`；
  - 同一账号 A2A `SendMessage(returnImmediately=true)` → 200 `result.message`。
- 探针账号 `probe_ooa_agent_115143`（uid=2001033186）已通过
  `scripts/account_lifecycle.py purge --apply` 清理，残留为空。
- 未改支付、未代发消息、未放宽任何闸门。

## 5. 已知限制

- A2A 任务表为进程内内存，gunicorn 多 worker 下建议用
  `returnImmediately=true`；跨 worker 轮询旧 task 可能返回“不存在或已过期”，
  这是如实失败，不是成功。
- OOA 会话 JWT 过期后 A2A 调用会 401；需本人重新登录，不自动续期。
- A2A 未授权时沿用 OOA 蓝图统一 `{code,message,data}` 401 信封，而不是 JSON-RPC error 对象；客户端按 HTTP 401 如实判失败，不把该响应当任务终态。
- 官方回复里的卡片只做展示，OOA 不会替用户点任何按钮。
