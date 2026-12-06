# Open Office Agent（OOA）1.0.1 发布说明

一句话：给办公用户的网页效率工作台——一句话描述目标，Agent 自己打开网页、点击、填写、提取、保存。

## 本次包含

- 浏览器自动化内核：打开网页 / 点击 / 填写 / 提取 / 表单填写 / OCR 内容识别 / 截图证据
- 防谎报机制：动作失败如实上报，绝不编造成功
- 登录态持久化：登录一次，跨任务复用，按工作空间隔离
- 首次确认：环境检测 → 后台模型确认 → 积分校验；无用户必填项，模型/倍率/积分由账号服务下发
- 45+ 内置能力、能力中心、驾驶舱界面

## 安装与获取（如实告知）

版本单一事实源 `installer/version.json` 为 **1.0.1**。GitHub Releases 尚无已发布的安装包，
官网也没有下载入口。当前可运行方式是**从源码运行**，或使用内部测试便携 ZIP：
解压 `OpenOfficeAgent-Win64-1.0.1.zip`，运行 `OpenOfficeAgent.exe`。

`OOA-Setup-*.exe` **不存在**：本机未安装 Inno Setup 6，无法生成该产物。
`tools/smoke/verify_release_readiness.py` 当前 **FAIL**（工作树不干净、缺少 tag `v1.0.1`）。
因此请勿把下文视为"已有正式安装包可下载"。

本地 Ollama 是**可选增强**，由用户主动安装、启动、拉取模型，软件绝不静默安装；
没有本地小模型时，登录账号后任务走官方云端。需离线使用要由用户本人完成本地安装与模型下载。

## 用户无需提供

不填 API Key、不填接口地址、不填模型名；用户端不持有明文密钥。
模型与算力由账号服务统一提供，登录账号后按积分使用。旧版"填自己的 API Key / 选服务商"的说法已废弃。

## 校验

内部测试包的 SHA256 见同目录 `SHA256SUMS.txt`，用 `Get-FileHash <文件> -Algorithm SHA256` 核对；
正式包发布后以 Releases 页面附带的校验和为准。

## 已知边界

- 需 Windows 10/11 64 位
- 跨域 iframe 内的表单填写仅 headless 内核支持
- 视觉模型兜底为可选能力，未配置时走 DOM 定位

## 待发布变更（代码已合入，尚未出包 / 未打 tag）

- 🔴 2026-12-06 17:3x **管家中心改为完整功能页**：按用户明确要求，从"信息汇总面板"改为 `QWebEngineView` 承载线上 H5（与 PC/小程序同一份前端，不再是复刻页面）。登录态过桥复用 jkgj 现成的一次性票据：OOA 已登录会话的 Bearer JWT → `POST /api/wechat/webview-ticket` → `data.url`（`/wx/h5?t=<票据>`）→ 服务端消费票据种会话并直接渲染 `/h5/`。票据 120s TTL、单次使用、不落盘、不进日志；WebEngine/profile 惰性创建（仅进入管家页才付成本），构建/切页不弹窗挡入口。站外导航一律交系统浏览器；支付/验证码/实名仍由用户本人在页面完成，OOA 不代填不代付。保留 `refresh()`/`set_tenant()`/`login_requested` 外部契约与页栈索引 4。原 Qt 汇总页 `ui/jkgj_console_page.py` 保留作读接口参考，不再被主窗口构造。
  - ✅ **登录态已实证闭环**（用户关切点）：OOA 已登录 → Bearer JWT 签出**登录票**（`anonymous:false`）→ 服务端种 `enterprise_session`/`remember_token` cookie → H5 渲染出 `window.__IS_LOGGED_IN__ = true`、`window.__USER__ = {id,nickname,username,avatar}`（同一个 jkgj 用户，会员系统同一套）。签票线程在 QThread 内用 `current_session(auto_refresh=True)`，JWT 进 exp 60s 窗口时静默重登，不会误判成未登录；未登录/口令不可用时如实签匿名票并在页内标注「游客态 · 未登录」，绝不伪造登录态。验证 `verify_jkgj_h5_page_1206.py` 36/36；真 WebEngine 实测票据 URL 渲染出标题「全能管家」的完整 H5。
