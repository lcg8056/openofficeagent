# 第三步方案：多模态视觉语义（让总指挥真正"看懂页面"）

> 状态：待用户拍板。日期：2026-12-10。对应前两步：实时态势回灌（`verify_realtime_situation_1210.py`）、运行日志证据（`verify_runtime_log_evidence_1210.py`）。
> 本文只做方案与约束澄清，不含实现；任何路径都不得放宽既有红线（服务端 Key、隐私、闸门、fail-closed）。

## 0. 一句话结论

前两步解决了"看得到画面文字"和"读得到运行日志"，但**按钮变灰、进度条、弹窗类型、图标状态这类语义仍看不懂**——这正是 Trae / WorkBuddy 强于我们的地方。补齐它必须接多模态视觉模型（VLM），而项目的三条硬约束决定了：**不能沿用现有服务端文本网关，也不能走本地纯文本模型**，需要单独开一条受控的视觉通道。方案给出三条路径，推荐 A（服务端扩视觉契约），并给出 B/C 作为不同前置条件下的落地选择。

## 1. 现状与根因（调研实证）

| 环节 | 真源 | 现状 | 对第三步的约束 |
|---|---|---|---|
| 服务端 LLM 契约 | `private-docs/jkgj-ooa-api/routes_ooa_llm_api.py::llm_chat` → `_validate_chat_messages` | **强制 `content` 必须是 `str`**，多模态 content 数组（text+image_url）在协议层被拒；单条≤2万字、总≤8万字 | 现有网关无法传图片，必须扩展服务端契约或另开视觉端点 |
| 客户端 Key 路径 | `core/llm_key_path.py` | 用户端不持明文 Key，所有 LLM 一律经 `LLMGateway` 走服务端账号凭据 | 视觉调用也不能在客户端放明文 Key |
| 现有视觉组件 | `core/vision_provider.py::GLMVisionProvider` | 智谱 glm-4v-flash，直接读 `ZHIPU_API_KEY`（仅 `OOA_DEV_LOCAL_LLM_KEY=1` 放行）；**只做元素定位坐标**，不做页面状态理解 | 产品态关闭，且能力范围需从"定位"扩到"理解" |
| 本地执行器 | `core/local_model_runtime.py` + `hybrid` 配置 | Qwen3.5-0.8B 纯文本模型，llama-server 端点 | 不支持图像输入，不能作为视觉方案 |
| 隐私策略 | `core/privacy_filter.py` | `local_only` 时禁一切云端；出站掩码手机号/证件/银行卡/凭据 | 视觉帧出站受同一策略约束，`local_only` 下必须 fail-closed |
| 成本闸 | `gateway/llm_gateway.py` feature quota + `vision_provider.MAX_CALLS_PER_TASK=3` | 按 feature 分项额度、token 预留/结算/审计 | 视觉要单列 feature 配额，不能蹭文本额度 |

**结论**：第三步的本质工作 = 开一条"经服务端凭据、受隐私策略约束、独立计费"的视觉通道，并把它的输出（结构化页面状态）与画面态势、日志证据三路融合。

## 2. 设计目标与红线

### 目标
把整帧/裁剪帧送 VLM，产出结构化"页面状态事实"，供决策层判定实时进度：
- 当前是什么页面/应用（登录墙、列表页、表单页、结果页、支付页…）
- 关键控件状态（按钮可用/禁用、输入框空/已填、进度条百分比、弹窗类型）
- 与任务目标相关的可见事实（"订单已提交"提示、"共 12 条结果"）
- 异常信号（错误弹窗、加载中、验证码/人脸/支付等真人专属环节）

