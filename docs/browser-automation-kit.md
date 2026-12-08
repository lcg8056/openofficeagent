# 浏览器自动化组件手册

面向"自动 AI 浏览器"：用户说一句自然语言，系统自动识别网页、操作元素、完成任务。

## 一、已内置的浏览器动作

自然语言服务（`agent_service.py`）当前支持以下动作，LLM 会根据任务自动选择：

| 动作 | 用途 | 典型场景 |
|---|---|---|
| `navigate` | 打开网址 | "打开某网站" |
| `click` | 点击元素 | "点提交按钮" |
| `fill` | 填输入框 | "在搜索框输入xx" |
| `select` | 下拉框选值 | "选择城市上海" |
| `press` | 按键（Enter/Tab） | "回车提交" |
| `scroll` | 滚动页面 | "往下翻找更多" |
| `wait` | 等待元素出现 | "等加载完成后继续" |
| `back` | 返回上一页 | "回到上一页" |
| `extract` | 提取单个元素文本 | "告诉我标题写什么" |
| `extract_all` | 批量结构化提取 | "采集所有商品标题和价格" |
| `content` | 提取干净正文/Markdown/元数据 | "总结这篇文章" |
| `fill_form` | 一次填完整个表单 | "报名表填写" |
| `login` | 一步登录（填账号密码+提交，自动切密码 tab） | "登录后台" |
| `signup` | 单次网站注册：自动识别表单+逐字填写+真人提交+回执核对 | "帮我注册这个网站" |
| `iframe` | 操作 iframe 内页面 | "读取内嵌表格内容" |
| `dialog` | 预设弹窗处理（自动确认） | "确认对话框" |
| `upload` | 本地文件上传（图片/附件/表格文件） | "上传简历" / "把这个图片传到网页" |
| `form_detect` | 识别页面所有表单字段（类型/label/name/必填/选项） | "看看这个表有哪些字段" |
| `form_plan` | 试映射不写入，预览语义字段落到哪个控件 | "先看看这些字段会填到哪" |
| `auto_submit` | 白名单站点自动提交并校验回执（非白名单拒绝） | "填完直接发布，不用我确认" |
| `read` / `done` | 读取页面 / 结束回答 | 所有任务的收尾 |

## 单次网站注册（core/signup_runner.py）

用户目标"自动注册网站"的落地能力。**一次调用 = 一个用户为自己在某个网站注册一次**。

```python
from core.signup_runner import execute_signup
r = execute_signup({
    "entry_url": "https://example.com/register",
    "fields": {"用户名": "...", "密码": "...", "邮箱": "..."},
    "success_text": "注册成功",
})
# 返回 {ok, submitted, verified, need_human, human_steps, ...} —— 不回显任何字段值
```

也支持传 `profile` 使用 `config/signup_profiles/*.json` 站点模板；`submit:false` 只填不交。主循环一句话即可触发：`{"action":"signup","params":{...}}`。

🔴 合规边界（与[红线](COMPLIANCE-REDLINES.md)一致）：
- **没有批量/并发/循环接口**；批量入队直接拒绝。
- 凭据只在运行时内存里传给页面，不写日志、不写台账、不进返回值；主循环 trace 对密码/验证码/token 自动打码。
- 只做 UI 层真人操作，不用 API、不破解验证码、不伪造指纹/IP。
- **验证码/扫码**和**服务条款/隐私政策勾选**必须真人完成，系统不代劳；遇到时返回 `need_human`，字段已自动填好但**不提交**，不谎报成功。
- 🔴 **trae 式人在环路**：有头模式（`--visible`）检测到需人工项时**当场等待用户操作**，用户填完验证码/勾完条款后系统**自动继续提交**，无需重跑任务；无头模式则发统一 `takeover` 信号挂起，三端均可提示用户。

验证：`verify_signup_runner.py` **18/18**、`verify_signup_e2e.py` **11/11**、`verify_signup_takeover.py` **8/8**（真 Chromium + 可控桩，不依赖 LLM 抖动）。

