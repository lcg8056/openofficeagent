# 智办 1.0.17 发布说明

一句话：给办公用户的网页效率工作台——一句话描述目标，Agent 自己打开网页、点击、填写、提取、保存。

## 1.0.17 更新（2026-12-13，云端大脑上线 + 多轮闭环默认开 + 安全 API 口径）

- **云端大脑正式挂到生产**：`/api/ooa/brain/*` 已部署到承载 `/api/ooa/*` 的 jkgj 服务（公网 health 401=鉴权正常）；`plan → receipt → summary` 真机验证 `cognitive_owner=cloud`、无降级。多 worker 下运行态按 `OOA_BRAIN_STORE_DIR` 原子落盘（只存目标哈希/步骤元数据/四态布尔，不存正文），跨 worker/重启可续。
- **总指挥外层多轮闭环默认开启**：`commander.closed_loop.enabled=true`，按回执决策重排再执行；同一步骤跨轮累计失败 2 次即停（不放大到 8 轮）；写/外发/资金/不可逆失败一律不重跑。
- **回执校正不再是盲重试**：内层 `replan_fn` 真吃回执（剔除已核验、失败步置顶、需真人停住）；失败回执不再毒死末尾核验（同步骤只认最新回执，台账仍保留全部尝试）。
- **红线口径修订（用户拍板）**：由"不用 API 替代 UI"改为"**优先 UI，允许安全 API**"——官方公开 API、软件自带安全 API（Office COM）、用户显式提供凭据的 API 可接入；抓包还原/逆向协议/hook/注入仍禁止。`office_com_create` 默认进 Agent 工具池，`desktop_twin.allow_com_office=false` 可收紧。
- **三链统一任务台账**：总指挥 / platform_loop / task_orchestrator 的每步回执写同一份按租户隔离的台账，`summary()` 一次看全成功/失败/需真人/候选与各链计数（控制流仍三条，台账先合一）。
- **跨天立项接线**：目标 `draft→active` 自动登记唤醒计划；唤醒结果写回 `needs_human/next_due_at/轮次`；总指挥页显示时一次性有界唤醒（每租户每次会话一次，无定时器/无常驻循环）。
- **看界面/回执补强**：桌面每步注入 UIA 前台只读观察（1 窗口/≤15 控件/深度≤3，微信跳过，冲突标 needs_check）；写类动作前后回读指纹进 effect_receipt（`verified` 不再恒 False）；四态汇总+轮次在总指挥页与任务卡可见。
- **开发口径入档**：`ARCHITECTURE.md §0·3` 明确云端大模型只在服务端配置，用户端零 Key；`config.example.json` 移除 `${DEEPSEEK_API_KEY}` 误导写法。
- **打包**：`installer/ooa.spec` 补 10 个动态/插件引用模块（task_ledger/perception_bridge/crossday_driver/multiround_replan/receipt_contract/receipt_feedback/cloud_brain_client/office_com_channel/architecture_alignment/tool_receipt_brief）；`make_portable_zip.py` 未传版本时读 `installer/version.json`，不再写死旧版本。
- **边界（如实）**：外层多轮 + 跨天的真机连续目视未补；11 个新核心模块已 `git add -f`（被 `/core/*` 忽略）待提交，change ledger 待 `record`；tag v1.0.17、签名、上传/ops 登记待执行。离屏回归全绿，不等于真机通过。

## 1.0.16 更新（2026-12-12，WebView2 稳定性修复 + 营销全链 W1–W8 与 Agent 执行链扩容 / 尾项收口）

> 本版为**代码收口态**：全部改动已提交纳管、回归与门禁全绿；tag、出包与对外发布按发布清单在逐项确认后执行。1.0.15 及历史能力只增不减，红线与闸门不放宽。

- **P0 修复：WebView2 原生崩溃**。针对安装版打开抖音等页面时出现的 `0x8001010d (RPC_E_CANTCALLOUT_ININPUTSYNCCALL)` 与 access violation，定位为 WebView2 回调派发栈内的嵌套消息泵 / COM 出站重入。`core/webview2_embed.py` 新增 STA 线程级消息泵守卫（同线程已在泵中绝不二次 `DispatchMessageW`，异常时 finally 释放）；`ui/main_window.py` 的 `update_title` 把 `_update_nav_buttons()` 改为异步投递，切断 `loadFinished` 直连槽内的同步重入链。回归 6/6 PASS、浏览器路由 9/0。**真机目视（安装版打开抖音不崩、连续操作不崩）仍待用户在安装版确认，离屏 PASS 不冒充真机通过。**
- **营销全链 W1–W8 精细化**：新增营销工作流引擎（模板/运行态/闸门/回执/恢复/节点级覆盖率），抖音作为首要平台实例（发布红线：禁 sau 真发、dry-run 默认、逐次 confirm、扫码）；GEO 生成式引擎优化执行链、文章软文/朋友圈发布链、效果可见与体检报告、线索入池与成交回执链按同一纲领落地。候选事实标注、缺数写「未采集」、发布/发送/资金/交付逐次 confirm 全部保留。
- **Agent 执行链扩容**：口语一整件事→自动分解→跨网页/桌面/微信/插件连续多步→逐步核验的自主执行主链；宿主注入装配打通 GUI/CLI 的 executor/核验闸门/只读态势（此前四注入参数无人传、真机必 fail-closed 的漏洞已修）；成交回执、线索桥接、微信朋友圈/公众号汇总、行业手册等工具插件只增注册。**真机 GUI 目视与多界面时序仍为 VERIFY。**
- **收口实测**：1.0.16 相关 74 个回归文件全绿；根基门禁 32 文件 / 26 探针 PASS；change-ledger guard PASS（123 项已登记、0 未登记）；version-status check PASS（0 WARN，v1.0.14/v1.0.15 的 status 已按 tag 同步为 released）；version check-version PASS（3 项 WARN，见发布前核对）。
- **边界与待办**：规划中其余项、真机目视（WebView2+抖音、浏览器布局、口语多界面、销售链 Agent 自主调用、微信自动发）与对外发布（GitHub 上传、服务端 patches[]/ops 登记、通知用户、download_ready）均未执行；tag 未打。离屏回归全绿不等于真机通过，也不等于已发布。

## 1.0.15 更新（2026-12-11，关窗留痕 + 增量升级器 + 微信 Qt 修复 + 启动/形态/模型容灾）

- **P0 修复：安装版微信不再弹 Qt 插件错误自动退出**。安装版本拉起微信时报「This application failed to start because no Qt platform plugin could be initialized. Available platform plugins are: windows.」并退出，根因是本软件用 PyInstaller 打包时自带的 Qt6 运行钩子会常驻写 `QT_PLUGIN_PATH`，而微信本身也是 Qt 程序——经 `ShellExecuteW` / `subprocess.Popen` 拉起时会整份继承本软件环境，误加载本软件的 `qwindows.dll`（版本/ABI 不符）导致初始化失败。本版新增外部子进程环境清洗单一真源 `core/child_process_env.py`：给微信拉起、`launch_app`、微信重启三条路径的外部进程一份剔除 Qt 定位变量的环境副本，本进程自身环境与所有安全闸门、确认弹窗、派发与发送语义一律不变。行为回归 8/8 PASS（含真实子进程 OS 级隔离证明）。真机安装端到端目视仍需在出包后确认。

- **多模型硬故障降级**：已登录账号的云端 LLM 调用只在网络错误/5xx/限流/过载/超时等确定性硬故障时，按后台白名单顺序自动换模型重试；合规拒绝、鉴权失败、额度不足绝不重试，不做"用 LLM 选 LLM"。用户在云端白名单加模型即可生效，客户端零发版；回归 41/0。
- **按书面拍板调整默认形态**：启动不再默认全屏、本地模型改为按需懒加载、全屏态放行 Alt+Tab 与 Win（Alt+F4/Ctrl+Esc/Ctrl+Shift+Esc 仍吞）；全部可通过配置或参数恢复旧形态，回归 17/0，未做真机目视。
- **退出取证与版本纳管**：fatal/通知退出/看门狗三个出口写 `exit_evidence.json`，只增日志不改退出判据（18/0）；新增改动即登记、发布前强制核对的版本账本，未登记改动会拦住发布，避免并线漏项。
- **关窗触发归因留痕**：针对"没印象点退出、软件却退出了"的排查需求，在关窗链增加只读取证日志（不改任何关闭/确认/清理语义）：顶栏红色"退出"按钮记 `close_request src=top_exit_btn`；退出确认框点"确定退出"记 `close_confirm choice=yes_exit`；菜单重启记来源 `restart_cockpit`；确认通过开始清理时 `close_confirmed` 附加 `src` 与调用链（只记文件名:函数名，不记用户数据）。下次再出现"意外退出"，看启动日志即可判定是误触、人为确认还是外部关闭指令。
- **增量升级器就绪**：本版起具备"只下载变化文件"的升级能力——1.0.13→1.0.14 实测增量包 55.7MB（完整包 517MB，约 9:1）。升级包与清单均经 Ed25519 签名，逐文件 SHA256 校验，验签失败/哈希不符/版本倒退/基线不匹配一律拒绝安装；安装前自动备份，任一文件失败自动回滚。退出程序后在后台完成升级，不打断使用、不自动重开。安装包改为免管理员的用户目录安装（`{localappdata}\Programs\智办`），使日常运行即可静默自更新。
- **发包前修复（升级器 6 个 P0）**：①启动后后台只读检查并暂存补丁（否则 pending 永不产生、退出钩子空转）；②下载成功路径不再误读已移走的临时文件；③`patch.zip.sig`/`patch.json.sig` 随包落盘（helper 退出后要复验）；④冻结布局下能找 `_internal/installer/update_public_key.pem`；⑤升级器改 onefile 自包含，自复制到 `%TEMP%` 不再因缺 `_internal/python312.dll` 起不来；⑥manifest/delta 收录 private-core `.pyc`（pyc-only 外置），仍排除 `__pycache__`。新增端到端回归 `tests/test_updater_e2e_1211.py` 8/0、既有 `test_updater_1211.py` 7/0，并用构建出的 `ooa-updater.exe` 实跑 prepare→pending→apply→result 全链路通过。
- **启动异步化**：自愈 `on_boot` 的子进程回收/孤儿扫描等重活移到后台，同步段只保留必要状态与误急停清理，针对启动 `window_ready` p90 约 23 秒的长尾；不改闸门、急停或退出语义，行为回归 27/0 PASS。
- **边界**：仅新增可观测日志、升级能力与启动性能改动，不改变任何退出判据、确认弹窗默认按钮或清理顺序；1.0.14 及历史能力全部保留，根基/黄金门禁不放宽。服务端补丁清单接入与真机升级目视按发布清单后续执行。

## 1.0.14 更新（2026-12-11，注册入口内嵌官网 + 登录验证码闭环 + 视觉默认开启）

- **注册入口改为内嵌官网注册页**：原「没有账号？注册」走桌面端内置「用户名+密码」注册（`/api/ooa/register`），与官网「手机号+短信验证码」是两套体系——同一手机号在官网注册后再点注册报「用户名已存在」，且用手机号+密码登录又对不上口令，表现为「注册点不了、登录也进不去」。本版改为内嵌 `QWebEngineView` 加载官网 `/register`，真人完成短信验证码；检测到注册完成跳回登录框并回填手机号，登录仍须服务端真实签发 JWT。桌面端不代填、不读表单、不注入 JS；WebEngine 不可用如实降级到系统浏览器。
- **登录验证码闭环**：服务端 `code=403 + captcha_required`（登录失败≥5 次）不再笼统报「登录失败」。桌面端新增 `issue_login_captcha()` 拉取服务端算术验证码（单次有效、5 分钟、绑定 IP），登录框触发风控时展示算术题输入框，用户作答后由 `challenge_id` 映射为 `captcha_id` 连同 `captcha_answer` 一并重登，服务端验过即清零失败计数——不再要求用户「去官网完成验证后再回来」（官网密码登录本就不走该风控，是死路）。行为回归 6/6 PASS、UI 离屏契约通过；不伪造登录态。
- **视觉随包默认开启（用户书面拍板）**：随包模板 `config.example.json` 增加 `vision` 段 `enabled=true`/`provider=gateway`/`model_key` 空（用户端零明文 Key，走服务端专用凭据与独立积分口径）。对应探针判据由「默认关闭」改为「默认开启且合规」，仍为行为断言、PASS 53/FAIL 0 不降；书面理由 `2026-12-11-1.0.14-vision-default-on.json`。新装用户隐私默认口径由此改变，老用户本机可继续自行关闭。
- **安装引导修复（并入 DSH 在途改动）**：安装包预检缺 VC 运行库时弹出官方下载地址，点「否」直接打开官方页面；不设硬门槛，降级后果如实说明。
- **门禁与边界**：根基门禁 32 文件/26 探针、黄金回归 25 项、登录验证码回归 6/6 全通过；能力只增不减，未改任何闸门判据（视觉默认口径变更经用户书面授权）。真机目视未验项继续有效，不因门禁通过视为真机通过。