### 红线（不可放宽）
1. **Key 不出服务端**：客户端零明文 Key；视觉调用必须走服务端凭据（账号域 `jkgj:<uid>`）。
2. **隐私 fail-closed**：`local_only=true` 或隐私同意未给时，一律不发帧、如实标注"未采集"，绝不悄悄上云。
3. **只读零副作用**：视觉理解只读帧，不注入输入、不点按钮、不改闸门；human 动作永远转真人。
4. **有界脱敏**：帧先缩略/裁剪、去敏感区域（密码框、凭据、手机号），限长输出；不把整屏原图无脑外发。
5. **独立计费**：单列 `vision` feature 配额，调用次数/token 双上限，失败不伪造成功。
6. **不偏信单一证据**：视觉结论只做"建议/事实补充"，不能单独触发写操作；与画面 OCR、日志交叉印证。
7. **切租户/急停即弃**：换工作空间、急停、隐私开关关闭时清空视觉缓存，绝不拿旧帧冒充当前画面。

## 3. 三条路径（按前置条件选）

### 路径 A（推荐）：服务端扩视觉契约 `/api/ooa/llm/vision`

**前置**：可在 `private-docs/jkgj-ooa-api` 增一个服务端端点（账号凭据已在服务端）。

做法：
- 服务端新增 `vision_chat`：接受 `{image_base64, question, feature, model_key}`，服务端持 VLM Key 调用，返回结构化 JSON；复用现有积分预留/结算/审计，单列 `vision` feature。
- 客户端 `core/vision_provider.py` 增 `GatewayVisionProvider`，走 `JkgjApiClient` 的新端点，删掉/禁用直连明文 Key 分支（产品态）。
- 扩展点：`_validate_chat_messages` 不动（保持文本网关纯文本契约），视觉走独立端点，互不污染。

优点：完全符合"Key 不出服务端"最高法；复用账号体系与计费；审计完整。
代价：需要服务端配合部署（用户有服务器 `/www/wwwroot/jkgj`，可控）。

### 路径 B：本地视觉模型（Ollama/llama.cpp 跑小 VLM）

**前置**：本机装一个视觉模型（如 qwen2.5-vl-3b / llava 量化版），有足够内存。

做法：
- 扩展 `local_model_runtime` 支持视觉模型端点（当前只管纯文本 gguf）。
- `core/vision_provider.py` 增 `LocalVisionProvider`，走本地 `/api/chat` 带 image。
- 隐私策略天然满足（不出本机），`local_only=true` 时也能用。

优点：零云端成本、隐私最优、不依赖服务端部署。
代价：本机算力/内存门槛；小模型语义理解弱于云端大模型；需要新增模型资产与回收逻辑（沿用 `child_process_release`）。

### 路径 C：服务端文本网关 + 客户端预抽取（无图，纯文本语义增强）

**前置**：不想动服务端、也不想装本地视觉模型。

做法：
- 不上图像，改用更强的结构化文本：把 OCR 框/控件语义/窗口 UIA 树/日志证据组织成紧凑文本，送现有文本网关做"页面状态判定"。
- 即把第一步的 `commander_desktop_situation`（已含 button/field/label/坐标）+ 第二步日志证据，交给文本模型做推理。

优点：零新通道、零 Key 风险、当天可落地。
代价：**不是真视觉**——看不懂纯图标/颜色/进度条/弹窗图形，只是把已有文本证据做更高级的归纳。属于"看起来像第三步，但不解决你提的核心缺口"。

> 我的判断：C 是过渡增强，不是你要的"Trae/WorkBuddy 级看懂页面"。真正补缺口只能 A 或 B。若服务端你能配合改，选 A；若要纯本地隐私，选 B。

## 4. 视觉通道设计（以路径 A 为例）

### 4.1 调用时机（受控、低频）
- 只在**决策步**按需调用：当 OCR 文本不足以判断页面状态（无明确按钮/文字）或日志出现"页面读取失败"时触发；默认每任务 ≤3 次（`MAX_CALLS_PER_TASK`）。
- 不每帧调用：8fps 镜像帧只在有变化时抽样，视觉调用按"里程碑推进/异常"驱动，避免成本爆炸。