## 通用表单引擎（core/form_engine.py）

register 的"填空"能力核心。给一组语义字段名即可填任意网页表单，不需要手动找 selector：

```python
from core.form_engine import fill_form, detect_fields, plan
fill_form(page, {"姓名":"张三", "手机号":"13800138000", "城市":"上海"})
```

- **字段识别**：扫所有可见控件，提取 type/label/name/placeholder/required/select 选项，打稳定 `data-oaa-fid` 标记。
- **语义映射**：内置中英文别名 + 可配置领域字典 `config/field_dictionary.json`（紧急程度/开始日期/服务时长/服务对象/年龄/病史/服务类型等，按平台增量维护、可审计）+ 归一化模糊匹配（"手机号"→ placeholder "请输入手机号"）。低置信度(<50)字段**拒绝写入**，防止填错。
- **类型感知**：text/tel/email/number/date/textarea/select/radio/checkbox/contenteditable 各自正确填充，用原生 setter + input/change/blur 事件兼容 React/Vue 受控组件。
- **回读校验**：填完从 DOM 读回实际值比对，不一致如实报失败，绝不谎报成功。
- **双后端**：Playwright(`evaluate`) 与 QWebEngine(`execute_js`) 统一走 `_eval`。
- **文件框**：JS 无法设置，返回 `manual_upload` 提示改走 `upload` 动作（Playwright 真上传）。
- **现代网页穿透**：字段收集递归遍历 light DOM / open shadow root / iframe，用全局注册表 `window.__oaaFields` 直接持有元素引用（fid=索引），填充与回读按索引寻址，绕开顶层 `document.querySelector` 限制。
  - 同源 iframe：JS 内 `contentDocument` 递归遍历（QWebEngine 路径）。
  - 跨域 iframe：Playwright 用 `page.frames` 逐 frame `frame.evaluate()` 扫描（走 CDP，不受同源策略限制）。每个 frame 有独立注册表，字段带 `frame_index` / `frame_url`，填充与回读按 `frame_index` 派发到对应 frame。**多层嵌套（跨域 iframe 内 Shadow DOM）同样支持**。QWebEngine 无 frame 遍历能力，跨域 iframe 只能如实跳过（浏览器安全限制）。
- **自定义下拉**：识别 `role=combobox` / `aria-haspopup=listbox` / `.ant-select` / `.el-select`，填充时点击展开→匹配 `[role=option]` 文本→点击选中，回读从选中项文本确认。
- **异步等待**：`fill_form(..., wait_for_fields=N, wait_ms=8000)` 等字段挂载；detect→fill 之间 DOM 重渲染致索引失效时自动重新识别重填。

自然语言任务里 LLM 优先用 `fill_form` 的 `data` 语义模式；`form_detect`/`form_plan` 用于复杂表单的探查与提交前确认。`form_plan` 的每条映射现在带 `display` / `write_value` / `target`：radio 组展示为"单选组[care_type](77项)；写入: 🧓 老人照护陪护"，不会再把组内第一个选项误当成目标值，用户可据此做可信确认。

验证脚本（真 Chromium）：`verify_form_engine.py`（28/28，含可配置字段字典）、`verify_modern_web.py`（同源 iframe/shadow/自定义下拉 12/12）、`verify_async_wait.py`（异步等待 4/4）、`verify_cross_origin.py`（真跨域 iframe 8/8）、`verify_site_trust.py`（真站只填不提交，20/20，字段级证据 `private-state/site_trust_regression.json`）。

## 自动发布（白名单免确认）

新增 `auto_submit` 动作，用于营销获客类“填完表直接提交”的闭环：

