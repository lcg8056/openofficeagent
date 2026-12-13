# 智办 增量版本变更日志

本文件是**人读**版本账本；机器判据在 `installer/version.json` 与
`installer/version_history/v<版本>.json`。版本号只增不减（x.y.z 补丁递增），
已发布的增量条目只增不改，改判据文件必须附带私域书面理由。

## v1.0.17 (2026-12-13) — 并线停止后收口封存（draft）

- 版本线 bump 1.0.16→1.0.17：五处硬镜像点（version.json/config.example.json/installer.iss/build.bat GBK/RELEASE_NOTES.md）同步，check-version 由 FAIL 降为 WARN（新版本未打 tag，draft 正常态）。
- 恢复增量台账纳管：1.0.16 已打 tag 致 change_ledger 无 draft 条目 FAIL；bump 后新建 draft 条目，guard 恢复可登记态。
- 根基基线 promote：ui/agent_worker.py、ui/main_window.py、ui/task_pages.py 三个 12-12 并线合法增量，经书面理由覆盖固化，30 探针实跑全绿，判据零放宽。
- 更新提交封存：主仓 3 项 + private-ui-tools/core/state 三私仓在途增量按单会话锁协议精确分仓提交。
- 打包准备只核对不执行：打 tag/出包/上传/ops/GitHub 登记/通知均待用户逐项确认；真机目视未补，离屏绿不冒充真机通过。
- tag v1.0.16 指向 657098e、HEAD 已前进，发布历史漂移如实记录为已知偏差，未 reset/move。

## v1.0.16 (2026-12-11) — 稳定性与可交付版（WebView2 P0 修复，draft）

- WebView2 原生崩溃 P0 修复：`core/webview2_embed.py` 新增 STA 线程级消息泵守卫 `_PUMP_THREAD_LOCAL`，嵌套时绝不二次 DispatchMessageW（根因 fault_22296=0x8001010d / fault_23460=access violation）；`ui/main_window.py` 把 `update_title` 内 `_update_nav_buttons` 异步化，切断 loadFinished 直连槽内同步 execute_js 链。
- 回归 `tests/test_webview2_p0_1211.py` 6/6 PASS（测试先行：修复前 5 FAIL→修复后 6 PASS），verify_browser_route_1207 9/0；真机 WebView2+抖音崩溃未验，如实挂账。
- 版本线 bump 1.0.15→1.0.16，五处硬镜像点同步、check-version PASS；tag 未打（draft），历史 tag 只增不改。
- 全链路自动化销售主线口径留痕（营销推广→获客→接待→转化→收款→落地），定为 1.0.17 起持续主线；1.0.16 规划文档列 39 项未处理 bug 全清单。
- 红线不放宽，1.0.15 及历史能力全部保留；未出包、未上传、未通知。

## v1.0.15 (2026-12-11) — 关窗留痕 + 增量升级器 + 微信 Qt 修复 + 启动/形态/模型容灾

- 多模型硬故障降级：仅 network/5xx/rate_limit/overload/upstream/timeout 触发候选链切换，合规/鉴权/额度问题绝不重试；后台白名单同档或更低档、cap≤5，config 增 failover 三开关，回归 41/0。
- 书面授权形态重拍板：默认不全屏启动、本地模型懒加载、放行 Alt+Tab/Win，均可按开关恢复旧形态；C1'（默认不拉微信）撤销，回归 17/0。
- 退出取证：三个 os._exit 出口写 exit_evidence.json（只 flush 不 fsync），回归 18/0；版本纳管：change_files[] 登记 + guard 强制核对，漏登记即 FAIL，回归 6/6。
- 关窗链新增只读取证日志，定位"没印象点退出却退出"：顶栏"退出"按钮记 `close_request src=top_exit_btn`；确认框点"确定退出"记 `close_confirm choice=yes_exit`；菜单重启记 `restart_cockpit`；`close_confirmed` 附加 `src` 与调用链（仅文件名:函数名，不记用户数据）。
- **增量升级器就绪**：新增逐文件 manifest、增量包生成+Ed25519 签名、客户端检查/验签/暂存核心、独立升级器（备份→替换→hash 复核→失败回滚）、退出后 detached 拉起；1.0.13→1.0.14 实测增量包 55.7MB（完整包 517MB，约 9:1），升级器行为回归 7/7 PASS。验签失败/sha 不符/版本倒退/from 不匹配一律 fail-closed。
- **发包前修复（升级器 6 个 P0）**：启动后台检查接线、`_download` 返回 dest、`.sig` 落盘、冻结布局公钥查找、onefile 自包含、manifest/delta 收录 private-core `.pyc`；新增 `tests/test_updater_e2e_1211.py` 8/0，并用构建产物 `ooa-updater.exe` 实跑 prepare→pending→apply→result 通过。
- 安装权限：安装包由 admin + Program Files 改为 lowest + `{localappdata}\Programs\智办` 用户目录，为静默自更新让路；升级器 exe 与验签公钥随包。
- 启动异步化：`core/self_heal.py` 把 `on_boot` 的子进程回收/孤儿扫描移到后台，缩短 `window_ready` 长尾；不改闸门/急停/退出语义，回归 27/0 PASS。
- **P0 微信 Qt 插件崩溃修复**：安装版拉起微信报『no Qt platform plugin could be initialized』并退出的根因是本软件 PyInstaller Qt hook 常驻写 `QT_PLUGIN_PATH`，微信作为 Qt 程序经 ShellExecute/Popen 整份继承、加载到本软件 `qwindows.dll` 版本冲突。新增 `core/child_process_env.py` 统一清洗外部子进程 Qt 环境；微信拉起、`launch_app`、微信重启三条路径全改用干净环境，本进程环境变量与所有闸门不变，回归 8/0（含真实子进程 OS 级隔离证明）。
- 首启文档纠错：`docs/quickstart/first-run.md` 删除与现行界面矛盾的旧"四场景包"说明，改为统一对话框入口口径。
- 仅新增可观测日志与升级能力，不改退出判据、确认默认按钮或清理顺序；1.0.14 及历史能力全部保留，门禁不放宽。服务端 `patches[]` 接入与真机升级目视按发布清单后续执行。
- 版本 1.0.14 → 1.0.15 补丁递增，镜像点同步、历史 tag 只增不改。