- 新增左导航「管家」与「视图 → 全能管家撮合工作台」入口：早期为 Qt 原生数据面板（概览 + 撮合/订单列表），现已由上面的完整 H5 页替代。
- **身份源改为 jkgj（全能管家）**：注册/登录/会员/订单全走 jkgj 公网 HTTPS API，停用 ooa-cloud 账号；头像/昵称/套餐/权限以 jkgj 服务端返回为准（契约见 `docs/JKGJ-OOA-API-CONTRACT.md`）。
- 启动全局登录：登录时可勾选「启动自动登录」，口令用 Windows DPAPI（机器+当前用户绑定）加密落本机；启动时后台静默重登，失败如实提示、不伪造登录态；账户卡片可一键清除凭据。公共电脑请勿勾选。
- 全程不 SSH、不直连数据库、不本地库拷贝；服务端不可达 / 401 / 403 时如实提示，不伪造数据；接单逐条执行且需二次确认，不批量、不自动重试。
- API 根地址可用统一环境变量 `OOA_JKGJ_BASE_URL`（旧名 `OOA_JKGJ_API_BASE` 仅作兼容读取）或 `config.json` 的 `jkgj_console.base_url` / `api_base_url` 覆盖，仅接受 https。
- 数据中心接口路径统一：所有读接口收敛到 `/api/ooa/{me,orders}`；契约未定义的撮合列表/接单明确返回 `need_contract`，不猜路径、不发未知请求。`ApiResult.data` 统一为信封 `data` 层，个人中心/账户浮窗/管家页口径一致。
- 个人中心与账户浮窗已读 jkgj 服务器会员数据：套餐/额度/成交配额来自 `/api/ooa/me`，未登录或服务端失败如实标注，不再显示"默认套餐"；记忆厚度仍为本地数据。
- 验证：`tools/smoke/verify_jkgj_identity_1206.py` 31/31、`tools/smoke/verify_jkgj_console_1206.py` 35/35、`tools/smoke/verify_data_bridge_1206.py` 20/20、`tools/smoke/verify_personal_center_1206.py` 30/30；`regression.py` 7 场景多次跑偶发 6~7（场景 6 network_wait 本地端口抖动，与账号层无关）。
- 🔴 服务端 `/api/ooa/*` 已实现并部署（2026-12-06 16:46，新增 `routes/ooa_api.py` 独立蓝图，未改现有登录路由）；服务器本机端到端闭环实测通过（注册/登录/me/orders/logout）。
- ✅ 公网连通性复核通过（2026-12-06 16:53）：正式域名是 `www.quannengguanjia.com.cn` → `49.233.210.220`（证书 SAN 覆盖裸域与 www），不带 `.cn` 的 `www.quannengguanjia.com` 不属于本项目、客户端未使用，无需改 A 记录。公网 HTTPS 实测闭环：注册 0 / 登录 200 / me 0（含会员与权限）/ orders 0 / logout 0 / 旧 token 401；探针账号已清理（复查 0）。
- 新增左导航「IM」与「视图 → IM 工作台（本地+管家数据）」入口：独立会话页，统一展示本地租户知识/长期记忆与全能管家只读撮合/订单数据。
- IM 页「Agent 起草」只生成草稿并填回输入框，绝不自动发送；「发送（需确认）」必须二次确认，确认后只落本地会话并留痕，外部发送仍须走既有执行链与频率闸门。
- IM 页数据桥只读：本地按 tenant_id 检索，管家侧透传 OOA access_token 调只读 API；未登录/服务端不可达如实显示，不伪造数据。
- 验证：`tools/smoke/verify_im_workbench_1206.py` 35/35、`tools/smoke/verify_jkgj_console_1206.py` 35/35、`tools/smoke/regression.py` 7/7、`tools/smoke/verify_redline_r3.py` PASS、`tools/smoke/verify_gui_r3.py` PASS。同期把确认卡片事件指纹的回退串显式化为 `text_s` 变量，语义不变，红线契约回归恢复全绿。
- 产品表述校正：定位为**多用户的个人用户软件**，对外/文档/UI 统一用「用户 / 工作空间 / 个人数据域」；IM 页显示「工作空间：…」，配置菜单改「工作空间与记忆」。代码层 `tenant_id` 等仅作数据隔离键保留，网关计费模块的「租户管理」暂不改名（属计量账户概念，待单独统一）。
- 账号全局链路补齐（2026-12-06）：会话过期时间只取服务端 JWT `exp`（不臆造固定时长），到期前 60s 才触发静默重登，且只在后台线程重登；会员补取失败不再被吞，随登录回执如实带出；账户浮窗新增「退出登录」（二次确认 + 后台吊销/清理），管家页 401/403 提供页内登录入口；登录/退出/自动登录成功后统一刷新右上角按钮、账户浮窗、个人中心与管家页；设置侧 profile 数据不再声称「无账号登录系统」。
- 隐私 / 平台消费 / 开放数据审计修复（2026-12-06）：JWT 改用 Windows DPAPI 加密落盘（不再明文存 `user_session.json`，DPAPI 不可用时宁可回执失败也不留明文）；`AuthResult.to_dict()` 与本地个人中心快照去除 token、jkgj user.id 与用量自由文本，用量明细改白名单；右上角按钮/tooltip 不再显示 user_id；验收隔离新增会话与凭据路径；无 tenant / 任意 SQL 插件从 Agent 工具池排除；好友导入与会话三个旁路入口统一 `canonical_tenant`；业务 API 根地址统一剥 `/cloud`。新增 `tools/smoke/verify_data_privacy_1206.py` 18/18。