- 策略文件：`config/autopublish_whitelist.json`，按 **host + path 前缀** 授权，带提交按钮文案、响应 pattern、成功文案/URL、回执选择器。
- 白名单命中：自动定位并点击发布按钮 → 等页面/网络落地 → 按成功判据校验 → 提取回执，全程无需人工确认。
- 白名单未命中：返回 `pending_confirm`，**不点击**，Agent 不得改用 `click` 绕过。
- 已点击但未验证成功：返回 `submitted=true / success=false`，并明确提示“勿重复点击”，避免造成重复发布。
- 支持 `dry_run=true` 只预演“将点击哪个按钮”，不产生业务动作。
- 真站预演已确认：发布需求页命中白名单，定位到“📮 立即发布 · 等附近师傅应标”，`submitted=false`，未提交。
- 验证：`verify_auto_publish.py` 15/15 PASS（白名单允许、dry-run 不点、真实提交+回执、非白名单拒绝、trust_level=off 拒绝）。

## 站点模板与营销调度器

把"某个网站怎么自动发布"沉淀成配置，换站点只加模板不改代码：

- 模板目录：`config/site_templates/*.json`。字段含 `name/site/entry_url/login(profile_scope+check_text)/fields(占位符)/submit/wait/rate_limit_per_min/captcha`。
- 自有站样板：`config/site_templates/quanneng_demand.json`，12 个语义字段全部用 `{{content_key}}` 占位符，提交走 `auto_submit`。
- 执行器：`core/marketing_runner.py`。确定性链路：持久化登录 → `fill_form` → `auto_submit` → DOM/网络回执 → 台账。
- 调度：复用 `distributed` 队列（SQLite/Redis），只提供 `enqueue_task()`（**单用户单任务**，幂等去重）；`enqueue_campaign()`（批量）已废弃并直接拒绝。🔴 `run_once()` / `start_worker()` 属存量调度接口，按现行红线**不得用于无人值守循环**，仅供人工发起的单任务消费。
- CLI：`python -m core.marketing_runner schedule --template <名或路径> --content <单次内容JSON> --tenant <租户> [--delay 秒]`；`run-once [--max N]`；`worker`。
- 台账：`data/marketing/<tenant>/ledger.jsonl`，记录任务、回执、是否需要人工核对；不写账号密码。
- 防重复：同任务幂等键；已提交但未验证成功时按 `needs_human_review` 结束，**不重试、不重复发布**。
- 🔴 真人节奏：`core/human_like.py` 逐字打字（press_sequentially+delay）、鼠标真实轨迹（mouse.move steps + down/up）、字段间/阅读停顿。`form_fill(human_like=...)` 与 `auto_submit` 默认走真人鼠标点击（`clicked_by: human_mouse`）。QWebEngine 无原生键鼠 API 时降级并如实标 `degraded=True`。
- 真人限速：默认同租户每分钟最多 1 次提交、同账号只 1 个执行槽、失败不自动重试。
- 验证：`verify_marketing_scheduler.py` 12/12 PASS（桩 + 真浏览器双模式均为 12/12）、`verify_human_like.py` 9/9 PASS、`verify_auto_publish.py` 15/15 PASS（`clicked_by=human_mouse`）。

## 商用边界与安全闸（商业化交付口径）

- **提交分级**：`form_plan` / `fill_form` 只写字段并 DOM 回读；**白名单内的 `auto_submit` 自动提交+回执校验**，白名单外仍不提交、返回 `pending_confirm` 转人工。
- 🔴 **人工介入最小化（默认全自动）**：`core/human_gate.py` 统一判定。导航、填表、语义映射、低置信消歧、登录 tab 切换、白名单提交、回执校验全部系统自动；**只有**验证码/扫码/支付转账/实名认证/新站点首次授权才 `need_human=True`。
  - 登录页遇到"扫码登录 / 密码登录"双 tab → 系统自动切到密码 tab（真人鼠标轨迹），账号密码逐字自动填，无需用户动手。
  - 检测到验证码时，账号密码照样先自动填好，只把验证码这一步留给用户，且**不自动提交**，避免失败/重复。
  - 表单里的验证码/支付/实名等真人专属字段不代填，结果用 `need_human` 字段明确列出。