## v1.0.14 (2026-12-11) — 注册入口内嵌官网 + 登录验证码闭环 + 视觉默认开启

- 注册入口改为内嵌官网 `/register` 短信验证码注册页，完成后跳回登录框回填手机号；桌面端不代填、不读表单、不注入 JS，WebEngine 不可用如实降级到系统浏览器。消除官网验证码注册与桌面端密码注册两套体系冲突导致的"注册点不了、登录也进不去"。
- 登录验证码闭环：`issue_login_captcha()` 拉服务端算术验证码（单次有效/5分钟/IP绑定），登录框在 captcha_required 时展示输入框，由 challenge_id→captcha_id 映射带验证码重登，验过即清零失败计数；行为回归 6/6 PASS。不伪造登录态。
- 视觉随包默认开启（用户书面拍板）：config.example.json vision.enabled=true/provider=gateway/model_key 空；判据改为"默认开启且合规"，行为断言 PASS 53/0 不降，书面理由留痕。
- 并入 DSH 在途改动：安装包预检缺 VC++ 运行库时弹窗给出官方下载地址，不设硬门槛。
- 版本 1.0.13 → 1.0.14 补丁递增，镜像点同步、历史 tag 只增不改；根基门禁 32 文件/26 探针、黄金回归 25 项、登录验证码回归 6/6 全通过。生产发布按发布清单执行。

## v1.0.13 (2026-12-10) — 版本封存固化与生产发布

- 用户拍板把在途代码全部提交、打包、封存并更新进生产；在 1.0.12 之上补丁递增，历史 tag 只增不改。
- 根基门禁三项哈希漂移（`ui/main_window.py`、`core/commander_runtime_fabric.py`、`ui/monitor_dock.py`）按私域书面理由 promote，26 条探针真实重跑、门禁重新取证，不放宽判据。
- 四仓提交后从干净工作区重出 1.0.13 包，签名与 SHA256 随包；云端版本登记、服务端同步、本机安装替换按清单留痕。
- 1.0.12 的 S10/Fabric/实时态势/桌面理解/子进程回收能力全部保留，只增不减；真机目视未验项继续有效。

## v1.0.12 (2026-12-10) — 总指挥实时态势与统一运行时编组（出包版）

- 六层实时态势每次对话现取：L0 系统/窗口、L1 浏览器、L2 桌面代理、L3 微信/IM、L4 任务/编排、L5 闸门/风险、L6 用户/环境；未采集/过期如实标注，用户原文与租户隔离不污染上下文。
- 新增 `core/commander_runtime_fabric.py`：统一事件模型、只读状态融合、计划/执行桥接（复用既有真源与闸门）、回执核验；Fabric 零执行口，缺真实回执不验收。S10 能力只增不减。
- 桌面「能读能懂能执行」闭环接上真实态势：执行前切可见台面并现取一帧，系统状态与画面事实证明进入决策消息；闸门不放宽。
- 退出/崩溃回收子进程，避免孤儿 llama-server；桌面截图目录统一走 `user_data_root()`，安装包与用户数据物理分离。
- 打包显式声明 `core.commander_live_context`，防止动态 import 被裁剪。
- 分层提交、tag v1.0.12 并按新流程出包；真机目视未验项继续有效。