## 1.0.13 更新（2026-12-10，封存固化与生产发布版）

- **封存口径**：用户 22:2x 拍板"把未提交未打包代码全部提交、打包、版本封存固化并更新进生产"，本版在 1.0.12 之上补丁递增，不 reset、不移动历史 tag；根基门禁因 `ui/main_window.py`、`core/commander_runtime_fabric.py`、`ui/monitor_dock.py` 三项哈希漂移真实 FAIL，按书面理由把已验证增量 promote 进根基与黄金账本并重取证。
- **交付链**：四仓（root / private-ui-tools / private-core / private-state）精确 add 后提交；打包目录 `dist_1210_2050` 的 1.0.12 包不作为 1.0.13 交付，需从封存后的干净工作区重新出包、签名并生成 SHA256。
- **生产发布**：云端版本登记 stable + HTTPS 包上传、jkgj 服务端代码同步、本机安装替换三项按发布清单执行并逐项留痕；真机目视未验项继续有效，不因门禁通过视为真机通过。

## 1.0.12 更新（2026-12-10，总指挥实时态势 + 统一运行时编组 / 出包版）

- **总指挥实时态势（P0-0）**：六层态势（L0 系统/窗口、L1 浏览器、L2 桌面代理、L3 微信/IM、L4 任务/编排、L5 闸门/风险、L6 用户/环境）每次对话现取；采不到明确写「未采集」，过期数据不冒充当前；用户原文不注入上下文，租户硬隔离。新增 `core/commander_live_context.py`、`core/runtime_log_evidence.py`，回归 28/0、29/0。
- **统一运行时编组 Fabric**：`core/commander_runtime_fabric.py` 把电脑运行数据、桌面真实画面、板块状态、执行事件、回执统一成 `RuntimeEvent`；只读状态源 + 有界上下文融合，计划复用 `cross_agent_dispatch`，执行必须注入既有 executor，Fabric 自身零执行口，缺回执不验收。S10 能力清单只增不减，新增 `fabric.event/state/bridge/receipt`；行为回归 6/0、能力单调 37/0。
- **桌面「能读能懂能执行」闭环**：执行前切到可见桌面台面并复用同一路镜像帧源读一帧；系统状态 + 画面事实转成有界提示进入决策消息；白名单、急停、授权、敏感确认与逐步回读全部保留。桌面态势 52/0、实时态势 23/0。
- **子进程与运行时隔离**：退出/崩溃路径统一回收子进程，避免孤儿 llama-server；桌面截图目录统一走 `user_data_root()`，安装包与用户数据物理分离。子进程回收 27/0、退出无僵尸 22/0。
- **打包补强**：`installer/ooa.spec` 显式声明 `core.commander_live_context`，防止动态 import 被裁剪后安装包静默丢失实时上下文能力。
- **门禁与边界**：根基账本与黄金账本推进到 1.0.12，check-version/public/release 与出包准入真实重跑；新增功能的真机目视（长时间桌面任务、双微信自动投屏、电商全链路等）仍未完成，不因门禁通过视为真机通过。

## 1.0.11 更新（2026-12-10，浏览器代理可用性 + 永久记忆闭环 / 源码固化，不出包）

- **追加最高法 S10：对话窗口全能力只增不减**：用户拍板左侧智办对话框是全能力 Agent、唯一用户执行口径，能力只能递增，不得删减 / 禁用 / 降配 / 回退。宪法新增 S10 与机器可读 `COMMANDER_CAPABILITIES` / `commander_capabilities()`；推翻已验证能力必须用户重新书面拍板 + 新版本 + 书面理由 + 全量回归。人读最高法 `docs/COMPLIANCE-REDLINES.md`、README、全员事故通知同步；新增回归 `tools/smoke/verify_commander_capability_monotonic_1210.py` 19/0（能力基线 ⊆ 当前、S8/S9/S10 在、派发/闸门/编排/回执/历史真源在、离屏对话窗口可构造且历史按钮在场）。边界：这是源码 + 离屏回归固化，未真机目视、未出包。
- **桌面"能读能懂能执行"闭环**：修复总指挥从左侧派桌面任务时右侧页不可见、态势层被清空、Worker 拿空态势的问题——执行前切到可见桌面台面并强制复用同一路镜像帧源读一帧；态势新增只读系统状态（前台/可见窗口/屏幕几何/镜像拦截态），转成有界提示注入决策消息；执行仍走 desktop_tool 白名单、急停、授权、敏感确认与逐步回读，读不到就如实标未采集。新增能力 ID `situation.read` / `situation.understand` / `situation.execute`（S10 只增不减）；回归：能力/态势 28/0、桌面态势 61/0、桌面工具闸门 41/0、桌面控制协调 PASS、最高法 52/0、黄金回归 17 特性 PASS。边界：离屏 + 源码验证，真机端到端待用户现场确认。
- **总指挥统一运行时编组**：新增 `core/commander_runtime_fabric.py` 与架构文档 `docs/ARCHITECTURE-COMMANDER-RUNTIME-FABRIC.md`，把电脑运行数据、桌面态势、板块状态、执行事件、回执统一成 `RuntimeEvent`；提供只读状态源注册、有界上下文融合、计划桥接（复用 `cross_agent_dispatch`）、执行桥接（必须注入既有 executor，Fabric 自身零执行口）与回执核验（无证据不验收）。S10 能力清单再增 `fabric.event` / `fabric.state` / `fabric.bridge` / `fabric.receipt`。回归 37/0；桌面态势 61/0；最高法 52/0；黄金回归 17 特性 PASS。边界：架构骨架 + 离屏回归，未真机端到端、未出包。
- **浏览器代理可用性**：修复 WebView2 同步递归重入导致的 native 崩溃；搜索结果新增页面原文摘录与下一步建议；建立轻量用户意图理解层，杜绝把整句任务原样塞进搜索框；桌面自然说法、平台复合意图、能力标签兜底统一纳入意图审计。
- **最少打扰最高法 S9/B3**：浏览器导航、搜索、滚动、等待、读取、普通点击、非敏感填写、工作单生成、有界重试、断点恢复与回执全部自动执行，不再弹无意义确认框；弹窗只保留资金/发送/发布/删除/敏感信息/外部 Agent 授权与登录扫码验证码等真人接管。高风险动作仍由 `core/action_guard.py` 单点拦截。
- **Agent 连续性**：LLM 瞬断、模型无动作输出、页面快照瞬断全部有界自动续跑；终态迟到回调仍被守卫拦住，不把失败伪装成成功。
- **永久记忆闭环**：`core/agent_data_hub.py` 统一只读快照纳入 `site_memory`；GUI/CLI 共用注入真源；站点提示只取明确域名，www/非 www 归一，跨租户隔离；失败任务、失败动作、敏感 selector 不回写；只有成功终态才沉淀安全 selector，并在 `result["memory_context"]` / `trace_ready.memory_context` 留来源、命中、降级与回写证据。
- **门禁与版本**：黄金回归 17 特性 PASS、根基门禁 18 探针 `FOUNDATION_GATE_PASS`；新增 `tools/smoke/verify_agent_memory_closure_1210.py` 27/0。历史 tag v1.0.0~v1.0.10 只增不改、不 reset；v1.0.10 缺 tag 已按当前发布前 HEAD 补打，1.0.11 新增独立 tag。
- **边界**：仍为源码/门禁固化 + 离屏回归，未真机目视、未出包；历史未验项继续有效，不因门禁通过视为真机通过。

## 1.0.10 更新（2026-12-10，提交层增量守卫 / 不出包）

- **全员增量约束**：新增 `tools/align_guard/incremental_guard.py`，挂到根仓 pre-commit/pre-push 与 private-ui-tools / private-core / private-state 的 pre-commit。任何会话提交前必须真实通过根基门禁（含黄金回归），并对暂存文件做锁命中检查；不通过即阻止提交。
- **过期锁书面退役**：4 个崩溃/挂死的旧锁（`verify_gui_input_slim`、`verify_frontend_reuse_1202`、`verify_mainwindow_startup`、`verify_four_pages`）标 `retired` 并附逐条书面理由；条目与 enforced 计数保留，不删锁、不降数量，其判据已由根基门禁/黄金回归覆盖。
- **版本管理**：v1.0.9 tag 保持不动，新增 v1.0.10 增量与 tag；历史 tag 不移动、不改写，不 reset。
- **边界**：仍为源码/门禁固化 + 离屏回归，未真机目视、未出包；`--no-verify` 属人为绕过，按红线违规处理。
- **【派发能力检验】**：新增 `tools/smoke/verify_dispatch_target_matrix_1210.py`（57/0），检验"一句话→派给哪个板块"判定矩阵：本机窗口动作→desktop、微信发送→wechat、浏览器任务→browser、跨应用私域→orchestrator、显式目标不被偷改、发送/资金/删除/发布需确认、三态不放宽闸门、宪法 S8 不破、每类计划步骤带 host/能力/回执核验。派发链路 16 个回归全绿：alias路由10/0、全板块租户27/0、board consent74、operator契约37/37、board回执33/0、board设置44/0、浏览器嵌入路由11/11、浏览器kit派发18/18、浏览器路由12/0、能力编排26/0、effect回执PASS、显式目标冲突16/0、编排32/0、微信高置信28/0、微信路由failclosed15/0、镜像派发14/14。边界：GUI 内嵌判定链由纯函数真源离屏复现，未真机目视派发后的板块执行。
- **【总指挥综合检验】**：新增 `tools/smoke/verify_commander_comprehensive_1210.py`（29/0），用真实登录租户端到端检验：5 类高风险需确认 / 3 类低风险可自动、建卡零副作用、reject/cancel 不派发、单飞拒绝重复派发、取消后迟到结果不覆盖终态、跨租户任务不串、窗口动作不派 browser/不编排且浏览器任务仍派 browser、私域承接仍可编排、历史按租户隔离且瞬态卡不落库。活跃回归全绿：编排32/0、能力编排26/0、意图歧义13/0、闸门fail-closed16/16、板块回执33/0、operator契约37/37、多用户26/0、微信高置信28/0、终态调度14/0、别名路由10/0。**过期探针如实标注（未伪造/未放宽）**：`verify_commander_layered/send/continuity_1207-1208`、`verify_commander_visible_chat_1207` 等按硬编码旧租户(`verify`/`jkgj:1`)或旧文案(`>智办<`/`展开完整输出`)断言，在"账号即用户/样式重做"口径下 FAIL，属过期探针，已按用户要求归档退役至 `tools/smoke/_archived_expired/`（含书面退役清单 README，逐条说明失败原因与判据由谁覆盖；不删锁、不降数量、不改任何活跃门禁基线，历史发布记录保持史实不动），不计为能力退化。归档后活跃回归与门禁状态不变。
- **【对话历史持久化】重启不再丢历史**：新增 `core/commander_history.py`，把左侧智办对话框的会话按 `jkgj:<uid>` 隔离落本机 SQLite（`commander_dialogs.db`，走 user_data_root），重启后恢复「最近 20 轮 + 当天」到界面，更早的对话留在本地库、对话框顶部「历史」按钮只读检索回看。口径由用户拍板：轮次为主/日期兜底、旧对话本地留存可查、原文落本地+保留期（默认180天）脱敏、绝不上云/不进模型上下文；瞬态确认卡（含令牌/好友原文）不落库。切号按租户重载不串号；未登录 fail-closed。`AgentChatPane`/统一工作区接线，新增回归 `tools/smoke/verify_commander_history_1210.py`（26/0）+ 离屏重启恢复端到端通过。边界：未真机目视、未出包。
- **【事故修复·第0号最高法】智办对话框 = 总指挥 = 唯一用户执行口径**：修复用户在对话框说"把微信界面拉起来到投屏框"却被编成 browser→wechat 多 host 跨场景计划、派给浏览器代理并跳页（WebView2 未初始化失败）的严重错误。新增 `core/platform_task_templates.py::is_local_window_task` 单一真源，本机窗口/应用动作归桌面代理单板块；`match()` 入口与 `build_plan()` 双重防线；GUI `main_window.py` 复用同一真源锁定 desktop、不切浏览器页。宪法新增最高法案 S8（所有 Agent system prompt 生效），红线文档与 README 第 0 号最高法同步。新增回归 `tools/smoke/verify_commander_supremacy_1210.py`（52/0）；相关跨场景/浏览器路由/跨应用链/显式目标冲突/宪法回归全部零回退，黄金回归 PASS。**注意**：根基门禁因工作区既存三处哈希漂移（`ui/agent_worker.py` 漂移非本次改动、`core/agent_constitution.py` 与 `ui/main_window.py` 为本次改动）未 promote，按规矩需版本递增 + 私域书面理由统一处理，不擅自吞并他人在途改动。