- **验证码与风控**：不代填短信/图形/滑块验证码，不绕过风控，不伪造浏览器指纹/IP，不破解验证码。
- **凭证**：账号密码只走运行时环境变量或持久化 profile，不写入脚本、日志、证据 JSON 或状态文档。
- **跨域 iframe**：GUI QWebEngine 无 frame 遍历能力，跨域 iframe 自动填报须选择 headless Playwright 链路，不谎报 GUI 支持。**自动路由 headless 尚未实现**（当前需显式选择链路）。
- **如实失败**：低置信、选项不存在、回读不一致、元素失效均明确失败，不把 dry-run 当成功。
- 🔴 **单用户、UI-only、真人节奏（最高原则）**：系统永远只"代替用户做"，不做批量营销/多账号群发；全程只操作浏览器 UI，不调用平台 API；逐字打字、鼠标真实轨迹、真人速度。**不做**：伪造浏览器指纹 / IP 轮换池 / 验证码破解 / 主动对抗风控算法。**如实说明**：拟人化能降低被误判概率，但**不能保证绝对不被风控识别**，任何自动化都有风险。


## 二、组件实现位置

- **动作执行层**：`run_headless.py` 的 `SYSTEM_PROMPT` 与动作分发，负责把 LLM 决策转成浏览器操作。
- **工具箱插件**：`plugins/tools/browser_kit/`，一个插件暴露 16 个 action，主要页面操作通过 JS 执行，兼容 Playwright（headless）与 QWebEngine（GUI）；`auto_submit` 在 Playwright 下额外用 load state 与网络响应做回执校验。
- **页面适配层**：`core/browser_engine.py` 补齐了 `goto/click/fill/evaluate/click/select_option/check/hover/screenshot/scroll_to` 等方法，让原有插件在 GUI 里也能跑。
- **统一网页观察层**：`core/page_adapter.py` + `core/site_profiles.py`。GUI 与 headless 共用同一套快照/定位/点击/填写/抽取/滚动/媒体就绪语义，避免“同一个网站两条代码路径、两种结果”。

### 主流网站统一观察层（core/page_adapter.py）

面对抖音、B站、小红书、知乎、淘宝、京东、12306 等主流站点，旧的“只扫顶层 document”会把 Shadow DOM、同源 iframe、role/aria 自定义组件、SPA 动态内容当作不存在。现在统一做这些事：

- **跨根可见性**：快照递归收集顶层 DOM、Open Shadow DOM、同源 iframe/嵌套 iframe，并给每个元素打稳定 `data-oaa-eid`；跨域 iframe 受浏览器安全限制时上报 `blocked_frames`，不假装看得见。
- **更完整的观察面**：除交互元素外，快照还输出 `media`（video/audio 的 readyState/duration/currentTime/paused）、`uploads`（原生 file input，强制原生上传）、`dialogs`（原生/自定义弹窗，只上报不代点确认）、`gate_signals`（扫码/验证码/登录墙/支付/条款信号）。
- **动作**：`click/fill/extract/extract_all/table/scroll/media_ready/exists` 都穿透跨根；`scroll` 单次滚动/定位到元素，不做无限自动滚动；`media_ready` 能判断“看到了视频占位但还没就绪”。
- **站点提示**：`core/site_profiles.py` 只给“先看哪里、等什么、哪些环节必须交人”的提示，并补齐 `autoplay_media/lazy_load/shadow_heavy/native_upload/requires_human_for_payment` 等观察字段；不猜私有接口、不伪造 UA/IP/指纹、不绕验证码/风控。
- **通用能力，不锁死功能**：覆盖主流电商/短视频/资讯平台及其商家后台子域（`seller.`/`shop.`/`mms.`/`work.`/`fxg.` 等）。商家后台自动标记 `surface=merchant`、`operation_domains`（订单/商品/库存/改价/售后/客服/营销/数据/财务/发货）与 `write_confirm_required=True`。用户能在浏览器里人工做的观察、筛选、填表、上传、导出、草稿、单步操作，Agent 都按同一套通用动作完成；平台差异只沉淀为 profile 与任务模板。
- **消费方**：`core/dom_actions.py`、`run_headless.py`、`plugins/tools/browser_kit/main.py` 已切到同一适配层；`human_takeover.detect_page()` 可直接消费快照里的二维码/验证码证据。