### 登录 / 订单 / 支付安全加固（2026-12-06，代码已合入待出包）
- `core/user_auth.py`：DPAPI 调用改为持有 `create_string_buffer` 强引用，消除 `pbData` 悬垂指针导致的偶发加密错误/崩溃；明文 `http` 账号服务默认拒绝，只有在 `127.0.0.1` / `localhost` 且显式设置 `OOA_ALLOW_INSECURE_AUTH=1` 时才允许离屏 stub，非本机明文地址即使开开关也拒绝。
- `core/jkgj_api_client.py`：新增统一 `is_trusted_https_url()`，支付入口、升级/充值链接、H5 票据 URL、站外打开按钮全部只接受 https + jkgj 可信域名，拒绝任意外部 https 和 `userinfo` 钓鱼写法（如 `https://quannengguanjia.com.cn@evil.example/`）。
- `ui/jkgj_h5_page.py` / `ui/main_window.py`：H5 使用独立 WebEngine profile；账号态变化时 `clear_session()` 删除全部 cookie，避免 A 退出、B 登录后 H5 仍带 A 的会话；票据 URL 与站外导航均过 host 白名单，不代填、不代付。
- `ui/personal_center_page.py` / `core/personal_center.py`：订单与账单双来源展示（jkgj 订单 + 本地 LLM 用量账单），账单明确标注非支付订单；支付按钮二次确认后只交系统浏览器打开 PC 端订单页，不代付、不自动打开。
- 回归：`verify_jkgj_identity_1206.py` 31/31（新增 DPAPI 强引用静态断言、明文开关静态/动态断言）、`verify_jkgj_h5_page_1206.py` 39/39、`verify_order_billing_1206.py` 40/40、`verify_jkgj_console_1206.py` 35/35、`verify_personal_center_1206.py` 30/30、`verify_data_bridge_1206.py` 20/20。
- 2026-12-06 后续：账号云端调用已收敛到 `/api/ooa/llm/chat`。服务端按 `ooa_llm_models.provider` 从 jkgj 官方凭据库（`llm_central.load_doc()`）取 Key，不再依赖独立 `OOA_LLM_PROXY_API_KEY`；客户端零 Key、响应零 Key/model_id。详见下方“账号级模型代理 chat 上线”章节。