### 4.2 帧预处理（隐私与成本）
- 复用 `MirrorLiveFeed.source()` 现取一帧；缩略到 ≤1280px，JPEG 质量 ≤80。
- 敏感区域打码：密码框/凭据输入框/含手机号的区域涂黑（复用 `privacy_filter` + 框坐标）。
- `local_only` 或未登录 → 直接返回"未采集"，不发帧。

### 4.3 输出契约（结构化，非自由文本）
```json
{
  "ok": true,
  "page": "订单提交结果页",
  "state": "success | in_progress | login_wall | error | captcha | payment | unknown",
  "controls": [{"label": "确定", "enabled": true}],
  "progress_hint": "显示『提交成功』与订单号",
  "human_required": false,
  "evidence": ["画面中央有绿色对勾", "文字：订单已提交"],
  "confidence": "high | medium | low"
}
```
- 字段名固定、有界；`human_required=true` 一律转真人，不自动执行。

### 4.4 三路证据融合
- 画面态势（第一步，OCR/控件）+ 日志证据（第二步）+ 视觉语义（第三步）并列注入 `build_messages`。
- 冲突时 fail-closed 到 `need_human`，不自行裁决：例如视觉说"成功"但日志有 ERROR → 判"证据冲突，需核对"。
- 视觉只补充"看不懂的部分"（图标/颜色/状态），与 OCR 重复时以 OCR 为准（更可自证）。

### 4.5 与现有链路的接线（避开门禁文件）
- 复用第一/第二步的注册式 provider 模式：`core/vision_provider.py` 增 `set_vision_semantics_provider()`，`build_messages` 第三路并列注入。
- workbench（`ui/task_pages.py`，非门禁文件）注册 provider，切租户/销毁时注销。
- 不改 `ui/main_window.py`、`core/agent_constitution.py` 等门禁关键文件；能力清单如需新增 ID，走 S10 只增 + 单独 promote（用户拍板后再定）。

## 5. 成本与限额（初步，需拍板）

| 项 | 建议值 | 理由 |
|---|---|---|
| 每任务视觉调用上限 | 3 次 | 沿用 `MAX_CALLS_PER_TASK` |
| 帧尺寸 | ≤1280px / JPEG≤80 | 平衡清晰度与 token |
| 输出 tokens | ≤400/次 | 结构化 JSON 足够 |
| feature 配额 | 单列 `vision`，默认按套餐给 | 不蹭文本额度 |
| 触发条件 | 里程碑推进/异常/OCR 不足 | 避免每步调用 |

## 6. 验证与真机取证路径

1. **离屏验证器**（可立即做）：`verify_vision_semantics_1210.py` 覆盖——输出契约解析、`human_required` 转真人、三路冲突 fail-closed、`local_only` 不发帧、切租户弃旧帧、零落盘零注入、调用上限。
2. **服务端契约验证**（路径 A）：先用假 VLM 端点跑通 `vision_chat` 的鉴权/计费/审计，再接真模型。
3. **真机目视**（必须，不能省）：在可接受的代表性页面（登录墙、列表、表单、结果页、错误弹窗、支付页）逐步观察视觉语义是否与画面一致；记录命中率与误判。
4. **回归**：第一步 23/0、第二步 29/0、桌面多步 21/0、黄金回归 PASS 保持。

## 7. 需要你拍板的三件事

1. **路径选择**：A（服务端扩视觉端点，需你服务器配合部署）还是 B（本地视觉模型，需本机资源）？C 只是过渡，不建议当终点。
2. **隐私口径**：视觉帧允许上云吗？还是必须 `local_only`（那只能选 B）？这决定模型放服务端还是本机。
3. **成本上限**：每任务 3 次视觉调用、单列 `vision` 配额，是否接受？

拍板后我按选定路径落地：先写离屏验证器 + provider 骨架，再接端点/模型，最后真机取证。