### 跨代理店铺代运营闭环

用户口径：不局限具体功能，浏览器上人工能做的，Agent 都要能做。实现按五段链路拆开，每段都有独立模块与回归：

1. **通用动作**：`core/web_agent_capabilities.py` 定义观察/等待/导航/定位/点击/填表/上传/抽取/导出/媒体/截图/人工接管/桌面抓屏/微信草稿与发送等能力，标注宿主、风险级别、是否逐次确认、证据字段。
2. **平台任务模板**：`core/platform_task_templates.py` 把商家订单巡店、商品改价改库存、售后草稿、数据导出、视频媒体检查、资讯抽取、合规私域承接等编排成通用动作序列；不写私有接口。
3. **总指挥派单**：`core/cross_agent_dispatch.py` 复用 `core/commander_risk.py` 分层，低风险 `auto_policy` 静默派发，高风险 `local_user` 确认卡；只生成计划，不执行动作。
4. **浏览器/桌面/微信协同**：计划带 `host`、`handoffs`、`host_lanes()`；交接载荷只含任务号、租户、步骤号与只读摘要，不带凭据或客户原文。
5. **统一回执与复盘**：`core/cross_agent_receipt.py` 核验每步证据、租户与代理匹配；写操作必须有页面/桌面/聊天实际回读，缺证据即 `failed`，真人未完成即 `needs_human`，按租户隔离落盘且不写 PII。

左侧统一入口已在任务卡生成后输出跨代理计划摘要（模板、步骤数、代理、是否逐次确认），总指挥终态按任务号落一份统一回执；没有逐步证据时如实标 `failed`，不冒充 `verified`。

验证：`tools/smoke/verify_cross_agent_operation_1207.py` **29/29**；本地真浏览器端到端 `verify_cross_agent_e2e_1207.py` **6/6**；`verify_page_adapter_1207.py` **42/42**、`verify_browser_agent_defects_1206.py` **88/88**、`regression.py` **7/7**（含 example.com 公开只读场景）。真实电商后台登录态与真机平台目视仍需用户授权后逐站确认，不把离线回归冒充真机通过。

### 任务级持续执行账本（一句话一路执行到底）

- `core/browser_task_state.py` 是任务级进度与完成判据真源：启动时从一句话派生执行清单（目标 URL / 读取提取 / 填表 / 点击 / 提交 / 弹窗 / 媒体），每步写证据，`done` 前逐项核验；缺项就驳回 `done`，连续驳回 3 次仍不达标则如实降级失败，不谎报完成。
- `run_headless.py` 每步把 `page_adapter` 的 `media / uploads / dialogs / gate_signals / frames / blocked_frames` 完整复制进 LLM 快照；输入裁剪优先保留这些硬信号，只砍正文与普通 DOM。
- 按文字点击彻底切换到统一适配层：顶层 DOM / Shadow DOM 用真实鼠标点击，同源 iframe 用适配层单步点击并标记 `degraded=cross_root_dom_click`，后续必须回读确认。跨域 iframe 仍只上报 `blocked_frames`，不假装看得见。
- `dialog` 不再自动确认：只移交真人（`browser_kit._a_dialog` 返回 `need_human`），升级为统一接管信号，账本记 `human_takeover` 后才允许 `done`。`human_takeover.detect_page()` 同时消费 `gate_signals` 中的扫码 / 验证码 / 支付 / 条款信号。
- 新增 `media_ready` / `table` 动作；复合任务自动把步骤预算提升到 `browser.continuation_max_steps`（默认 30），仍受失败状态机与空转熔断约束。
- 验证：`tools/smoke/verify_browser_task_continuity_1207.py` **37/37**（含真 Playwright 本地夹具「打开 → 跨根点击 → 读取 → done」端到端）。真实平台目视与登录态验收未做，不把离线夹具冒充真站通过。