### 账号级模型代理 chat 上线（2026-12-06 18:xx，已部署生产）
- 用户明确授权“实现 `/api/ooa/llm/chat`”。生产已部署：`/www/wwwroot/jkgj/routes/ooa_llm_api.py`，部署前备份 `backups/ooa_llm_api_pre_chat_20261206_183448.py`；服务 reload 后公网未登录 POST `/chat` 返回 401。
- 服务端链路：JWT 判身份 → 官方模型白名单（只下发稳定 key，不下发 provider/model_id/Key）→ 积分预留 → 按模型 provider 从 jkgj 官方凭据库取服务端 Key → 单次不重试调用官方模型 → 按上游真实 usage 结算 / 失败取消预留 → `ooa_llm_usage` + `ooa_llm_admin_audit` 留痕。支持复用已存在的 `reservation_id`，重复结算幂等；消息 1~40 条、单条 ≤20000 字、总量 ≤80000 字，`max_tokens` 服务端硬上限 4096。
- 修复白名单口径：`core/llm_accounting.py::_normalize_models()` 不再把生产未下发的 `model/provider` 当准入硬条件，账号模式按稳定 `key` 工作；`gateway/llm_gateway.py` 账号调用结果透传 `credits / credit_balance / reservation_id`，本地仍不重复计费。
- 生产受控实测：使用一次性探针账号，以 DeepSeek `deepseek-chat`、`max_tokens=1` 发起最小真实调用；返回内容 `P`，prompt/completion = 5/1，结算 1 积分，余额 10000→9999，reservation 状态 `settled`，usage/audit 记录正确，响应无 `api_key/api_url/model_id`。探针账号与 ooa_llm 账本行已全部清理（`probe_users=0`，四类表残留均为 0）。
- 回归：`verify_llm_user_usage_1206.py` 57/57；`verify_order_billing_1206.py` 40/40、`verify_jkgj_identity_1206.py` 31/31、`verify_jkgj_h5_page_1206.py` 39/39、`verify_personal_center_1206.py` 30/30、`verify_data_bridge_1206.py` 20/20。未提交 git、未打 tag、未出包；真机 GUI 需重启加载客户端改动。

### 账号级大模型管理员界面上线（2026-12-06 19:0x，已部署生产）
- 按用户要求“把管理员操作界面做了，我们好像云端已经有平台级管理页”：不在 OOA 桌面端另造后台，直接复用 jkgj 云端平台级管理页；在「技术中心管理台」新增「OOA 积分」页签。
- 生产部署：共用服务 `services/ooa_llm_admin.py`、平台路由 `routes/admin/llm_management.py` 的 `/admin/llm/ooa/*`、OOA JWT 路由 `routes/ooa_llm_api.py` 的 `/api/ooa/llm/admin/*`、前端 `admin_frontend/src/views/gov/OoaLlmAdmin.vue` 与 `DevDept.vue`；前端 `npm run build` 成功，服务已 reload，`jkgj.service` active。
- 管理能力：KPI 概览（账本用户/已启用/不限量/今日调用/今日积分）、模型白名单、会员档位（含 annual 积分）、用户总开关/积分调整、调用审计；调额必须填写原因并二次确认。平台页走管理员会话 + CSRF，OOA 接口走 JWT + `is_admin=true`，两边共用同一服务层，所有写操作逐条审计；`balance=-1` 的不限量账本不会被调额回滚。
- 生产验证：六条平台接口与五条 OOA 管理接口 URL 映射齐全；未登录访问 overview/plan 返回 401；管理员会话下 overview / plan 写入 / 用户调额 / 用户开关 / 模型更新 / 用量审计均 200 且 `code=0`；缺 CSRF 写操作被拒、带 CSRF 后成功；探针数据已清理。
- 回归：`tools/smoke/verify_llm_admin_ui_1206.py` 33/33；`verify_llm_user_usage_1206.py` 57/57、`verify_order_billing_1206.py` 40/40、`verify_jkgj_identity_1206.py` 31/31、`verify_jkgj_h5_page_1206.py` 39/39、`verify_personal_center_1206.py` 30/30、`verify_data_bridge_1206.py` 20/20。未提交 git、未打 tag、未出包；云端管理页仍需管理员账号登录后人工目视确认，OOA 桌面端改动仍需重启 GUI 生效。