## 1.0.9 更新（2026-12-10，黄金回归 / 已实现功能只增不减 / 不出包）

- **黄金回归账本**：新增 `private-state/versioning/golden_regression.json`，按探针记录已实现功能的 PASS 计数与 PASS 标签；后续任何修改都必须复现全部黄金判据，`pass` 不得减少、旧标签不得丢失。
- **只增不减门禁**：新增 `verify_golden_regression_1210`，新增功能只能 `--promote` 追加（版本严格递增 + 私域书面理由），账本条目与功能判据永不回退；`foundation_gate` 把它作为第 18 条探针纳入统一门禁。
- **双锁取证**：新增 `verify_golden_regression_1210` 强制锁；架构路径改动必须重新跑黄金回归与根基门禁并生成绑定脚本哈希的私域证据。
- **边界**：全部为源码/门禁固化 + 离屏回归，未真机目视、未出包；历史 v1.0.8/v1.0.7 的未验项继续有效，不因门禁通过而视为真机通过。

## 1.0.8 更新（2026-12-10，架构根基与防回退版本固化 / 不出包）

- **架构根基门禁**：新增 `private-state/verify_foundation_gate_1210.py`，把 17 条已固化不变量探针收进一条命令串行实跑；任一 FAIL 即整体 FAIL，不采信自述。
- **防回退基线**：新增 `private-state/versioning/foundation_baseline.json`，对 14 个架构关键文件与全部探针脚本记录 SHA-256。哈希要前进必须显式 `promote`，带版本严格递增 + 私域书面理由；回退到历史哈希、静默改判据一律拦截。
- **锁registry**：新增 `verify_foundation_gate_1210` 强制锁，命中架构关键路径的改动必须重新实跑门禁并生成绑定脚本哈希的私域证据。
- **多用户根基**：任务数据槽按「租户+任务实例」隔离；分享确认令牌校验账号归属；微信就绪闸门按「租户+binding」隔离；微信发送先路由真实入口再过闸门；AgentRunner 冻结租户快照，切号后迟到的排队信号/后台结果不得写进新账号。
- **版本管理**：订正 v1.0.7 tag 与 HEAD 漂移——新增 v1.0.8 增量条目并打新 tag，不移动/不改写历史 tag，不 reset、不回退已修代码。
- **边界**：全部为源码/门禁固化 + 离屏探针，未真机目视、未出包；dist 仍为老包，真机未验项见 `installer/version_history/v1.0.8.json::unverified`。

## 1.0.7 更新（2026-12-09，最低 LLM 成本执行闭环五刀 / 不出包）

- **成本闸门**：`desktop_twin.llm_budget_per_task`（默认 1，钳制 0..3）限定单个桌面任务调用云端大模型的次数；预算内才编译，耗尽后由本地失败策略给**唯一安全候选**，无候选如实收口。预算只决定"谁出第一步指令"，**不放宽任何闸门**（`core/desktop_failure_policy.py`）。
- **意图层本地优先**：本地 Ollama 小模型只做工作流分类/槽位抽取/粗里程碑，不喂宪法全文与 OCR 全文；输出仍过严格 `parse_intent()`，本地坏输出回退云端，再失败回退保守清单。来源在对话区如实标注"本地小模型（零云端）/云端拆解/保守清单"。
- **prompt 增量瘦身**：首轮完整注入；后续步只传安全规则摘要、动作名清单（从 `ACTION_SPEC` 自动生成）、回读变化量、未完成里程碑、最近 3 步极简历史。实测 6334 → 1120 字符，**安全禁令一条不删**。
- **工作流目录 5 → 26 类**：新增双击/右键/坐标点击拖拽/粘贴撤销重做全选/查找/首尾导航/刷新/地址栏/全屏/标签切换/等待/控件级巡检点击填写；关键词按最长命中消歧，并列仍回退 fail-closed。
- **成功轨迹沉淀**：只把真实成功且逐项核验过的轨迹泛化成候选工作流（零 LLM、按租户隔离、参数不落明文）；候选默认 pending，**永不自动转正**，须人工给出批准人 + 一次性令牌，且规格严校验后才可装载；装载后仍逐步 `dispatch()` + 回读 + `verify_done()`。
- **顺带修到的真 bug**：工作流历史原先不带子动作名，`verify_done()` 识别不到推进型动作，空转检测对固定工作流失效；现已与逐步 LLM 链历史结构对齐。
- **验收**：五刀专项 33/33 + 18/18 + 30/30 + 26/26 + 38/38，全链回归详见 `docs/CHANGESET-20261209.md`；编译通过。**仍未真机端到端**：五刀均为源码级 + 离屏探针，不得宣称真机验证通过；不 push、不出包，dist 仍为 12-07 老包。

## 1.0.6 更新（2026-12-09，桌面全权自动书面授权收口 / 不出包）

- **桌面全权自动（用户 17:2x 重新授权，18:00 拍板「确认新授权」）**：仅桌面代理场景首帧开启会话级全权监督（`ui/auto_authorize.py::grant_full_authority_on_start`），不落盘、重启失效；仅当 `desktop_full_auto_enabled(tenant)` 确认本租户/本会话/active/full_auto 四项俱全，才向 `CommanderKernel.submit()` / `classify_task()` 传 `desktop_full_auto=True`，读不到一律 fail-closed 退回逐次确认。降级范围**仅限**【资金 / 删除 / 发布 / 发送 / 不可逆】确认闸门；任务卡如实记 `risk_downgraded`，对话区同时说明已放行项与仍需本人项。
- **书面红线边界**：`docs/COMPLIANCE-REDLINES.md` 新增 §8.5——真人专属（验证码 / 短信码 / 支付密码 / 实名 / 人脸 / 指纹 / 虹膜 / 声纹 / 生物识别）、宪法级硬禁止、身份冒用、外部 Agent 逐次授权、F12 / 对话急停 / 点窗接管**永不降级**；微信 / 浏览器 / IM 场景行为零变化；开机自启恒禁、账号域、未登录 fail-closed 不变。
- **口径变迁如实留痕**：17:0x 用户曾在要求书面改写红线后明确退回「低风险直接做、不改写红线」；17:2x 用户**再次明确重新授权**「全部自动不再确认」。本版收口的是后一次授权，不追溯改写前一次结论。私域书面理由 `2026-12-09-1.0.6-full-auto.json`。
- **未真机验收**：全权链目前为源码级实现 + 离屏探针（43/43），**未做真机端到端**——启动状态栏提示、删除/发送类任务确实无确认卡直接派发、真人专属仍弹卡、F12 / 急停随时可断、态势层主动代办不循环，均待真机确认；不得宣称无人值守验收通过。
- 17:28 两处后补接线（`core/commander.py`、`ui/main_window.py`）随本版纳入私域留痕；v1.0.5 已含大部分授权链代码，属封存时未识别的口径漂移，本版以书面理由显式收口，不篡改历史提交。

## 1.0.5 更新（2026-12-09，源码固化 / 不出包）

- **启动即全屏接管（用户口径：启动后全面接管桌面、必须经智办窗口操作）**：`main.py` 启动即装 `ui/fullscreen_host.py`——主窗 `showFullScreen()` + 置顶，默认落桌面代理页；整屏镜像画在智办窗口内，真人点击经 `ui/mirror_actions.py → desktop_twin/human_input.py` 注入到底层真桌面，视觉与交互上原生桌面不可直接触达。抓帧瞬间 `WDA_EXCLUDEFROMCAPTURE` 排除智办自身（`desktop_twin/_capture_exclusion.py`），全屏下仍抓得到真桌面、抓完立即恢复。**Esc 全局热键切换全屏/普通窗口（可用性底线，注册失败则不进全屏、不把用户困住）**；AI 五闸零改动，`action_feed` 仅事后红圈通知。config `desktop_twin.shell_cover_mode=false` 为默认（旧壳不装配）。验收 `tools/verify_fullscreen_host_1209.py` 33/33（离屏+mock，不碰真机热键/真窗口）。
- **口径修正（同日）**：早前记档的"虚拟桌面壳 `ui/shell_cover.py` + DWM 缩略图遮挡层"经用户实测"点不动、无用"已取消（`shell_cover_mode` 默认 false，`main.py` 不装配）；其验收 `tools/verify_dwm_shell_1209.py` 离屏实跑 22/22（"真机热键已注销"一项受 F1 占用情况影响，曾测出 21/22，属测试环境耦合、非运行态缺陷），不再作为交付依据。旧文档所记 28/28 与实际不符，已更正。红线衔接见 COMPLIANCE-REDLINES §8.3。
- **纯镜像全屏专注窗（用户拍板，默认关）**：新增 `ui/mirror_focus.py`——进入全屏时开窗，整屏 1:1 显示完整桌面镜像（1920×1080 含任务栏、无黑边），所有键鼠经窗内操作真桌面；Esc/F11 退出即销毁窗口。config `desktop_twin.mirror_focus_mode` 默认 `false`，用户验证后显式改 true 才启用。`fullscreen_host.enter/exit` 加钩子（受开关控制，失败 fail-closed）。验收 `tools/verify_mirror_focus_1209.py` 26/26（离屏+mock）；红线见 COMPLIANCE-REDLINES §8.4。**真机已验证**（13:45–13:47）：专注窗内部帧确认完整桌面 1:1 铺满含任务栏、无黑边无套娃，Esc 退出专注窗+全屏并恢复主界面。
- **桌面镜像「人工即点即用」（向日葵形态）**：桌面代理页新增一键弹出的置顶悬浮镜像窗（`ui/mirror_float.py`）——实时帧流 8-15fps 三档（省电 2/标准 8/流畅 15，`desktop_twin/human_frame.py`，mss→BGRA 零落盘），用户直接在画面上点击/拖拽/滚轮/打字即操作真实桌面；键盘单键走 VK、字符走 KEYEVENTF_UNICODE、中文走剪贴板粘贴（备份恢复）。人工注入走独立直通执行器 `desktop_twin/human_input.py`（SendInput 绝对坐标）：**保留全局急停、单飞、HUMAN_ 分账审计**，不再占用 AI 的 consent/频率闸门；AI 五闸（`_action_ctx`）一行未放宽。悬浮窗与页内投屏互斥防双注入；Agent 直播/嵌入模式自动停人工注入；隐藏/最小化即停帧流。验收 `tools/verify_human_mirror_1209.py` 40/40（离屏+mock SendInput，不碰真实屏幕）。
- 同日黑板报行动单修复：双自启动清零、单实例锁死 owner 0.02s 立即接管、app.log 主实例文件锁互斥+sink 死亡状态栏告警、私有快照回传 404 静默加固（服务端部署待办）、boot_parent 启动父进程审计、QtWebEngine 强制无障碍树（详见 tools/board/post_1209）。

## 1.0.4 本次更新（2026-12-08）

- 多号轮换：支持多微信账号绑定与轮换值守（账号绑定/入口注册/多号调度/绑定守护），指定窗口 fail-closed 不猜账号。
- 视频内核修复：内置浏览器对抖音/快手/B站视频站自动切换系统 Edge（WebView2）内核，框内播放不再卡 00:00（QWebEngine 编解码缺失根治）；普通网页行为不变。
- 新插件四件套：交付物工作台、线索工作台、运营指标、回复兜底模板。
- 企微客服与社交互动稳定性增强：跨租户安全闸门、敏感审批、急停链路全套压测通过，零 fail-open。
- 总指挥派单断链修复：信号命名遮蔽 QObject.event 导致的「native Qt signal is not callable」已根治。
- 黄金回归基线重建（67脚本/1582断言→精化保留63），判据迁移书面理由留档私域仓。

## 1.0.3 历史内容（2026-12-08）