### 执行期易错点第二轮检修

- 🔴 风险闸门口径统一：`run_headless.py` 旧实现直接调 `action_guard.risk_label`，绕过 `agent_runtime.risk_gate` 的宪法硬判据；现在宪法禁止（如 `evaluate` 内 `fetch`）无论 `allow_high_risk` 与否都硬阻断。`dialog` 只是移交真人的只读动作，不再被当作高风险写动作误拦。
- 任务账本只反映当前页：离开登录/弹窗页后不再用旧 `gate_signals` / `dialogs` 阻断 `done`；历史信号仍进 `all_signals_seen` 供审计。按 selector 点击「提交」时，从快照目标文案补记 `submit` 证据，避免误驳回。本地路径 URL 验收兼容 `%xx` 编码。
- `local_planner` 修掉两处高频误判：URL 不再吞掉紧跟的中文动词；「点击详情按钮，然后告诉我结果」只取「详情按钮」作为可见文案，不再把整句当按钮名。
- `answer_selfcheck` 补上「任务未完成」这一最常见如实失败表述；Agent 如实报未完成时一次收尾、`ok=False`，不再被反复驳回耗尽步骤。
- 跨根读写补齐：`extract` / `extract_all` 优先走 `page_adapter` 跨根抽取；`fill` 在顶层 locator 找不到时降级适配层单步填写并标 `degraded`；`wait` 对跨根元素轮询 `exists`，不再必然超时。
- 验证：`tools/smoke/verify_browser_execution_defects_1207.py` **22/22**。同时把 `verify_page_adapter_1207.py` 中 `exists()` 判据改为真实 bool，消除 `bool(dict)=True` 的假通过。

### 文件上传（upload）用法与边界

- **headless（Playwright）**：真上传。参数 `path`（单文件）或 `paths`（多文件）、`selector`（`<input type=file>` 的 CSS；留空自动探测第一个）、`index`（第几个文件框）。文件必须是本机真实存在的绝对路径，不存在会明确拒绝。
- **GUI（QWebEngine）**：受浏览器安全限制，JS 无法设置 `file input.value`，无法静默上传。Agent 会如实返回"需手动选择"并列出文件清单，由用户在弹出的文件对话框确认——不会谎报已上传。需要 UI 层逐页操作请走 headless Playwright 链路（单页、真人节奏，不做批量上传）。
- 验证：`python private-state/verify_upload_fix.py`（真 Chromium，覆盖旧实现失败/修复成功/自动探测/不存在拒绝）。
- 🔴 注意：Playwright 上传必须走 `locator.set_input_files()`；`page.set_input_files(path)` 是底层双参数 API 的误用，会 TypeError。

## 三、用户怎么用

```bash
# 单次任务
python agent_service.py run --no-gateway "打开xx网站，搜索yy，回答第一条结果"

# HTTP 服务（后台常驻）
python agent_service.py serve --port 8765
# 提交任务：POST /task  {"task":"...", "no_gateway":true}
# 查询结果：GET  /task/<task_id>
```

## 四、扩展新组件

1. 在 `plugins/tools/browser_kit/main.py` 增加 `_a_<动作名>` 方法；
2. 在 `run_headless.py` 的 `SYSTEM_PROMPT` 增加动作说明，并在动作分发处加分支；
3. 在 `private-state/kit_test_page.html` 加测试元素，用真实浏览器验证；
4. 跑 `python tools/align_guard/align_guard.py check-public --root H:/ooa` 确认无敏感信息。

## 五、验证记录

在 `private-state/kit_test_page.html` 上实测（Playwright 真浏览器）：

- `inspect / fill / select / check / click / table / extract / iframe / wait / screenshot / scroll` 11 个 action 全部成功。
- 自然语言端到端：
  - "用 iframe 动作读取框架文字" → 3 步收敛，正确回答"iframe 内容 / 点我"。
  - "用 login 动作登录并回答 msg" → 4 步收敛，正确回答"登录:王经理"。