### 浏览器代理 Trae 式双栏工作台（2026-12-06 19:2x，代码已合入待出包）
- 按用户反馈“浏览器代理界面乱七八糟：要像 Trae 一样左边对话、右边浏览器嵌入，Agent 动作看得见、可监督、可登录扫码；设置和其它页面用 tab/二级菜单”：浏览器页改为 `browserWorkSplitter` 横向双栏——左侧唯一 `AgentChatPane`，右侧继续复用现有 `QWebEngineView` 标签页与地址栏，不重写浏览器引擎。
- 左侧工具条常驻「接管」「停止」「⋯」：接管直接切到右侧网页，用户亲手登录/扫码/输入验证码；停止复用同一 `AgentRunner.cancel()`，不新增第二套急停；「⋯」收起执行轨迹、任务历史、产出物、浏览器设置、全局设置、新标签与收起辅助面板，右侧画面不再被底部控制台和监管栏挤压。
- 动作可见：Agent 的 step / result / warn / error 镜像到浏览器左对话，1 秒短窗去重；浏览器轨迹不再串进微信页。人工接管弹窗文案改为“右侧嵌入式浏览器窗口”，并在左对话留一条可见监督记录；参数不进聊天，避免敏感值落到界面轨迹。
- 入口与红线：启动默认仍是落地占位页；左导航进入浏览器页直接进入双栏，仍走 `show_legacy()` 唯一入口。页栈 0~8、导航文案、`tab_widget`、`set_active_browser_page()`、急停/确认/脱敏/失败判定全部不变；简洁模式只收起辅助面板，不删除能力。
- 回归：`verify_four_pages.py` PASS（升级为唯一对话实例、横向双栏、接管/停止/二级菜单、事件镜像与去重、右网页文案）；`verify_browser_simple_mode` 31/31、`verify_board_settings` 44/44、`verify_browser_agent_defects` 54/54、`verify_gui_r3` PASS、`verify_im_workbench` 36/36、`verify_commander_p1` 27/27、`verify_community` 44/44、`verify_personal_center` 30/30、`verify_global_settings` 20/20、`verify_account_chain` 31/31、`verify_qa_usability` 59/59、`regression.py` 7/7。未提交 git、未打 tag、未出包；真机 GUI 需重启，实际视觉仍需用户目视确认。

### 站内 IM 全自动接待 + 统一数据真源（2026-12-06 晚间，代码已合入待出包）
- **站内自动接待**（用户拍板「微信人在环 + 站内自动」）：IM 页新增「启动自动接待」，对本地会话里最后一条为对方消息、尚无回复的会话逐条自动起草并落本地会话。低频串行——默认 30s/轮（硬下限 10s，env 只能调慢）、每轮最多 1 条、两次回复间隔 ≥3s；一键停止立即退回纯人工，离开 IM 页自动停。
- **急停 fail-closed**：每轮与落库前两次查全局急停 `KS.allow()`；急停/点窗接管/F12 期间不读队列、不落库、草稿作废；急停模块不可用时保守拒绝，不谎报放行。身份严格匹配，只对本地已知会话对象起草，不搭讪陌生人。
- **不接外部发送链**：自动回复只写本地 `threads.json` + `outbound.jsonl`，`external_send=False`，绝不接微信发送执行器、不发任何外部平台消息。手动「发送（需确认）」的二次确认判据保持不变。
- **统一数据真源**：新增 `core/data_source.py`，一张表声明 9 大数据域的唯一权威写入方与派生只读视图；强制 `tenant_id` 归一到 `__default__`，对微信关系历史 `local` 键做兼容读取（不搬数据、不擦画像）；提供双通道统一会话（微信+站内合并，来源标识门面硬编码不可篡改）。`audit_sources()` 如实暴露已知多副本不一致，不假装已统一。
- **修复两处隐蔽串数据**：①`wechat_relationship` 工作空间键从 `local` 统一到 `__default__`（与 TenantMemory 同源）；②`user_context` 不再读无 `tenant_id` 的插件全局库（曾把 A 用户画像注入 B 用户 system prompt），改走硬隔离的 `TenantMemory`。
- 画像/知识 prompt 统一走并行线的 `core/unified_context.py`（scene=`im_draft`），候选确认制、KB 开关、租户隔离同一判据；本轮数据门面与其互补不冲突。
- 验证：`tools/smoke/verify_im_autoreply_1206.py` 37/37；`verify_redline_r3.py` PASS。改动需重启 GUI 才生效（PYZ/进程内存）。

