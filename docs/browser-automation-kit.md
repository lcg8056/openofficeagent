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