- G3 安全止血：凭据工具 `get` 只回脱敏摘要；敏感插件对 Agent 模型隐身，仍可由用户在能力面板主动使用。
- 跨云升级/心跳：私云支持 jkgj token 在线验票并建立管控镜像用户；客户端只对官方私云域携带登录态，非官方域 fail-closed。
- 设置页接通一键更新：先下载+验签，再二次确认后安装；验签失败/未登录/后台忙一律拒绝，不自动绕过确认。
- 禁止开机自启、产品图标接入 EXE、浏览器/桌面工具与文档口径收口。

## 1.0.2 历史内容（2026-12-07）

- 智聊好友全链路落地：服务端查号/申请/关系/邀请码/偏好接口上线，客户端服务端权威同步；资料卡、备注、置顶、免打扰、来源渠道与验证语模板完成。
- 智聊自动聊天闭环修正：站内 auto 与企微授权分离、预设授权+预算+令牌+统一闸门逐项执行；同一来文幂等不重复发送；敏感/无授权/离线一律确认或停摆。
- 微信代理与跨代理回归保持全绿；所有写操作仍受急停、租户隔离、一次性令牌与明示代理身份约束。

## 1.0.1 历史内容

## 本次包含

- 浏览器自动化内核：打开网页 / 点击 / 填写 / 提取 / 表单填写 / OCR 内容识别 / 截图证据
- 防谎报机制：动作失败如实上报，绝不编造成功
- 登录态持久化：登录一次，跨任务复用，按工作空间隔离
- 首次确认：环境检测 → 后台模型确认 → 积分校验；无用户必填项，模型/倍率/积分由账号服务下发
- 45+ 内置能力、能力中心、驾驶舱界面

## 安装与获取（如实告知）

版本单一事实源 `installer/version.json` 为 **1.0.4**。GitHub Releases 尚无已发布的安装包，
官网也没有下载入口。当前可运行方式是**从源码运行**；历史内部测试包为 `智办-Win64-1.0.2.zip`，
**不含 1.0.3/1.0.4 改动**，不得当作当前版本交付。

`智办-Setup-*.exe` **不存在**：本机未安装 Inno Setup 6，无法生成该产物。
1.0.3 已按 G1 归集并打 tag，但按用户指令**不出包**；发布门禁 `verify_release_readiness.py`
仅校验"可出包状态"，不代表已有可下载安装包。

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

- 🔴 2026-12-06 17:3x **管家中心改为完整功能页**：按用户明确要求，从"信息汇总面板"改为 `QWebEngineView` 承载线上 H5（与 PC/小程序同一份前端，不再是复刻页面）。登录态过桥复用 jkgj 现成的一次性票据：智办 已登录会话的 Bearer JWT → `POST /api/wechat/webview-ticket` → `data.url`（`/wx/h5?t=<票据>`）→ 服务端消费票据种会话并直接渲染 `/h5/`。票据 120s TTL、单次使用、不落盘、不进日志；WebEngine/profile 惰性创建（仅进入管家页才付成本），构建/切页不弹窗挡入口。站外导航一律交系统浏览器；支付/验证码/实名仍由用户本人在页面完成，智办 不代填不代付。保留 `refresh()`/`set_tenant()`/`login_requested` 外部契约与页栈索引 4。原 Qt 汇总页 `ui/jkgj_console_page.py` 保留作读接口参考，不再被主窗口构造。
  - ✅ **登录态已实证闭环**（用户关切点）：智办 已登录 → Bearer JWT 签出**登录票**（`anonymous:false`）→ 服务端种 `enterprise_session`/`remember_token` cookie → H5 渲染出 `window.__IS_LOGGED_IN__ = true`、`window.__USER__ = {id,nickname,username,avatar}`（同一个 jkgj 用户，会员系统同一套）。签票线程在 QThread 内用 `current_session(auto_refresh=True)`，JWT 进 exp 60s 窗口时静默重登，不会误判成未登录；未登录/口令不可用时如实签匿名票并在页内标注「游客态 · 未登录」，绝不伪造登录态。验证 `verify_jkgj_h5_page_1206.py` 36/36；真 WebEngine 实测票据 URL 渲染出标题「全能管家」的完整 H5。
- 新增左导航「管家」与「视图 → 全能管家撮合工作台」入口：早期为 Qt 原生数据面板（概览 + 撮合/订单列表），现已由上面的完整 H5 页替代。
- 🔴 2026-12-07 00:3x **H5 过桥 智办 统一知识上下文**：`core/h5_context_bridge.py` 只从 `core.unified_context` 的 `jkgj_action` 场景解析，QWebEngine 文档级注入只读 `window.__OOA_UNIFIED_CONTEXT__`；未登录、租户不符、非 jkgj 可信域名一律不注入真实知识，payload 不含 token/uid/tenant_id，切租户立即失效。系统浏览器降级路径不注入。验收 `tools/smoke/verify_h5_context_bridge_1207.py` 27/27；服务端 H5 未改，真机读取需 GUI 重启后联调。
- **身份源改为 jkgj（全能管家）**：注册/登录/会员/订单全走 jkgj 公网 HTTPS API，停用 ooa-cloud 账号；头像/昵称/套餐/权限以 jkgj 服务端返回为准（契约见 `docs/JKGJ-智办-API-CONTRACT.md`）。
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
- IM 页数据桥只读：本地按 tenant_id 检索，管家侧透传 智办 access_token 调只读 API；未登录/服务端不可达如实显示，不伪造数据。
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
- 按用户要求“把管理员操作界面做了，我们好像云端已经有平台级管理页”：不在 智办 桌面端另造后台，直接复用 jkgj 云端平台级管理页；在「技术中心管理台」新增「智办 积分」页签。
- 生产部署：共用服务 `services/ooa_llm_admin.py`、平台路由 `routes/admin/llm_management.py` 的 `/admin/llm/ooa/*`、智办 JWT 路由 `routes/ooa_llm_api.py` 的 `/api/ooa/llm/admin/*`、前端 `admin_frontend/src/views/gov/OoaLlmAdmin.vue` 与 `DevDept.vue`；前端 `npm run build` 成功，服务已 reload，`jkgj.service` active。
- 管理能力：KPI 概览（账本用户/已启用/不限量/今日调用/今日积分）、模型白名单、会员档位（含 annual 积分）、用户总开关/积分调整、调用审计；调额必须填写原因并二次确认。平台页走管理员会话 + CSRF，智办 接口走 JWT + `is_admin=true`，两边共用同一服务层，所有写操作逐条审计；`balance=-1` 的不限量账本不会被调额回滚。
- 生产验证：六条平台接口与五条 智办 管理接口 URL 映射齐全；未登录访问 overview/plan 返回 401；管理员会话下 overview / plan 写入 / 用户调额 / 用户开关 / 模型更新 / 用量审计均 200 且 `code=0`；缺 CSRF 写操作被拒、带 CSRF 后成功；探针数据已清理。
- 回归：`tools/smoke/verify_llm_admin_ui_1206.py` 33/33；`verify_llm_user_usage_1206.py` 57/57、`verify_order_billing_1206.py` 40/40、`verify_jkgj_identity_1206.py` 31/31、`verify_jkgj_h5_page_1206.py` 39/39、`verify_personal_center_1206.py` 30/30、`verify_data_bridge_1206.py` 20/20。未提交 git、未打 tag、未出包；云端管理页仍需管理员账号登录后人工目视确认，智办 桌面端改动仍需重启 GUI 生效。

### 浏览器代理 Trae 式双栏工作台（2026-12-06 19:2x，代码已合入待出包）
- 按用户反馈“浏览器代理界面乱七八糟：要像 Trae 一样左边对话、右边浏览器嵌入，Agent 动作看得见、可监督、可登录扫码；设置和其它页面用 tab/二级菜单”：浏览器页改为 `browserWorkSplitter` 横向双栏——左侧唯一 `AgentChatPane`，右侧继续复用现有 `QWebEngineView` 标签页与地址栏，不重写浏览器引擎。
- 左侧工具条常驻「接管」「停止」「⋯」：接管直接切到右侧网页，用户亲手登录/扫码/输入验证码；停止复用同一 `AgentRunner.cancel()`，不新增第二套急停；「⋯」收起执行轨迹、任务历史、产出物、浏览器设置、全局设置、新标签与收起辅助面板，右侧画面不再被底部控制台和监管栏挤压。
- 动作可见：Agent 的 step / result / warn / error 镜像到浏览器左对话，1 秒短窗去重；浏览器轨迹不再串进微信页。人工接管弹窗文案改为“右侧嵌入式浏览器窗口”，并在左对话留一条可见监督记录；参数不进聊天，避免敏感值落到界面轨迹。
- 入口与红线：启动默认仍是落地占位页；左导航进入浏览器页直接进入双栏，仍走 `show_legacy()` 唯一入口。页栈 0~8、导航文案、`tab_widget`、`set_active_browser_page()`、急停/确认/脱敏/失败判定全部不变；简洁模式只收起辅助面板，不删除能力。
- 回归：`verify_four_pages.py` PASS（升级为唯一对话实例、横向双栏、接管/停止/二级菜单、事件镜像与去重、右网页文案）；`verify_browser_simple_mode` 31/31、`verify_board_settings` 44/44、`verify_browser_agent_defects` 54/54、`verify_gui_r3` PASS、`verify_im_workbench` 36/36、`verify_commander_p1` 27/27、`verify_community` 44/44、`verify_personal_center` 30/30、`verify_global_settings` 20/20、`verify_account_chain` 31/31、`verify_qa_usability` 59/59、`regression.py` 7/7。未提交 git、未打 tag、未出包；真机 GUI 需重启，实际视觉仍需用户目视确认。

### Agent 浏览器操作缺陷第一批全量修复（2026-12-07 00:5x，代码已合入待出包）
- 按只读排查建议顺序修复 **P0 + 7 项 P1 + 6 项 P2**，全部补对应断言，不放宽任何安全判据、不碰真实账号/真实站点/生产配置。
- P0：`AgentRunner.prepare_cleanup()` 先取消并 `wait()` 所有后台 worker，未结束则延迟 `deleteLater()`；主窗口停止任务不再析构运行中的 QThread。
- P1：截图改用真实存在的 `QWebEngineView.grab()` 并以 `save()` 返回值/落盘为准；`classify_result()` 只认 `success is True`，缺键/非 dict 一律失败；动作返回 `need_human` 经 `human_takeover.from_action()` 升级为统一 takeover 弹窗；`risk_label()` 同时检查 `params.text/label/selector` 与快照目标文案，堵住按文字点击发布/提交按钮的绕过；`_process_result()` 首行短路已取消任务，迟到结果不再写轨迹/发完成回执；`dialog` 不再覆盖 `window.confirm`，一律 `need_human`，由真人亲自处理；二维码 `img` 进入 DOM 快照，扫码登录可被主动检测；`browser_kit.wait` 改为 20ms 短轮询并泵 Qt 事件，不再 300ms 连续 sleep 冻结界面。
- P2：`dom_actions.fill` 同时接受 `value/text`；登录提交后必须复核最新页面登录态，点击命中不再冒充成功；网络响应缓存改用页面稳定 token（弱引用表），不再用会复用的 `id(page)`；`playwright_tool.screenshot` 只能写 `save_dir` 内，拒绝绝对路径越界和 `..`；`browser_use_tool` 异常路径在 `finally` 关闭浏览器；`snapshot_error` 必须让任务 failed，不再降级为空快照继续决策。
- 回归：`verify_browser_agent_defects_1206.py` 从 54/54 增至 **88/88**；全量矩阵通过——四页 PASS、简洁模式 31/31、板块设置 44/44、GUI 红线 PASS、IM 工作台 36/36、总指挥 27/27、社区 44/44、全局设置 20/20、账号链路 31/31、可用性 59/59、`regression.py` 7/7、管理员界面 33/33、LLM 用量 66/66、订单账单 40/40、身份 31/31、H5 页 44/44、个人中心 32/32、数据桥 20/20、多用户并发 33/33、持久化 27/27。管理员界面脚本一条旧字符串断言按现行更强 SQL（`IF(balance<0, balance, GREATEST(0, balance + :d))`）更新，产品实现未改。
- 操作提醒：离屏跑 `verify_four_pages.py` 等 GUI 脚本必须先设 `OOA_SKIP_SCENE_PACK=1`，否则首次启动场景包模态框会卡住事件循环。未提交 git、未打 tag、未出包；客户端改动需重启 GUI 生效，真机视觉/扫码接管仍需人工目视确认。