### IM P0 五项落地（2026-12-06 晚间，代码已合入待出包）
- **P0-1 独立 IM 骨架**：会话列表 + HTML 消息气泡（状态/引用/话题/标记）+ 联系人 + 输入框；按工作空间过滤，会话切换清空显示。
- **P0-2 消息契约与引用**：`core/data_source.py` 的 `DOMAINS` 从 9 域扩到 12 域（新增 `im_message`/`quick_reply`/`im_attachment`）；`read_im_messages()` 统一输出 `message_id/channel/thread_id/parent_id/status/flags/reactions/attachments/external_send`；`quote_last()` 对旧消息用 `legacy-{idx}` 兜底，引用不丢。
- **P0-3 全局话术库唯一真源**：新增 `core/im_quick_reply.py` + `data/quick_replies.db`（**无 `tenant_id` 列，跨工作空间共享**），提供增删改查、关键词匹配（list/JSON/逗号/中文逗号/顿号）、`draft_with_quick_reply()` 只填输入框不发送、`quick_reply_audit` 审计；`describe()` 明确 `shared_globally=True / sole_source_of_truth=True / draft_only=True / external_send=False / learns_from_customer_chat=False`。
- **P0-4 发送预算 + 失败补偿**：新增 `core/im_send_budget.py`，默认 48h/5 条（硬上限 5、窗口下限 1h，env 只能更保守）；`check_budget/count_send/note_inbound` + `queue_failure/list_failures/resolve_failure` 落 `retry_queue.jsonl`，失败只入队、不自动重发。
- **P0-5 广播提及/来源/超时**：`defang_broadcast()` 对 `@all/@everyone/@所有人/全体成员/全体` 插零宽空格；双通道来源由门面硬编码，不接受消息内容覆盖；自动接待草稿超 `AUTO_CONFIRM_TTL_SEC=60s` 一律作废（拒绝），不默认同意落库。
- 手动发送链保持既有闸门不放宽：预算检查 → `ensure_board_consent` → 二次确认 → `board_executor.issue_token/execute`；自动接待仅落本地，`external_send=False`。
- 验证：`tools/smoke/verify_im_p0_1206.py` 38/38、`verify_im_autoreply_1206.py` 37/37、`verify_im_workbench_1206.py` 36/36、`verify_redline_r3.py` PASS、`verify_gui_r3.py` PASS、`tools/smoke/regression.py` 7/7（退出码 0）。改动需重启 GUI 才生效。
- 未完成（按用户拍板留在后续迭代）：微信侧风险告知文案/确认入口、P1 图片文件收发、P2 企微客服/飞书/钉钉官方通道；官方通道「测试连接」语义仍待拍板。

### 微信侧风险告知 + 默认仅草拟不发送（2026-12-06 晚间，代码已合入待出包）
- 用户拍板「维持现状 + 风险告知」落地：`MonitorDock._deferred_init()` 首帧后一次性弹风险告知，默认焦点在「暂不使用」；确认标记独立落 `data/wechat_risk_ack.json`，损坏/读取失败按未确认处理（fail-closed）。
- 微信发送默认收紧：`auto_send_chk` 默认勾选「仅草拟不发送」，策略真源 `twin_policy.draft_only` 默认改为 `True`；只有用户自己取消勾选，才允许在其逐条确认下发送。退出/未确认均保持仅草拟态，全面代理不自动启动。
- 合规文案同步：设置「合规红线」明确默认仅草拟、取消后仍须逐条确认；不宣传微信个人号「自动回复」。
- 验证：`tools/smoke/verify_wechat_risk_1206.py` 18/18。

### IM P1 图片/文件收发（2026-12-06 晚间，代码已合入待出包）
- 新增附件唯一真源 `core/im_attachment.py`：`data/im_workspace/_shared/attachments/<sha前2位>/<sha>.<ext>` 内容寻址去重；类型/大小白名单（图片 10MB、其它 20MB）；系统凭据目录/内部配置拒收；审计不写源路径；每工作空间 `attachments.json` + 全局 `ref_counts.json` + `audit.jsonl`。
- 生命周期：`stage`（选择后 refs=0）→ 用户确认且本地落库成功才 `commit`（refs=1）→ 取消 `discard`、删除引用 `release`；引用归零才清物理文件。取消/切工作空间立即丢弃 stage 附件，不留孤儿引用。
- IM 页新增「选择附件」「导入收到文件」：图片气泡内嵌缩略图，文件显示名称/大小/sha 前缀；附件名进入二次确认与一次性令牌负载；导入文件标记 `imported=True`，不触发自动接待；全程 `external_send=False`。
- 验证：`tools/smoke/verify_im_attachment_1206.py` 37/37；既有 `verify_im_p0_1206.py` 38/38、`verify_im_autoreply_1206.py` 37/37、`verify_im_workbench_1206.py` 36/36 未回退。