## v1.0.11 (2026-12-10) — 浏览器代理可用性与永久记忆闭环（源码固化，不出包）

- 修复 WebView2 同步递归重入崩溃；搜索结果本地规则补页面摘录与下一步建议；新增 `core/browser_intent.py` 轻量意图层，搜索框只填核心词，复合意图进工作单。
- 意图审计推广到桌面自然说法、平台复合意图与能力标签兜底；`platform_loop` 多意图不再被单模板吞掉。
- 最高法 S9 / 浏览器 B3：非重大安全隐患不弹确认；工作单安全动作自动执行，高风险由 `core/action_guard.py` 单点拦截；登录/扫码/验证码仍提醒真人。
- Agent 连续性：LLM 瞬断、无动作输出、快照瞬断有界自动续跑；终态迟到回调不覆盖已完成结果。
- 永久记忆闭环：站点记忆并入 `core/agent_data_hub.py` 统一只读快照；CLI/GUI 同源注入；成功才回写安全 selector，失败/敏感/跨租户 fail-closed；result/trace 留注入与回写证据。新增 `verify_agent_memory_closure_1210.py` 27/0。
- 版本管理：补打缺失的 v1.0.10 tag（指向本轮 bump 前 HEAD），新增 v1.0.11 增量与 tag；历史 tag 不移动、不改写，不 reset。
- 边界：源码固化，未真机目视、未出包；历史未验项继续有效。

## v1.0.10 (2026-12-10) — 提交层增量守卫：全员只做功能增量（源码固化，不出包）

- 新增 `tools/align_guard/incremental_guard.py`：挂到根仓 pre-commit/pre-push 与三个私域仓 pre-commit；提交前必须真实通过根基门禁（含黄金回归），并对暂存文件做锁命中检查，任一 FAIL 即阻止提交。
- 4 个崩溃/挂死的过期锁按书面理由标 `retired`（条目与 enforced 计数保留，不删锁、不降数量），其判据已由 `verify_foundation_gate_1210` / `verify_golden_regression_1210` 覆盖；提交层不再被失效夹具永久 BLOCK。
- `version_guard.py` 把增量守卫列为受保护判据文件，改动需书面理由。
- 版本订正：v1.0.9 tag 保持不动，新增 v1.0.10 增量与 tag；未 reset、未改写历史 tag。

## v1.0.9 (2026-12-10) — 黄金回归管理：已实现功能只增不减（源码固化，不出包）

- 新增 `private-state/verify_golden_regression_1210.py` 与 `private-state/versioning/golden_regression.json`：为每条已固化探针记录 PASS 计数、PASS 标签与引入版本；每次真实实跑，要求 pass 不减少、旧标签不丢失、账本条目不删除。
- 黄金账本只增不减：新功能必须 `--promote` + 版本严格递增 + 私域书面理由；任何通过数回退或旧功能标签丢失直接 FAIL，不写证据、不放宽判据。
- 根基门禁把黄金回归作为第 18 条探针纳入，新增 `verify_golden_regression_1210` 强制锁；命中架构路径的改动必须重新跑双门禁取证。
- 版本订正：v1.0.8 tag 保持不动，新增 v1.0.9 增量与 tag；未 reset、未改写历史 tag。

## v1.0.8 (2026-12-10) — 架构根基门禁与防回退版本固化（源码固化，不出包）

- 新增架构根基门禁 `private-state/verify_foundation_gate_1210.py`：17 条不变量探针一键串行实跑，任一 FAIL 即整体 FAIL；只有全过才打印 `FOUNDATION_GATE_PASS`。
- 新增 SHA-256 基线 `private-state/versioning/foundation_baseline.json`：14 个架构关键文件 + 全部探针脚本。哈希前进必须 `promote`（版本严格递增 + 书面理由），回退到历史哈希或静默改判据一律拦截。
- 锁注册表新增 `verify_foundation_gate_1210` 强制锁，命中架构路径的改动必须重新实跑取证（证据绑定脚本哈希与退出码）。
- 多用户根基修复：数据槽按租户+任务实例隔离、分享令牌绑定账号、微信就绪会话按租户+binding 隔离、AgentRunner 租户快照与切号迟到信号丢弃、切号/切空间清进程内全局态。
- 版本管理订正：v1.0.7 tag 与 HEAD 漂移通过新增 v1.0.8 tag 消解；历史 tag 不移动/不改写，不 reset、不回退已修代码。
- 订正两份过期探针（按账号即用户/未登录 fail-closed 口径），不放宽判据；全部离屏验证，未真机目视，未出包。

## v1.0.7 (2026-12-09) — 最低 LLM 成本执行闭环五刀（源码固化，不出包）