### 全能管家 H5 启动后台预加载（2026-12-07 09:3x，代码已合入待出包）
- 按用户反馈「H5 页面要点管家菜单才加载，太慢」：`MainWindow` 首帧后由启动全局登录回执触发 `_preload_jkgj_h5()`，静默构造 `JkgjH5Page` 并走既有一次性票据加载完整 H5；自动登录成功/失败/无凭据都触发，避免"先匿名票、登录后又重签"的抖动。
- 触发时序：登录回执后延后 800ms 再预加载，另留 6s 兜底 timer 应对登录线程自身异常；`_h5_preload_requested` 保证单次幂等，不轮询、不无人值守、不新增急停。
- 不抢用户入口：预加载不切页栈当前页、不弹模态框、不抢焦点；构造失败只写状态栏并保留用户点菜单时正常重试。`_ensure_jkgj_page(silent=True)` 只给后台预加载使用，手动入口仍保留可见错误提示。
- 边界不变：WebEngine/profile 仍在首帧后才创建，模块顶层不导入 QtWebEngine；签票仍在 QThread；票据不落盘、不进日志；站外导航闸门、游客态/已登录如实标注、不代付、不自动重试、账号态变化清 cookie 全部保持。
- 回归：`verify_jkgj_h5_page_1206.py` 44→**50/50**，`verify_four_pages.py` PASS（新增单次幂等/不抢页断言，桩替身不发网络）；全量矩阵复跑：浏览器缺陷 88/88、简洁模式 31/31、板块设置 44/44、GUI 红线 PASS、IM 36/36、总指挥 27/27、社区 44/44、全局设置 20/20、账号链路 31/31、可用性 59/59、`regression.py` 7/7、管理员界面 33/33、LLM 用量 66/66、订单账单 40/40、身份 31/31、个人中心 32/32、数据桥 20/20、多用户并发 33/33、持久化 27/27、红线 PASS。`stability_suite.py` 最终 **CORE 11/11 + EXTRA 2/2 PASS**。
- 测试夹具同步（非产品判据放宽）：IM 工作台两条旧断言按 2026-12-07 已落地的分栏/统一快照口径更新（草稿落右栏 composer、画像走 `agent_data_hub`）；`verify_mainwindow_startup.py` 给启动后台预加载补 H5 桩替身、用 `os._exit` 带出真实退出码并对事件流断言做有界等待，避免 Qt teardown 127 与启动期 QTimer 插队造成假 FAIL；稳定性中 `regression.py` 场景6 曾抖动一次，复跑通过。
- 未提交 git、未打 tag、未出包；客户端改动需重启 GUI 生效。

### 管家页恢复左侧 Agent 对话（2026-12-07 10:2x，代码已合入待出包）
- 用户真机反馈「H5 自动加载出来了，但左边对话栏没了」。核实为当前选中的是「管家」页：它是此前按用户要求复用的完整 H5 全屏页，而 Trae 式左侧 Agent 对话只在「浏览器」页；启动预加载没有改布局。
- 按用户拍板把管家页改为 Trae 式双栏：左侧 `AgentChatPane`（独立任务对话、Agent 轨迹、输入框），右侧仍是同一份线上 H5 与同一套票据登录态。H5 功能、登录过桥、统一知识注入、站外导航闸门、不代付/不自动重试全部不变。
- 左栏提交走主窗口同一 `_run_agent(text, from_chat=True)`，不新增旁路发送口；右栏「接管」只把焦点交给 H5，真人亲自登录/扫码/验证码/支付，Agent 不代填。切到管家页自动把光标放进左侧输入框。
- 回归：`verify_jkgj_h5_page_1206.py` 从 50/50 增至 **57/57**（新增左对话栏、右 H5 容器、双栏不可折叠、统一 `_run_agent` 与对象级断言）；`verify_h5_context_bridge_1207.py` 27/27、四页/启动/红线/GUI 与稳定性套件复跑通过。未提交 git、未打 tag、未出包；真机 GUI 需重启目视。

### P0：官方 Agent 回复只读回流 + 候选确认（2026-12-07 10:4x，代码已合入待出包）
- 按用户拍板顺序先做 P0，不碰服务端、不接 A2A/ACP、不消费生产会话/游标。
- **只读回流**：`JkgjH5Page` 只在 H5 加载完成后轮询 H5 自己渲染的 `#chat-messages .msg.msg-ai:not(#typing-indicator)`；跳过打字机半句话、用户气泡和系统提示，按文本指纹去重。回流到左栏时明确标注「官方管家回复 · 只读事实，未经你确认不代表已执行」，不冒充用户 Agent 自己的结论。
- **候选确认**：左栏输入不再跳浏览器页跑 `_run_agent`，而是生成候选确认卡（`填入右栏输入框` / `跳过`）。一次只留一条未处理候选，账号态/租户变化立即清空。用户点确认后 `fill_h5_input()` 只写 `#chat-input` 并聚焦，**绝不调用 `sendMessage()`、不点发送按钮**，由用户亲自核对并发送；跳过则不改动右栏。
- 红线不变：不自动发送、不连续对话、不拿 H5 票据/session、不跨租户回流、不读用户气泡/系统提示；急停/F12、逐条确认、身份明示、频率闸全部保持。
- 回归：`verify_jkgj_h5_page_1206.py` 扩到 **73/73**（新增只读来源、streaming 不回流、去重、候选一次一条、跳过、填入 JS 不含发送函数等断言）；相关 GUI/红线/稳定性复跑通过。未提交 git、未打 tag、未出包；真机 GUI 需重启目视。

### P1 服务端受控 API + P2 标准 A2A（2026-12-07 12:0x，服务端已部署 / 客户端待出包）
- 契约文档：`docs/JKGJ-智办-AGENT-DIALOG-CONTRACT.md`。身份只从 智办 JWT 的 `sub` 派生，请求体 `user_id` 一律忽略；官方回复由 jkgj 既有 `/ai/api/chat/stream` 同一条链产出，不重造模型、不伪造回复；卡片/按钮/表单只做只读展示，`need_human` 如实标注，智办 不代执行任何写操作。
- **P1**：生产新增 `routes/ooa_agent_api.py`，`POST /api/ooa/agent/dialog` 用蓝图专用 JWT 闸门，聚合官方 SSE 的 `content / choices.delta.content / reset / cards / form / action / booking_state / engine / trace_id`；签名守卫开启时 fail-closed，不绕过；审计只记 uid/trace/字数/状态，不记正文。客户端新增 `JkgjApiClient.contract_agent_dialog()`；管家页候选卡新增「服务端通道提问」按钮，后台线程调用并把回复作为只读事实回流左栏——**不操纵右栏 H5、不点发送、不执行按钮**；与「填入右栏输入框」共用同一 token 去重，一次只选一个。
- **P2**：生产公开只读 Agent Card `GET /api/ooa/agent/.well-known/agent-card.json`，只声明 `jkgj_dialog_readonly` 一个只读技能；`POST /api/ooa/agent/a2a` 实现标准 `SendMessage / GetTask / CancelTask`，`returnImmediately=true` 返回直接消息。客户端注册表新增 `jkgj_official`（A2A，`auth_source=ooa_session`），`A2AAdapter._token()` 只读当前会话 JWT（`auto_refresh=False`），未登录如实 401；所有派发仍走总指挥单飞锁与 `authorized_prompt()` 逐次授权，不采纳 `allow_always`。**jkgj 没有官方 ACP stdio CLI，未伪造 ACP 通道**，现有 Trae/Qoder ACP 适配器不变。
- 生产留痕：备份 `routes/__init__.py.bak_agent_20261207_114935`；用 `/usr/bin/python3.11` 编译后 HUP 滚动重载，2 个 worker 全部更新。公网实测 Agent Card 200、未授权 401、受控对话 200（`engine=SIMPLE_QA_EXACT`）、A2A `SendMessage` 200；本地真实适配器握手 + 发送通过。两个一次性探针账号已 purge，残留为空。
- 回归：`verify_agent_dialog_p1_p2_1207.py` **43/43**；既有 H5 73/73、总指挥 27/27、四页/启动 PASS、浏览器缺陷 88/88、IM 工作台 36/36、易用性 59/59 全绿。改动需重启 GUI 才生效；未提交 git、未打 tag、未出包。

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
- 本机测试配置（2026-12-06 22:0x）：按 jkgj 服务器 `/www/wwwroot/jkgj/.env` 的真实参数，已写入并启用**企微客服**通道（CorpID / 客服 Secret / 回调 Token / EncodingAESKey 四项）。状态文件 `data/channel_credentials.json` 只存 DPAPI 密文，校验无明文；设置面板打开会自动回填（密码框显示）。本机与服务器均无飞书/钉钉真实凭证，未臆造、未配置。

### A+B：业务上下文接入 + 企微客服双向消息（2026-12-07 凌晨，代码已合入待出包）
- **A 业务上下文**：新增 `core/im_business_context.py`，会话级绑定独立落 `data/im_workspace/<workspace>/bindings.json`，来源只由可信适配器写常量（`im|wecom_kf`），消息体自称 channel 一律忽略；只读聚合本地 LeadHub/RetentionHub 与 jkgj `/api/ooa/orders|matches`，失败如实标注、不伪造。手动起草把 business 段优先注入 prompt（4000 字截断前），自动接待也注入同一 business 段；UI「数据上下文」新增业务绑定与上下游事实展示。候选事实确认制不变。
- **B 企微客服双向**：新增 `core/channels/wecom_kf.py`（token 内存缓存 7000s、`sync_msg` 入站、`send_msg` 出站，官方字段 `open_kfid`，返回不含 token）、`core/wecom_kf_bridge.py`（显式拉取一次、只收 `origin=3` 文本、msgid/sha 去重、游标持久化、`kf:<external_userid>` 严格会话键、来源写入 bindings.json）。
- IM 页新增「拉取企微消息」与「企微发送（需确认）」：拉取走后台线程、不轮询、不自动回复；出站走 `reserve_send` → `ensure_board_consent("wecom_kf")` → 二次确认 → `issue_token/execute("wecom_kf")` → 官方发送 → 本地落库 → `commit_reservation`，失败归还名额并进 `retry_queue.jsonl`（channel=wecom_kf），不自动重发。
- 来源锁定：`data_source.list_im_threads/read_im_messages` 新增 `origin_channel`（从 bindings.json 读），保留 `channel="im"` 兼容字段；双通道视图把 wecom_kf 显示为「企微客服」。官方外发消息 `external_send=True`，仅此通道允许；站内自动接待继续 `external_send=False`。
- 验证：`verify_im_business_context_1206.py` 20/20、`verify_wecom_kf_bridge_1206.py` 29/29；既有 P0 38/38、自动接待 37/37、IM 工作台 36/36、附件 37/37、通道 31/31、风险告知 18/18、redline/GUI PASS、全量回归 7/7（RC=0）。
- 边界：未用真实企微凭证做线上 `sync_msg/send_msg` 实测（避免消费生产游标/真实外发）；飞书/钉钉消息收发仍未做；报价/预约/工单/成交回写仍属后续 C 阶段。

### 隐私五项决策收口（2026-12-06 晚间，代码已合入待出包）
- **聊天原文保留期**：新增 `core/chat_retention.py`，默认 180 天、脱敏优先（只清正文保留结构化行/统计/锚点），`0`=永久保留；12h 内待回复、手工标注、记忆/候选/确认指纹、语气样例、别的空间数据一律不碰。设置中心「数据管理」页新增天数/自动清理/脱敏优先/语气样例开关 + 预演 + 立即清理（后台线程执行，关闭脱敏优先需二次确认）；启动 2.5s 后台每天最多自动清理一次，状态只记时间戳。按工作空间隔离，预演即实清。验收 `verify_chat_retention_1206.py` 42/42。
- **强制本地-only**：`core/privacy_filter.py` 统一策略，主网关、LLM 适配器直连、headless 直连、browser-use 云端引擎、视觉模型旁路全部堵住；本地不可用时如实失败，不回落云端；本地-only 不查云端额度。云端出站只做手机号/证件/卡号/凭据值级掩码，聊天正文与记忆仍可上云（用户明确拍板）。验收 `verify_local_only_privacy_1206.py` 25/25。
- **用户端零明文 Key**：配置/向导/启动注入/直连 Provider 均不再持有明文 Key；历史 `data/user_session.json` 的明文 `access_token` 读一次即迁到 DPAPI `access_token_enc`。账号云端调用改走 `POST /api/ooa/llm/chat`，服务端用自身凭据并做白名单/预留/结算；`contract_llm_chat()` 不再返回 `need_contract`，服务端未部署时如实报 404/503。验收 `verify_data_privacy_1206.py` 20/20、`verify_llm_user_usage_1206.py` 57/57。
- **市场插件完整性**：安装前强制 HTTPS + SHA256 + Ed25519 验签，公钥只取本机；Zip Slip/符号链接/文件数/解压体积闸门；`permissions` 白名单校验，未知与敏感权限拒绝自动安装；暂存 + 原子替换 + 加载失败回滚旧版，`last_install_error` 如实带出，不再谎报成功。内置 63 个插件发现不受影响。验收 `verify_plugin_install_security_1206.py` 14/14。
- **声明漂移**：`data_source.DOMAINS` 补齐 `leads/retention/reminder/kernel/chat_retention`；后两者明确只存键/清理摘要，不存业务正文。验收 `verify_kernel_store_1206.py` 28/28、`verify_all_boards_tenant_1206.py` 27/27。
- 回归：`tools/smoke/regression.py` 7/7；账号链路/管家页/四页/浏览器缺陷/IM 工作台/全局设置/板块设置均全绿；`verify_im_autoreply_1206.py` 连续两次 37/37。改动需重启 GUI 才生效。
- ✅ 2026-12-06 18:48 生产已重载 `/api/ooa/llm/chat` 并真实联调：无 token 401；探针账号用 `deepseek-chat` 实调返回 `OK`、按实际 token 扣 1 积分；探针数据已清理，复查残留账号 0、`healthz` Blueprint 失败数 0。凭据按 `ooa_llm_models.provider` 从 jkgj 官方凭据库取，不下发 Key。开发者私域 `private-state/sync_passphrase.txt` 是仓库归档口令（已 gitignore、不随用户包分发），不属于产品凭据，未擅自删除。