### P2 官方通道配置与只读探测骨架（2026-12-06 晚间，代码已合入待出包）
- 设置中心新增「工作 → 官方通道」：企微客服 / 飞书 / 钉钉，用户填 CorpID+客服Secret+Token+EncodingAESKey / AppID+AppSecret+TenantKey / AppKey+AppSecret+RobotCode+AgentId。
- 凭证唯一真源 `core/channel_credentials.py`：复用 `user_auth._dpapi`（机器+当前用户绑定）加密，只存密文与元数据；不明文落盘、不进日志/prompt；通道默认关闭，可单独开关、可断开撤回。
- `core/channels/base.py`：默认「仅格式校验、不联网」，明确标注不代表已连通；用户显式勾选才发官方**只读 token 请求**（企微 `gettoken` / 飞书 `tenant_access_token` / 钉钉 `gettoken`），返回不含 token，成功也不代表获得发送权限。
- 🔴 边界：本轮只完成凭证配置 + 只读探测骨架，**尚未实现官方通道消息收发**，因此不宣称三条通道已"打通"。消息收发仍须在拿到用户凭证后按官方 API 补做，并继续走统一出站闸门、配额本地拦截、失败补偿与逐条确认。
- 验证：`tools/smoke/verify_channels_1206.py` 31/31；`tools/smoke/regression.py` 重跑 7/7（退出码 0；首次 6/7 为已知场景 6 本地网络等待抖动，复跑通过）。`verify_redline_r3.py`、`verify_gui_r3.py` 均 PASS。改动需重启 GUI 才生效。

### 隐私五项决策收口（2026-12-06 晚间，代码已合入待出包）
- **聊天原文保留期**：新增 `core/chat_retention.py`，默认 180 天、脱敏优先（只清正文保留结构化行/统计/锚点），`0`=永久保留；12h 内待回复、手工标注、记忆/候选/确认指纹、语气样例、别的空间数据一律不碰。设置中心「数据管理」页新增天数/自动清理/脱敏优先/语气样例开关 + 预演 + 立即清理（后台线程执行，关闭脱敏优先需二次确认）；启动 2.5s 后台每天最多自动清理一次，状态只记时间戳。按工作空间隔离，预演即实清。验收 `verify_chat_retention_1206.py` 42/42。
- **强制本地-only**：`core/privacy_filter.py` 统一策略，主网关、LLM 适配器直连、headless 直连、browser-use 云端引擎、视觉模型旁路全部堵住；本地不可用时如实失败，不回落云端；本地-only 不查云端额度。云端出站只做手机号/证件/卡号/凭据值级掩码，聊天正文与记忆仍可上云（用户明确拍板）。验收 `verify_local_only_privacy_1206.py` 25/25。
- **用户端零明文 Key**：配置/向导/启动注入/直连 Provider 均不再持有明文 Key；历史 `data/user_session.json` 的明文 `access_token` 读一次即迁到 DPAPI `access_token_enc`。账号云端调用改走 `POST /api/ooa/llm/chat`，服务端用自身凭据并做白名单/预留/结算；`contract_llm_chat()` 不再返回 `need_contract`，服务端未部署时如实报 404/503。验收 `verify_data_privacy_1206.py` 20/20、`verify_llm_user_usage_1206.py` 57/57。
- **市场插件完整性**：安装前强制 HTTPS + SHA256 + Ed25519 验签，公钥只取本机；Zip Slip/符号链接/文件数/解压体积闸门；`permissions` 白名单校验，未知与敏感权限拒绝自动安装；暂存 + 原子替换 + 加载失败回滚旧版，`last_install_error` 如实带出，不再谎报成功。内置 63 个插件发现不受影响。验收 `verify_plugin_install_security_1206.py` 14/14。
- **声明漂移**：`data_source.DOMAINS` 补齐 `leads/retention/reminder/kernel/chat_retention`；后两者明确只存键/清理摘要，不存业务正文。验收 `verify_kernel_store_1206.py` 28/28、`verify_all_boards_tenant_1206.py` 27/27。
- 回归：`tools/smoke/regression.py` 7/7；账号链路/管家页/四页/浏览器缺陷/IM 工作台/全局设置/板块设置均全绿；`verify_im_autoreply_1206.py` 连续两次 37/37。改动需重启 GUI 才生效。
- ✅ 2026-12-06 18:48 生产已重载 `/api/ooa/llm/chat` 并真实联调：无 token 401；探针账号用 `deepseek-chat` 实调返回 `OK`、按实际 token 扣 1 积分；探针数据已清理，复查残留账号 0、`healthz` Blueprint 失败数 0。凭据按 `ooa_llm_models.provider` 从 jkgj 官方凭据库取，不下发 Key。开发者私域 `private-state/sync_passphrase.txt` 是仓库归档口令（已 gitignore、不随用户包分发），不属于产品凭据，未擅自删除。
