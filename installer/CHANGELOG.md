# 智办 增量版本变更日志

本文件是**人读**版本账本；机器判据在 `installer/version.json` 与
`installer/version_history/v<版本>.json`。版本号只增不减（x.y.z 补丁递增），
已发布的增量条目只增不改，改判据文件必须附带私域书面理由。

## v1.0.3 (2026-12-08) — 安全止血、跨云验票与软件内一键更新

- G3 安全止血：`credential_tool.get` 只回 `{username, has_password}`，敏感插件对 Agent 模型隐身但保留用户主动使用。
- 跨云身份：私云以 jkgj `/api/ooa/me` 在线验票建立管控镜像用户，禁止本地口令登录；客户端只对官方私云域携带 jkgj token，非官方域 fail-closed。
- GUI 一键更新：设置页核对新版本后下载+验签，二次确认后安装；验签失败/未登录/worker 忙一律拒绝，`updater.apply()` 闸门未放宽。
- 并行修复：禁止开机自启、EXE 产品图标接入、浏览器/桌面工具与文档口径收口；受保护判据仅口径与测试夹具修正，不放宽判据。
- G1 归集冻结到 1.0.3，按用户指令**不出包**；后续新修改归下一版。

## v1.0.2 (2026-12-07) — 智聊好友与自动聊天闭环

- 服务端 `/api/ooa/contact/lookup`、`/api/ooa/friend/*` 权威接口上线；客户端只认服务端结果，不伪造好友关系。
- 智聊好友资料卡、备注、置顶、免打扰、来源渠道与验证语模板完成；备注只影响展示，不污染会话/发送真源。
- 智聊自动聊天：站内 im 与企微 wecom_kf 授权分离；auto 仍走预算、登录、一次性令牌与统一闸门；同一来文幂等不重发。
- 全量离线/离屏探针通过；服务端 22/22 生产接口探针通过，临时账号已清理。

## v1.0.1 (2026-12-05) — 租户下载包 + 验签链

- 升级包 Ed25519 验签：公钥随包分发，私钥私域保管；`installer/sign_release.py` 提供 keygen/sign/verify，篡改包一律拒绝。
- 统一安装包 + 登录绑定租户：包内不写死 tenant_id，租户身份只从服务端账号派生。
- 同步六处版本镜像到 1.0.1；便携包 zip 重新构建，覆盖 12-02～12-05 微信代理与知识库改动。
- 云端新增租户下载页（按套餐过滤、CSRF + 审计、不代理大文件），见 private-cloud 变更。

## v1.0.0 (2026-08-20) — 基线

- 公开层首个发布：白名单门禁 `align_guard`、插件市场、驾驶舱、网页自动化内核。
- 收工闸：`claim_guard.release` 强制跑 `tools/smoke/regression.py` 七场景。
- 如实记录：tag `v1.0.0` 指向 `b2a003e`，当前 HEAD 已领先 12 个提交，未重打 tag。

## 版本规则（自本基线起生效）

1. 任何发布 bump 必须先改 `installer/version.json` 的 `version`，再同步全部镜像点。
2. 每个新版本必须新增 `installer/version_history/v<版本>.json`，写明变更项与关联锁。
3. 新版本必须打同名 tag `v<版本>` 且指向发布提交；`status: released`。
4. 改判据文件（门禁脚本、workflow、hooks）必须在私域 `justifications/` 写理由，
   否则 `version_guard check-changes` 拒绝。
5. 代码改动命中 enforced 锁的触发路径，必须 `version_guard run-lock` 实跑并生成证据，
   否则 `check-changes` 拒绝；证据绑定锁脚本 SHA256，改锁即失效。