### IM P0.5：离线权 + Agent 明示 + 双身份隔离（2026-12-07 09:30，代码已合入待出包）
- **D1 在场状态机**：新增 `core/im_presence.py`，五态 `available/focus/away/dnd/vacation`，落 `presence.json`（按 workspace 隔离）。dnd/vacation 下 Agent 不消费队列、不落库；focus 仅白名单会话可唤醒，白名单为空拒绝全部；文件损坏/状态非法 fail-closed，未设置默认 available（与主流 IM 一致）；`until` 过期只读恢复、不偷偷回写。**只约束 Agent 动作，用户本人手动发送不受限**；状态变更无需重登。IM 页顶栏新增状态下拉与白名单框。
- **D2 Agent 代收明示**：新增 `core/data_source.py::im_actor_type()`，只从 `role/auto/source/origin_channel` 等结构字段推断，**消息自称 `actor_type` 一律无效**（防 Agent 伪装本人、防用户消息冒充 Agent）。消息契约与会话列表输出 `actor_type/last_actor_type`，UI 气泡显示「Agent 代发 · 非本人实时在线」。用户拍板覆盖企微官方通道外发：`core/wecom_kf_bridge.py` 外发写入 `actor_type=agent`，确认弹窗、审计、outbound 信号同步明示，官方 API 字段与闸门不变。
- **D3 双身份硬隔离**：新增 `core/im_domain_router.py`，身份只是现有 workspace 的标签（`identity.json`），**不新建账号系统、不改 `canonical_tenant()`**。切换工作空间时断开后台 worker 信号、清空上下文/会话/引用/话题过滤/显示；上下文、草稿、企微拉取的后台结果都带来源 tenant，跨空间旧结果一律丢弃；发送前检查跨空间附件，`assert_same_workspace()` 拒绝无来源引用。全局话术库仍跨工作空间唯一真源，未加 `tenant_id`（按身份标签过滤留 D4/P1）。
- **测试维护**：三栏重构后 4 处旧断言指向旧控件/旧写法（话术填 `input`、`pending[0]`、自动链 `business` 变量、`self.tenant_id` 预算），已改指向真实现状（`composer`、`chosen`、统一快照 sections、`budget_tenant`）；判据语义不变或更严，未放宽任何拦截。
- 验证：`verify_im_p0_5_1207.py` 59/59；既有 IM P0 38/38、自动接待 37/37、工作台 36/36、附件 37/37、业务上下文 20/20、企微桥接 29/29、通道 31/31、微信风险 18/18、redline/GUI PASS、`regression.py` 7/7（RC=0）；跨模块 6 套（统一上下文/数据桥/板块租户/QA/可用性）全绿。
- 边界：本轮只做 P0.5；用户拍板「先检索」的全局文件库检索列为 P1 第一优先，随后用户追加指令已于同日实现。未做线上真实企微收发实测；飞书/钉钉未配置；C 阶段业务写回未做。改动需重启 GUI 才生效。

### IM P1 全局文件库检索（2026-12-07 09:51，代码已合入待出包）
- 新增 `core/im_file_library.py`：SQLite FTS5 只读索引，**按 workspace 物理分库**（`data/im_workspace/<scope>/file_library.sqlite3`），不存在跨空间索引。索引源仅本地真源 `attachments.json` 与 `threads.json` 中显式引用的附件；按 sha + message_id 去重；绝对源路径不进索引、不进结果，只返回 `rel_path` 与 12 位 sha 前缀。
- 检索能力：中文前缀匹配（「报价」命中「报价单.pdf」），多词 AND；支持按文件名/扩展名/联系人/时间范围/kind 过滤。IM 页右栏新增「文件检索」按钮，结果只展示在当前工作空间的上下文区。
- 🔴 判据：空 tenant 拒绝（不做全局通查）、空词/超长词拒绝、FTS5 语法注入剥离；查询超时 = 拒绝且不返回部分结果；索引/查询异常如实报出，不伪造空结果；只检索不打开、不发送、不改附件引用计数。`core/im_attachment.py` 仍是附件唯一真源，本模块只是派生只读索引。
- 验证：`tools/smoke/verify_im_file_library_1207.py` 33/33；既有 IM 12 套专项全绿；`regression.py` 7/7（RC=0）；跨模块 5 套全绿。工作台专项 3a 因 offscreen 构造期 QTimer 偶发多派发一轮，改为校验「接口白名单 + 本轮四调用顺序」，判据未放宽，连跑三次 36/36。
- 仍未做：导出清单（用户拍板「先检索、导出随后」）、会话正文全文检索（本轮只索引附件与附件所在消息的前 500 字）、线上真实数据验证。改动需重启 GUI 才生效。

### AIM 对外回复口径变更：风险分级确认（2026-12-07 12:38，代码已合入待出包）
- **用户拍板**：Agent 默认自动执行所有对外业务消息回复，**只有敏感事项才弹窗让用户确认**；初衷是解放用户处理无聊废话/重复聊天。这覆盖早期"逐条确认"口径。
- 新增 `core/im_risk_policy.py`：默认 `auto`；价格/付款/地址/电话/合同承诺/退款投诉法律/个人信息/外链二维码/转人工/语音未转写/读不清/草拟失败/附件/强制名单 → `confirm`。寒暄与重复问询标 `trivial/repeat` 走快速通道。策略 `data/im_risk_policy.json` 只可收紧不可放宽内置词表，支持一键关自动回复；配置损坏 fail-closed 到确认。
- IM 出站链路改造：手动企微发送先分级，`auto` 不弹窗直接发、`confirm` 才弹敏感确认卡；自动接待在 `auto` 且企微会话下真正自动外发，敏感落 `pending_confirm` 草稿待人确认，闸门失败落 `failed` 不谎报成功。微信个人号维持仅草拟不变。
- 自动回执：每条自动外发写 `data/im_workspace/<scope>/auto_reply_log.jsonl`，IM 页新增「自动回执」按钮，用户随时核对 Agent 自动发了什么。
- 🔴 **未放宽**：急停、48h/5 条预算、登录授权、一次性令牌、身份严格匹配、代理身份明示、工作空间隔离、失败入补偿不自动重发。分级器只决定"要不要问人"，不动任何发送闸门。
- 验证：`verify_im_risk_graded_outbound_1207.py` 50/50。回归期间 `ui/agent_worker.py` 曾被并行工作临时写成半截（缺右括号），未擅自修改他人文件，待其修复后复验；`core/data_source.py` 同期改为"账号即用户不并入共享别名"、`ui/main_window.py` 改为统一工作区 `select_scene`，三处旧断言已按新口径更新，业务代码未动。

### IM 界面二次简化：常用聊天软件式极简布局（2026-12-07，代码已合入待出包）
- **用户反馈**：前端 UI 已迭代，但右侧 IM 界面仍太复杂，不像常用聊天软件直观好用。
- 顶栏从「IM 工作台 · 好友与商机」简化为「IM」，只留工作空间归属 + 「⋯ 高级」入口 + 统一授权徽标。
- 新增默认折叠的「⋯ 高级」面板（`advanced_frame`）：在场状态/白名单、身份标签、会话对象输入框、启动自动接待/刷新数据/双通道会话/拉取企微消息/文件检索/自动回执共 9 个管理控件全部收进去，聊天视图默认只看「会话列表 + 聊天消息 + 输入框」。
- 右栏聊天窗口头部只保留会话名与来源徽标；底部只留「⋯ 工具」与「发送」，数据上下文/话术工具抽屉仍默认折叠。
- 🔴 **未放宽任何闸门**：手动「发送」仍只记本地会话（`external_send=False`、确认卡、预算、令牌、急停全在）；`send_message()` 不偷偷路由成真实外发（不新增旁路发送口）。企微会话由 `_sync_wecom_button()` 显式显示专用外发按钮，仍走 `send_wecom_message()` 的风险分级 + 统一闸门 + 明示代发。
- 修复二次简化引入的三处回归：`toggle_advanced` 漏定义；`context_btn` 已从头部移除但 `toggle_context`/`refresh_context` 仍无保护解引用；`toggle_advanced` 用 `isVisible()` 判定导致二次点击不能收起，改 `isHidden()`。
- 验证：`py_compile` 通过；离屏运行时探针 19/19（高级面板展开/收起、9 个控件可达、无 context_btn 不崩、企微按钮按会话类型显隐）；IM 工作台 36/36、P0 38/38、P0.5 59/59、附件 37/37、业务上下文 20/20、企微桥接 29/29、文件库 33/33、风险分级 50/50、自动接待 37/37、GUI-R3 PASS、`regression.py` 7/7（RC=0）。改动需重启 GUI 才生效。

### IM 全自动代理闭环（2026-12-07，代码已合入待出包）
- **用户拍板**：一定要全自动代理用户聊天。诊断出三个断点并逐一打通：① 入站企微消息必须手动点「拉取」才进队列；② 自动接待必须手动点「启动」；③ 启动文案仍谎报"只落本地、不调用外部发送"。
- ① **入站自动同步**：`auto_tick()` 每轮先调 `_maybe_auto_sync_inbound()`，异步增量拉取企微官方通道新消息进待回复队列，再走既有"逐条起草→风险分级→闸门→外发/确认"链。判据：全自动开关 + 已登录 + 官方通道启用 + 全局急停 + 节流（间隔跟随接待间隔，不放宽）+ 同一时刻最多一个拉取在途；复用 `_WecomPullWorker`，游标/去重/tenant 隔离全在桥接真源；只拉 origin=3 官方文本，微信个人号不入此链。
- ② **自动拉起**：新增 `maybe_auto_start()`，进入 IM 页时由 `main_window._nav_to()` 幂等拉起全自动接待；黑板 RELEASE 口径"离开即停"不动（离开页 `stop_auto_for_leave()` 仍停）；用户主动点停止记 `_auto_user_stopped`，本次会话不再自动拉起，切租户重置。
- ③ **文案如实**：`toggle_auto()` 启动提示、设置面板 hint、`describe_auto()`（新增 `full_auto`/`inbound_auto_sync`/`user_stopped` 字段）统一反映"普通业务消息自动外发、敏感弹窗确认、微信个人号仅草拟、离开即停"。
- 🔴 **闸门一步未放宽**：急停（每轮 + 落库前二次查）、在场状态先于队列、风险分级（auto/confirm）、企微外发统一闸门、预算 reserve→commit/cancel、一次性令牌、登录授权、租户隔离、明示 Agent 代发、敏感 pending_confirm、站内会话 external_send=False、失败入补偿不重发——全部保留。
- 验证：新增 `verify_im_full_auto_1207.py` 41/41（含 12 项闸门未放宽断言 + 运行时未登录/关闭全自动不发起来站拉取）；全套 IM 11 专项全绿（41+37+36+38+59+37+20+29+33+50+44=424 项）；`regression.py` 7/7（RC=0）。回归期间 `example.com` 外网导航偶发超时属浏览器测试抖动，curl 实测 200/1s，重跑 7/7。改动需重启 GUI 生效。