- 第一刀：云端 LLM 预算化（每任务 0..3，默认 1）+ 本地失败分类；闸门拒绝/急停/授权/敏感/租户/人类动作恒不可恢复，瞬时冲突才有界冷却，未知失败立即收口；预算耗尽只给唯一安全候选，零候选如实 done。
- 第二刀：本地小模型意图优先，只分类抽槽不编排步骤；不喂宪法全文/OCR 全文；本地坏输出回退云端，再失败回退保守清单；来源如实标注。
- 第三刀：prompt 首轮完整、后续增量；安全规则摘要 + 动作名自动生成 + 回读变化 + 未完成里程碑 + 3 步极简历史，6334→1120 字符，禁令不删。
- 第四刀：固定工作流目录 5→26 类，覆盖高频确定性桌面操作；关键词最长命中消歧、并列回退；槽位强转有界、未解析占位符不灌进参数。
- 第五刀：成功轨迹沉淀为候选工作流，零 LLM、租户隔离、参数泛化；候选 pending 不自动转正，人工批准 + 一次性令牌 + 严校验后才装载；仍走同一 dispatch 五闸。
- 修复：工作流历史补子动作名，`verify_done()` 推进型动作识别与空转检测对固定工作流恢复生效。
- 验收：五组专项 145/145；未真机端到端，不出包，dist 仍为 12-07 老包。

## v1.0.6 (2026-12-09) — 桌面全权自动书面授权收口（源码固化，不出包）

- 桌面全权自动：用户 17:2x 重新授权，仅桌面代理场景首帧开会话级全权（不落盘、重启失效）；本租户/本会话/active/full_auto 四项俱全才生效，读不到 fail-closed。
- 降级范围仅限【资金/删除/发布/发送/不可逆】确认；任务卡如实记 risk_downgraded，对话区说明已放行与仍需本人项；其它场景零变化。
- 书面红线边界（COMPLIANCE-REDLINES §8.5）：真人专属、宪法禁止、身份冒用、外部 Agent 逐次授权、F12/急停/点窗接管永不降级。
- 口径变迁如实留痕：17:0x 退回低风险、17:2x 重新授权，本版收口后一次授权，私域书面理由留档；不篡改 v1.0.5 历史。
- 全权链离屏探针 43/43；真机端到端未验，不得宣称无人值守通过。

## v1.0.5 (2026-12-09) — 驾驶舱桌面代理全链路升级（源码固化，不出包）

- 启动即全屏接管：主窗全屏置顶、默认桌面代理页；Esc 逃生热键，注册失败不进全屏；抓屏排除智办自身，AI 五闸零改动。
- 投屏改真·整屏镜像：帧镜像+坐标注入，不再 SetParent 单窗口；真人输入走 human_input 直通（急停/单飞/HUMAN_ 审计保留），不占 AI 闸门。
- 纯镜像全屏专注窗（默认关）：1:1 整屏帧、Esc 退出即销毁；13:45–13:47 真机目视通过。
- Agent 驾驶舱：独立帧流（8fps 可配、零落盘）+ 动作后回读 + 意图拆解 + 五类固定工作流（执行期零 LLM 调用）；歧义先问、红线转真人。
- 总指挥态势层：同源帧 1s 节流+指纹去重+脱敏，仅变化才刷新；低风险建议可一键代办，敏感类只提示。
- 稳定性：COMError 有界重试、值守续跑有界+人工出口、QListWidget deleted 守卫、抓屏退避、退出留痕。
- P0-1 焦点劫持与镜像点击穿透修复（SetWindowLongW 返回值误判 + SWP_FRAMECHANGED + 回读验证），清晰度改 SmoothTransformation。
- 19 组改动探针全绿；三个旧签名/旧实现导致的探针假阴性已修正，未放宽判据。
- 未真机复验：外网页 WebView2 稳定性、长任务命中率、镜像清晰度/点击穿透；不出包，dist 仍为 12-07 老包。

## v1.0.4 (2026-12-08) — 多号轮换、视频内核修复与稳定性增强

- 多号轮换：多微信账号绑定/入口注册/多号调度/绑定守护全链路；窗口定位 fail-closed，多开不猜账号。
- 视频内核：视频站（抖音/快手/B站）自动切换系统 Edge（WebView2）内核框内播放，根治 QWebEngine h264/aac 编解码缺失；普通网页零行为变化。
- 新插件四件套：交付物工作台 / 线索工作台 / 运营指标 / 回复兜底模板。
- 稳定性与安全：企微客服回路、敏感审批、跨租户隔离、急停链路全套压测通过；总指挥派单断链（event 信号遮蔽）根治。
- 门禁：黄金基线重建（capture 67脚本/1582断言 → refine 保留63），判据迁移与白名单补录均有私域书面理由（2026-12-08-golden-judge-migration）。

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