### 统一工作区：启动全 Tab 预加载 + 桌面只读投屏 + 提示词归左栏（2026-12-07，代码已合入待出包）
- **用户反馈**：默认页是桌面代理却看不到桌面投屏；要求打开软件就默认拉取所有 tab 内容；界面提示词应显示在左侧对话的任务交代框（左侧是主要工作框，右侧只做监控）。
- **启动全 Tab 预加载**：`ui/main_window.py::_preload_all_scene_pages()` 首帧 3000ms 后错峰构造总指挥/个人中心/社区/管家 H5 四个惰性页（400ms 间隔），忙时（模态窗/Agent 任务在跑）顺延 5s，单次幂等；只构造既有对象，不切当前页、不抢焦点、不弹窗。offscreen 直接跳过（不构造 WebEngine、不抓真实屏幕），避免离屏回归拖死。`_ensure_*_page(silent=True)` 让后台预加载静默降级，用户手点菜单仍走可见报错的正常重试。
- **桌面只读投屏**：`ui/task_pages.py::DesktopWorkbenchPage` 新增 `desktop_view` + `_DesktopPreviewWorker`，经既有 `capture_screen(1, save=True)` 拉真实快照。判据：`result.success is True` 且截图文件真实存在才展示；失败如实显示，不复用旧图冒充当前画面、不逐帧录屏、不点击、不绕授权。offscreen 明确标注"离屏验证环境不抓真实屏幕"。
- **提示词归左栏**：`AgentChatPane` 新增 `agentTaskHint` 任务提示条与 `set_task_hint()`；`append_warn()` 把"提示：/提示词："类消息路由到任务框，重复提示按次数折叠、不再刷黄色气泡。`ui/unified_agent_workspace.py::SCENE_PROMPTS` 按场景同步更新输入框 placeholder 与左侧任务提示。
- **验证**：新增 `tools/smoke/verify_workspace_preload_hints_1207.py` 32/32；`verify_jkgj_h5_page_1206.py` 按统一总指挥路由更新后 73/73；`verify_mainwindow_startup.py` 按现行架构（右侧默认桌面代理页、左侧对话总指挥、两个惰性 tab）更新后连续三次 PASS。

### 总指挥派发板块递归缺陷修复（2026-12-07，代码已合入待出包）
- **根因**：统一工作区收敛后 `page.chat` 指向左侧唯一 `AgentChatPane`，`page.submit_request` 直连 `_on_unified_submit`。`_on_commander_board_request()` 里 wechat/desktop 分支仍 `emit(page.submit_request)`，导致用户确认第一张任务卡后，派发动作再次进入统一入口生成第二张卡并停在"等待确认"，真实场景动作永远执行不到——形成"任务卡套任务卡"。这是本轮四页回归暴露的真实产品回归，不是测试问题。
- **修复**：`ui/main_window.py::_on_commander_board_request()` 对 wechat/desktop 改为直接调用 `_on_scene_task(key, text)`，走既有场景执行链；统一入口与确认闸门不变，不新增旁路。`_on_scene_task()` 保留全部单飞、急停、风险分级与 OCR 校验。
- **测试维护（判据更严，未放宽）**：`verify_four_pages.py` 场景路由断言改走 `_on_scene_task`（新增两条源码断言守住"统一入口仍接 `_on_unified_submit`"与"派发桥不得回投统一入口"）；"默认页"断言按产品宪法改为"右侧默认桌面代理页 + 左侧对话总指挥场景"；导航文案 `IM`→`智聊`（用户拍板的全局改名）。回归曾因测试桩预加载 H5 插页导致数字索引漂移，改为按当前 widget 对象名判定。
- **回归场景 7 假失败修复**：`tools/smoke/extra_scenes.py::scene7()` 换临时库后未重置 `TenantMemory._INIT_DONE` 建表缓存，前序场景已初始化真实库时会跳建表，`remember()` 吞掉 sqlite 异常返回 None，造成假失败。测试桩改为换库时同步重置/恢复缓存标志，产品判据（权益闸门 fail-closed）未动。
- **验证**：`py_compile` 通过；`verify_four_pages.py` PASS；`verify_commander_p1_1206.py` 27/27、`verify_workspace_preload_hints_1207.py` 32/32、`verify_jkgj_h5_page_1206.py` 73/73、`verify_agent_dialog_p1_p2_1207.py` 43/43、`regression.py` 7/7（RC=0）。改动需重启 GUI 生效；仍未提交 git/tag/出包。

### 智聊独立大型软件架构：第一阶段骨架（2026-12-07，代码已合入待出包）
- **用户拍板**：智聊当前是生态内聊天对接软件，目标是独立大型智能聊天软件，必须按独立大型软件架构设计。
- 架构调研结论：`ui/im_workbench_page.py` 2524 行单类含 5 个 QThread，UI 同时是视图/控制/服务/仓储/状态机；`data_source.DOMAINS["im_thread"].authority` 指向 UI；`im_message` 的权威文件 `core/im_message_store.py` 根本不存在。14 个 `core/im_*` 模块零 Qt 依赖，是已存在的领域层。
- 新增 `docs/IM-STANDALONE-ARCHITECTURE-20261207.md`：L1 表示层 → L2 应用层 → L3 领域层 → L4 基础设施层，六条架构不变量（消息单写/发送单口/闸门不重复实现/UI 无业务/租户单源/无 Qt 可测）、端口适配器（DraftProvider/ChannelAdapter/AuditSink）、三宿主入口（qt/headless/http）、P0~P4 渐进迁移路径。对齐 `ARCH-REVIEW-20261207.md` 六规则。
- P0 补齐 `core/im_message_store.py`：DOMAINS 登记的缺失真源落地——消息 CRUD + 状态机（valid/terminal）+ 幂等键（同 message_id 不双份）+ 原子写 + 来源由结构字段推断（actor_type 不采信自称）+ 租户目录委托 `im_workspace_scope`。零 Qt。
- P1 新增 `core/im_services/` 应用服务层（无 Qt/无 ui 依赖）：`ports.py`（协议 + 审计端口，急停/登录由宿主注入不在应用层实现）、`session_service.py`（会话视图）、`send_service.py`（唯一发送编排口：`board_executor.execute` 是唯一闸门，风险/预算/在场只编排不复制）。
- P2 解耦：UI 的 `load_threads`/`save_threads`/`pending_threads` 改为委托领域层（保留函数名兼容测试）；`DOMAINS["im_thread"].authority` 从 UI 文件改为 `core/im_message_store.py`。
- 🔴 闸门与红线一步未放宽：急停/在场/风险分级/预算/令牌/登录/租户隔离/明示代发/失败补偿/微信个人号仅草拟/离开即停全部保留；服务层 AST 断言不复制急停判据、不自行签令牌、不直接 json.dump、不 urllib 直连。
- 验证：新增 `verify_im_architecture_1207.py` 40/40；全套 IM 13 专项全绿（40+41+37+36+38+59+37+20+29+33+50+44+GUI-R3）；`regression.py` 7/7（RC=0）。
- 并行重构影响：`main_window.py` 被并行改为首帧惰性构建场景页（`_ensure_scene_pages`/`pages[5]`），三处旧断言过期（`addWidget(self.im_page)`、`dock_src` 固定 1200 字符窗口、`__new__` 桩缺 `_scene_pages_built`），只更新测试断言/夹具，未动业务代码；我的全自动接线（`maybe_auto_start`/`stop_auto_for_leave`）确认在重构后仍存在。
- 未做（后续 P3/P4）：send/auto 编排完全下沉 UI 只渲染、独立入口 `im_standalone.py` 三宿主、通道适配器注册机制、审计落盘迁 AuditSink。改动需重启 GUI 生效。

### 智聊独立架构 P3/P4 收尾（2026-12-07，代码已合入待出包）
- **P3 编排下沉**：`core/im_services/send_service.py` 新增 `send_local_gated()` / `send_external_gated()`，把预算原子占用→登录授权→人确认→一次性令牌→租户切换取消→统一闸门→失败补偿→审计回执全部收敛到服务层；`core/im_services/auto_service.py` 新增 `choose_pending()` / `validate_draft()` / `reply_plan()` / `build_message()`。`ui/im_workbench_page.py` 的 `send_message()` / `_send_wecom_external()` / `auto_tick()` / `_auto_apply()` 改为薄封装，保留方法签名兼容既有测试。
- **审计端口**：UI 不再直接 open jsonl；`core/im_services/audit.py` 按 workspace 提供 `AuditSink`，真源仍是 `auto_reply_log.jsonl` / `outbound.jsonl`。
- **P4 三宿主**：新增 `im_standalone.py`（≤80 行）支持 `--host=qt|headless|http`；`core/im_host.build_context()` 统一装配 L2/L3/L4；headless 只读预演不外发，http 只读且 POST 405。`core/im_services/registry.py` 注册企微客服适配器，飞书/钉钉可插拔；微信个人号不进注册表。
- **路径下沉**：`core/host_bootstrap.py` 成为私域路径唯一注入点；`main.py` / `run_headless.py` / `im_standalone.py` 启动期调用；`core/data_source.py`、`core/board_executor.py` 与 IM 页不再自改 `sys.path`。
- 🔴 **闸门一步未放宽**：急停/在场/风险分级/预算/令牌/登录/租户隔离/明示代发/失败补偿/微信仅草拟全部保留；源码断言随真源迁移且数量不减。`verify_im_architecture_1207.py` 扩到 54/54；IM 13 套专项与 `regression.py` 全绿。改动需重启 GUI 生效；未提交/tag/出包。

### 桌面代理 Agent 深度质检修复（2026-12-07 15:1x-15:4x，代码已合入待出包）
- 先做只读取证（根因+可复现探针），再按 P0→P1→P2 顺序逐项修复，判据只收紧不放宽。
- **P0 场景闸门跨线程越权（实证）**：`core/desktop_tool_runtime.py` 旧用进程全局 `_ACTIVE_SCENE`，桌面 worker `with scene("desktop")` 期间其它线程调 `dispatch()` 会绕过 `scene_not_desktop` 直达 `da.click` 执行器。改为 `threading.local()`（支持嵌套/异常还原），跨线程与同线程语义均实测正确。
- **P1 敏感文本绕过（实证）**：`type_text` 旧只匹配精确中文子串，`验 证 码`/`password`/`银行卡号`/`CVV` 均绕过并到达 consent。新增 `_sensitive_text_blocked()`：去空白+大小写折叠+中英文词表，纯数字整串≥6位也拦；不抠中文文本里的数字，`2026年8月9日` 等正常输入不误伤。
- **P1 确认令牌可预测且无时效（实证）**：`desktop_agent._consume_confirm_token()` 旧只查重、令牌就是 `time.time()`（30 天前时间戳仍通过）。新增 60s 时效（拒绝未来/过期）+ GUI 端 `new_confirm_token()`（`秒.secrets.token_urlsafe(24)`，不可预测）；旧 `time.time()` 调用在窗口内兼容。GUI 两端 `ui/main_window.py`、`ui/task_pages.py::_token()` 同步改，模块不可用时返回 0 拒绝、不回退可预测时间戳。
- **P1 假成功三件套**：① `activate_window` 在 `SetForegroundWindow` 未接受时改判 `ok=False`（旧仅字段标注却报成功）；② `_DesktopToolWorker` 接 `answer_selfcheck` 防谎报 + 桌面自定义 `_PROGRESS_ACTIONS` 空转熔断（每步抓帧指纹，抓屏失败标 unknown 不误伤）；③ worker done 回执带 `_tenant`，`_on_desktop_llm_done()` 丢弃跨租户在途结果（与对话框 worker 同源）。
- **P2 剪贴板副作用**：`type_text` 中文走 `pyperclip` 粘贴前先备份、finally 恢复用户原剪贴板，恢复失败如实回执 `clipboard_restored=False`，不谎报。
- 验证：新增 `tools/smoke/verify_desktop_scene_thread_1207.py` 41/41（并发越权/嵌套场景/敏感文本绕过/令牌时效重放/假成功三件套/剪贴板）；`verify_desktop_agent_1206.py` 42/42、`verify_desktop_tool_schema_1206.py` 38/38、`verify_four_pages.py` PASS、`verify_workspace_preload_hints_1207.py` 32/32、`regression.py` 7/7（RC=0）。改动需重启 GUI 生效；未提交/tag/出包，真机端到端未验证。

### 桌面全局实时投屏 + 授权引导（2026-12-07 16:0x-16:2x，代码已合入待出包）
- 用户反馈："桌面要的是全局投屏、全面代理接管，怎么提示只读屏、桌面还没读出来"。定位到截图其实是**微信代理页**的投影降级提示，但桌面页确有三处真问题，逐一修复。
- **真 bug：成功判定键写错**：`ui/task_pages.py::_DesktopPreviewWorker` 用 `result.get("success")`，而 `desktop_agent.capture_screen()` 真源 `_result()` 只返回 `ok` 键——即使已授权、抓屏成功、PNG 已落盘，投屏也永远显示"未授权或不可用"。改为认 `ok` 并保留 `success` 兼容，实测授权后拿到真实 1920×1080 帧。
- **单次快照 → 全局实时投屏**：桌面页新增秒级 `QTimer`（1200ms）持续抓帧；单飞（上一帧未完成不叠加线程）、可见才启动、隐藏/离开立即停、手动"暂停实时"可停、失败帧清旧图绝不复用历史画面冒充当前。控件文案从"只读快照（不录屏、不点击）"改为"全局实时投屏（感知只读，接管走授权与确认）"——投屏是感知，接管能力仍走右侧单步/左侧对话框既有闸门。
- **授权引导**：当前用户授权清单为空（`grants: []`），默认拒绝是设计不是 bug，但界面此前没给入口。投屏失败时停止空转、显出唯一的"授权查看屏幕"按钮，用户本人点击只授予 `screen.capture` 一项（本次会话有效、可随时撤销），不授予任何点击/输入能力、不自动放行。
- **租户隔离**：切工作空间时停投屏、弃旧帧、清授权提示，`DesktopAgentPage.set_tenant()` 先重置工作台再走既有切换，绝不把上一个空间的桌面画面带到新空间。
- 🔴 **闸门一步未放宽**：抓屏仍过 kill_switch→consent→频率→互斥既有顺序；敏感动作一次性令牌、急停、租户隔离判据未动；私域 `desktop_twin` 闸门源码零改动。用户实测未授权返回"当前桌面 尚未授权，默认拒绝"且无画面。
- 验证：新增 `tools/smoke/verify_desktop_live_projection_1207.py` 38/38；`verify_desktop_p0_1207.py` 24/24、`verify_desktop_scene_thread_1207.py` 41/41、`verify_desktop_agent_1206.py` 42/42、`verify_desktop_tool_schema_1206.py` 38/38、`verify_workspace_preload_hints_1207.py` 32/32、`verify_commander_layered_1207.py` 32/32、`verify_commander_chain_1207.py` 52/52 全绿。改动需重启 GUI 生效；未提交/tag/出包，真机端到端"投屏连续刷新"仍未验证。

### 驾驶舱投屏流畅度 + 桌面 Agent 闭环升级（2026-12-09 16:2x-16:4x，代码已合入待真机）
- **投屏换独立帧流**：新增 `ui/mirror_live_feed.py`，桌面代理页右侧投屏从 `gated capture_screen`（每帧过五闸、PNG 落盘、1.4s/帧）切到 `HumanFrameSource`（mss→BGRA→QImage，默认 8fps、零落盘、急停即清帧）。`ui/task_pages.py` 可见时 attach、隐藏/切租户/真窗口嵌入时 detach；帧流运行时 gated 定时器与 Agent 跟随补帧全部让位，不再互抢 0.3s 频率闸。真人输入仍走 `mirror_actions`，AI 五闸零改动。
- **Agent 闭环观察**：`core/desktop_tool_runtime.py` 新增 `observe_desktop()`（动作后重新抓屏 OCR + 文字差异 + 画面指纹 + 前台窗口；瞬时冲突最多冷却重过闸两次，save=False）、`format_observation_for_prompt()` / `observation_summary()`、`build_plan()` / `advance_plan()`（按真实动作与回读写清单证据）、`verify_done()`（空转/失败动作/无执行/凭据任务一律不许报完成）。`MAX_LLM_STEPS` 8→16。
- **执行循环接线**：`ui/main_window.py::_DesktopToolWorker.run()` 每步带实时回读与清单，成功动作一次抓屏同时供空转检测与下一步决策；`rate_limit`/`agent_busy` 只在冷却后重新走完整 dispatch（≤2 次），其它拒绝立即收口；done 前再回读一次做机器核验，证据不足降级回执、凭据/支付/实名转真人。
- 🔴 **闸门零放宽**：急停、consent、一次性令牌、敏感批准、场景闸、租户隔离、空转熔断全部保留；人工帧流不提供任何输入注入口。
- 验证：新增 `tools/smoke/verify_desktop_cockpit_upgrade_1209.py` 54/54；既有 `verify_desktop_tool_schema_1206` 41/41、`verify_desktop_multistep_e2e_1207` 21/21、`verify_full_desktop_mirror_1209` 38/38、`verify_mirror_focus_1209` 26/26、`verify_desktop_live_projection_1207` 46/46、`verify_desktop_embed_default_1209` 21/21 全过。两条历史失败与本次无关：`verify_desktop_p0_1207` 仍按 12-06 旧红线断言"工具池不含敏感动作"（12-08 已拍板可入池但逐次批准）；`verify_desktop_sensitive_approval_1208` 有 1 条"不同目录不继承会话批准"旧失败（本轮未碰 BROKER）。
- **未做/待验**：真机目视右侧帧流实际 fps、框内点击/打字跟手度、重启后一句话任务端到端；`dist/智办` 老包不含本次改动，必须走源码版启动。未提交/tag/出包。

### 口语化长任务意图解析 + 里程碑账本（2026-12-09 16:4x，代码已合入待真机）
- 用户目标：从"能逐步操作"升级为"听懂口语化长话、替用户跑完整任务"。
- 新增 `core/desktop_intent.py`：**只读**意图拆解（LLM 输出严格 JSON：goal/milestones/assumptions/ambiguities/resolve_mode），失败一律回退 `desktop_tool_runtime.build_plan()` 保守清单并如实标注；指代只能在启动快照/实时回读的可见候选里落地，多候选无法判断时 `resolve_mode=ask`，宿主先问用户再动手。风险词只从 `core.commander_risk.classify_task()` 读取。
- 新增 `TaskLedger`：按真实动作+回读证据推进里程碑，软上限 16 步、硬上限 40 步（软上限后连续 8 步无进展即停）；模型提前 done 最多驳回 2 次；软失败（读不到文字/坐标越界/瞬时冲突等）最多换策略 2 次，闸门类拒绝（授权/急停/令牌/租户/敏感）一律立即收口；敏感动作不复用一次性令牌重试。
- `ui/main_window.py::_DesktopToolWorker.run()`：执行前先做一次只读意图拆解，有歧义直接回问且零副作用；每步 prompt 带账本状态、显式假设与风险信号；done 前机器核验要求所有里程碑有交代，对外发送/资金/删除/发布/凭据一律转真人确认。
- 🔴 **未新增执行能力**：意图模块不含任何 dispatch/输入注入；动作仍只走 `desktop_tool_runtime.dispatch()` 白名单与既有五闸。
- 验证：新增 `tools/smoke/verify_desktop_long_intent_1209.py` 50/50；`verify_desktop_multistep_e2e_1207` 桩 LLM 已同步新契约，21/21；`verify_desktop_cockpit_upgrade` 54/54、schema 41/41、宪法/SOP/full_mirror/mirror_focus/live_projection/embed_default/snapshot_busy 全过。
- **未做/待验**：真机口语化长任务（含跨应用/多窗口/中途弹窗）端到端；LLM 拆解质量依赖实际模型，歧义回问体验待用户实测；未提交/tag/出包。

### 执行下沉为固定工作流插件：LLM 只做意图（2026-12-09 17:0x，代码已合入待真机）
- 用户拍板方向：操作电脑的标准步骤可固定，LLM 应只做意图识别，执行尽量交给工作流插件，以降本并提升确定性。
- 新增 `core/desktop_workflows.py`：固定工作流目录（focus_app / click_text / fill_field / save_current / screen_report），每类写死 SOP 步骤、槽位、每步证据判据与验收条件；`prepare()` 只返回 matched / need_slots / fallback / blocked 四态。`WorkflowRunner` **全程零 LLM 调用**，逐步 dispatch + 回读 + 证据核验 + 终态核验。
- `core/desktop_intent.py`：意图 schema 增加 `workflow.id` + `workflow.slots`；提示词只让 LLM 从目录里选工作流和抽槽位，明确"不编排步骤"；未知 id 丢弃，槽位不足先问用户。
- `ui/main_window.py`：意图解析后立即尝试工作流——命中且槽位齐走固定 SOP（`dispatch(source="workflow")` 单独审计），槽位不足先问，红线目标（外发/支付/删除/凭据）不自动执行，未命中才回退逐步 LLM 循环。敏感动作仍逐个弹批准卡、一次性令牌只由宿主传入。
- 🔴 **降本不放宽**：工作流每一步仍走白名单 + 五闸；证据不满足立即失败；急停/频率/互斥/租户隔离全保留；意图阶段失败回退保守清单。
- 验证：新增 `tools/smoke/verify_desktop_workflow_1209.py` 39/39（含"执行器不持有 LLM""源码无 chat 调用""敏感批准""拒绝不执行""瞬时冲突限次""证据不满足不谎报""单步不误判空转"）；长任务意图 50/50、cockpit 54/54、多步端到端 21/21 及其余桌面回归全过。
- **未做/待验**：真机确认工作流命中率与槽位抽取质量；工作流目录目前 5 类，复杂跨应用长任务仍走 LLM 兜底；未提交/tag/出包。

### 总指挥桌面态势层 + 低风险一键代办（2026-12-09 17:0x，代码已合入待真机）
- 用户目标："Agent 总指挥全面理解监控右侧窗口在做什么，更多时候帮用户执行点击、填写"。两轮拍板后口径锁定：**低风险点击/填写直接执行；敏感/对外/资金/不可逆仍逐次确认；验证码/支付/实名/生物识别永远交真人；急停最高优先**。用户先选"全权自动"，但明确选择**不改写红线**，退回低风险直接做。
- 新增 `core/commander_desktop_situation.py`：复用右侧镜像同一路 `HumanFrameSource` 帧（不另起抓屏），帧指纹去重（同帧不重复 OCR）+ OCR 文字 + 前台窗口 + 新/消失文字 + 疑似按钮/字段 + 风险建议；零落盘、无输入注入口、急停/坏帧 fail-closed、文字脱敏与条数/长度有界。`classify_risk()` 只分类不授权，三级 low/confirm/human。
- 新增 `ui/commander_situation_feed.py`：后台 QThread 承载 OCR，只在态势变化时推 GUI，仅在页面可见/帧流运行时绑定；隐藏、切租户、真窗口嵌入、退出全屏、关窗、退出程序全部停线程并清态。
- 驾驶舱接线：`ui/task_pages.py` 右侧新增"态势"状态条与「按建议代办」按钮——低风险点击/已填内容的填写直接提交给左侧总指挥；敏感/对外/资金/凭据类只出提示、不代提交。`ui/mirror_live_feed.py` 暴露同源 `source()`，不复制帧。`core/desktop_tool_runtime.py::build_messages()` 新增可选 `situation` 参数，把任务下达前看到的画面作为只读上下文注入；`ui/main_window.py::_DesktopToolWorker` 接收并透传，旧调用方零改动。
- 🔴 **闸门零放宽**：不动 consent、急停、线程本地场景闸、一次性令牌、敏感批准、租户隔离、空转熔断；态势层不提供 dispatch 或键鼠注入；一键代办只把建议翻译成对话任务，动作仍走 desktop_tool 白名单。
- 验证：新增 `tools/smoke/verify_commander_desktop_situation_1209.py` 61/61（契约、坏帧/急停 fail-closed、同帧 OCR 复用、脱敏与有界、登录墙/支付 human、风险分级、观察器节奏、prompt 注入、同源帧源）；既有 `verify_desktop_cockpit_upgrade` 54/54、`verify_p01_focus_fix` 13/13、`verify_desktop_embed_default` 21/21、`verify_full_desktop_mirror` 38/38、`verify_mirror_focus` 26/26、`verify_desktop_live_projection` 46/46、`verify_desktop_tool_schema` 41/41 全过。历史遗留 `verify_desktop_sensitive_approval_1208` 1 条"不同目录不继承会话批准"与本轮无关（未碰 BROKER）。
- **未做/待验**：真机目视态势条刷新节奏、OCR 识别率与 CPU 占用、一键代办在真实任务中的端到端表现；`dist/智办` 老包不含本次改动，必须走源码版启动。未提交/tag/出包。
