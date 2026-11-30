# Open Office Agent（开源办公助手）V1.0 白皮书

> **版本**：V1.0.0 ｜ **英文名**：Open Office Agent ｜ **中文名**：开源办公助手 ｜ **简称**：OOA
> **发布**：2025 ｜ **许可证**：Open Core（开源层 MIT + 商业层闭源随包分发）
> **口号**：告别机械性网页点击 —— 让 AI 替你在网页上完成重复操作

---

## 一、摘要

Open Office Agent（开源办公助手，简称 OOA）是一款面向办公室白领的**个人网页效率工作台**：用户用一句话描述目标，内置 AI Agent 自动打开网页、点击、填写、提取、保存，把重复的网页操作变成"说一句话"。

OOA 的核心技术主张是 **"一切皆插件"**——AI 引擎、浏览器自动化、文档处理、知识库、语音、定时任务等全部能力由 47 个内置工具插件 + 46+ 个成熟开源组件拼装而成，并配套**插件市场**与**即时生产插件**两级自愈机制：Agent 缺能力时自动检索市场安装；市场无匹配时用用户自己的大模型现场生成插件并上架。数据默认留在本机，配合本地 LLM 兜底与省成本引擎，实现"便宜、隐私、可控"的办公自动化体验。

---

## 二、背景与问题

### 2.1 数字化办公的"最后一公里"是重复点击

企业数字化系统（OA / ERP / 报销 / 人事 / 财务 / 采购）覆盖了绝大多数办公流程，但系统与系统之间、系统与本地文件之间缺乏打通能力。白领每天大量时间消耗在机械性操作上：

| 场景 | 用户实际在做的事 |
|---|---|
| 查数据 | 登录 → 翻页 → 逐条复制 → 粘贴到 Excel |
| 填表格 | 打开 Excel → 一条条复制 → 粘贴到系统表单 → 提交 |
| 传文件 | 找本地路径 → 点上传控件 → 等响应 → 确认结果 |
| 批量处理 | 一条记录开一个页面 → 查询 → 记录 → 下一个 |
| 日常收集 | 每天定时打开竞品页面 → 复制价格 → 整理入库 |

这些操作**有明确规则、高重复、低创造**，是 AI Agent 的理想应用场景。

### 2.2 现有方案的痛点

- **通用 AI 助手**：只能"说"，不能"做"——无法真正操作浏览器与本地文件；
- **RPA（机器人流程自动化）**：需要专业开发人员录制流程、维护脚本，成本高、门槛高、难适配页面变化；
- **无头浏览器框架**：面向开发者，普通白领无法使用；
- **云端自动化服务**：页面数据与账号凭据上云，存在隐私与合规风险。

OOA 的差异化定位：**本地优先（数据不出本机）+ 自然语言驱动（一句话干活）+ 插件化扩展（生态自愈）+ 低成本（本地 LLM 兜底）**。

---

## 三、产品定义

| 项 | 内容 |
|---|---|
| **英文名** | Open Office Agent |
| **中文名** | 开源办公助手 |
| **简称** | OOA |
| **产品形态** | Windows 桌面应用（PyQt6 + QtWebEngine 浏览器壳），双击安装即用 |
| **目标用户** | 办公室白领（行政 / 财务 / 运营 / HR / 文员等高频网页工作者） |
| **核心价值** | 把"查、填、传、搬、收"五类重复网页操作，从"手动点击"变为"一句话交给 Agent" |
| **技术底座** | AI Agent 循环 + 插件化架构 + 本地存储 + 多 LLM（Ollama / OpenAI / DeepSeek / Claude） |

### 3.1 核心价值主张

1. **省时**：重复操作自动化，一次配置长期复用；
2. **省钱**：本地 LLM 优先 + 语义缓存 + 上下文裁剪，云端 token 消耗最小化；
3. **省心**：三级插件兜底（内置 → 市场 → 即时生成），任何网页操作都能自动化；
4. **安全**：数据留在本机，凭据加密存储，文件访问显式授权；
5. **开放**：一切皆插件，SDK 开源，人人可开发、可上架、可分享。

---

## 四、产品能力体系

### 4.1 AI Agent 引擎（核心）

OOA 内置"**观察 → 思考 → 行动**"Agent 循环：

```
用户自然语言目标
   ↓
① 观察：注入 RAG 知识库上下文 + 用户偏好，抓取当前页面快照（标题/正文/可交互元素）
   ↓
② 思考：LLM 决策输出 JSON（thinking / action / params）
   ↓
③ 行动：调用对应工具插件执行（点击/填写/导航/读文件/发邮件…）
   ↓
④ 循环：等待页面稳定 → 下一轮，直到 LLM 判定 done
   ↓
⑤ 记忆：任务完成自动写入永久记忆，下次更懂你
```

关键设计：

- **工具即插件**：LLM 输出的 action 名与插件名严格一致，工具表变化（新装插件）自动刷新系统提示词；
- **小模型适配**：本地小模型（如 qwen2.5:1.5b）自动切换极简提示词模板，保证 JSON 输出稳定；输出无法解析时用极简模板重试一次，绝不静默当作"任务完成"；
- **可干预**：Agent 在工作线程执行，UI 不冻结；步骤轨迹实时可视化（思考/操作/结果），可随时停止；
- **多 LLM 切换**：统一 Provider 接口，Ollama（本地免费）/ OpenAI / DeepSeek / Claude 一键切换，同一套配置同时供 browser-use 框架使用。

### 4.2 三级插件兜底（自愈闭环）

Agent 遇到未知操作时自动触发能力补全，全程无感：

```
任务需要能力 X
   ├─ ① X ∈ 内置 47 插件？ ────────── 是 → 直接使用 ✅
   ├─ ② 否 → 语义检索插件市场 ──────── 命中 → 自动安装 → 使用 ✅
   └─ ③ 否 → 用你的大模型生成新插件 ── 校验/安全审计 → 安装 → 上架市场 → 使用 ✅
```

- 市场检索：`market_search` 插件调用市场语义搜索接口（向量检索 → 关键词降级 → 本地模糊回退），命中即自动安装并热加载；
- 即时生成：`plugin_generator` 用用户自己的 LLM 按 SDK 规范生成插件，经**高危模式扫描 + 语法编译 + SDK 契约校验**三重把关后自动安装、可选上架市场，工具表即时刷新，Agent 下一步即可调用。

### 4.3 办公刚需工具集（47 个内置工具）

| 能力域 | 代表插件 |
|---|---|
| 网页操作 | click / fill / navigate / scroll / read / content（正文提取）/ search / tabs / watch |
| 浏览器 Agent | browser_use_tool（browser-use 开源框架）、playwright_tool |
| 文件与办公 | file_system、clipboard_tool、download_tool、screenshot_tool、pdf_tool、excel_tool、doc_tool、chart_tool |
| 数据与知识 | knowledge_tool（RAG）、database_tool、analytics_tool（duckdb）、memory_tool |
| 媒体与感知 | ocr_tool（easyocr）、speech_tool（Whisper）、tts_tool（edge-tts）、image_tool、qrcode_tool |
| 网络与集成 | crawler_tool、email_tool、email_send_tool、network_tool（FTP/SFTP/SMB）、ssh_tool、rss_tool、google_tool、notion_tool |
| 自动化与调度 | scheduler_tool、cron_tool、workflow_tool（标准工作流协议） |
| 个性化与安全 | preferences_tool、credential_tool（加密凭据）、sync_tool（跨设备同步） |
| 商业能力 | membership_tool（会员/订阅）、market_search、plugin_generator、cost_guard |

### 4.4 标准工作流协议（Task Blueprint）

把"用户随口一句话"升级为**可确认、可回溯、可复用**的标准工作单：

- **六要素**：目标（objective）→ 输入（inputs）→ 步骤（steps）→ 逻辑（logic）→ 验收（acceptance）→ 汇报（report）；
- **执行前确认**：Agent 先把自然语言解析为结构化工作单展示给用户，确认后才执行（信任机制）；
- **依赖与条件**：步骤支持 `depends_on` 依赖链与 `if` 条件等待（自动调用 watch 工具真实等待页面内容出现）；
- **失败策略**：超时 / 重试 / 失败处理（询问 / 跳过 / 终止）可配置；
- **可复用**：工作单保存为模板（SQLite），一键重跑，沉淀"个人自动化流程库"。

### 4.5 个性化与记忆系统

- **用户偏好注入**：姓名、角色、输出偏好（格式/图表风格/总结长度）自动注入 Agent 决策提示词；
- **凭据加密存储**：系统密钥链（keyring）+ Fernet 加密，登录表单自动填充；
- **永久记忆**：任务完成自动记忆（SQLite 结构化 + chromadb 语义索引），可语义搜索回忆；
- **多用户隔离**：同一设备多用户，偏好/记忆/凭据/工作区按用户目录完全隔离（可选密码认证）；
- **跨设备同步**：偏好与记忆经 Git 远程仓库同步。

### 4.6 本地知识库（RAG）

- chromadb 向量数据库，完全本地、隐私安全；
- 支持添加文本 / 导入本地文档，语义检索 top-k 自动注入 Agent 上下文；
- 首次使用自动下载 embedding 模型，之后离线可用。

---

## 五、系统架构

### 5.1 总体架构

```
┌─────────────────────────── 用户端（桌面应用） ───────────────────────────┐
│  UI 层（PyQt6）                                                         │
│    主窗口（地址栏 / 多标签 / 会话选择 / 用户切换）                        │
│    Agent 面板（对话 + 步骤轨迹）+ 市场 / 设置 / 偏好 / 会员 / 历史窗口      │
├────────────────────────────────────────────────────────────────────────┤
│  引擎层（core/）                                                        │
│    PluginManager（插件生命周期）  AgentEngine（观察-思考-行动循环）        │
│    CostGuard（省成本引擎）        BrowserEngine（WebEngine 壳 + JS 执行）  │
│    SessionManager（登录态隔离）   UserManager（多用户）                   │
│    ServiceRegistry（契约化注入）  ConfigCenter（统一配置）                │
│    Workflow（标准工作单）         EventBus（插件事件总线）                │
├────────────────────────────────────────────────────────────────────────┤
│  插件层（plugins/ + SDK）                                               │
│    llm_adapter（Ollama/OpenAI/DeepSeek/Claude）                          │
│    tools/（47 个工具插件）  skills/（3 个技能包）                         │
├────────────────────────────────────────────────────────────────────────┤
│  存储层                                                               │
│    SQLite（工作流/记忆/会员/后台）  chromadb（RAG/语义缓存）              │
│    duckdb（分析）  JSON/YAML（配置/偏好/历史/定时任务）  文件系统           │
└────────────────────────────────────────────────────────────────────────┘
                        │ 插件上架 / 下载 / 审核 / 社区 / 会员
                        ▼
┌─────────────────────────── 生态层（本地后端服务） ───────────────────────┐
│  插件市场 market（:8765，零依赖 HTTP，上传/审核/下载/评分/语义搜索）        │
│  管理后台 admin（:8766，Flask-Admin，用户/会员/订单/系统/日志）             │
│  内嵌社区 community（:8767，FlaskBB 论坛）                                │
│  AutoOps 运维 ops（插件审计/探活重启/安全检测/社区屏蔽词）                  │
└────────────────────────────────────────────────────────────────────────┘
```

### 5.2 关键技术设计

| 设计点 | 实现 |
|---|---|
| 插件加载 | 递归发现 `plugin.json` → 依赖递归解析 → 动态 import（模块名加唯一前缀防遮蔽）→ configure/on_load/register_hooks/set_services 生命周期 |
| 懒加载 | tool 类插件默认懒加载，首次访问才实例化（省内存、加快启动）；Agent 启动时显式触发全量工具加载以构建提示词 |
| 服务注入 | ServiceRegistry 契约化注册（llm/engine/main_window/plugin_manager/cost_guard/market_url），分两阶段接线，替代散落的私有属性注入 |
| 页面操作 | BrowserEngine 统一 `execute_js`（同步模式 QEventLoop + 超时保护）；`wait_for_ready` 轮询页面稳定替代固定 sleep |
| 文件上传 | FilePickerPage 预设路径，`<input type=file>` 自动选中本地文件（填表/传文件刚需） |
| 会话隔离 | 每个标签页独立 QWebEngineProfile，Cookies/LocalStorage/缓存隔离，实现"一次登录，处处自动" |
| 事件总线 | 纯内存 EventBus，插件间 publish/subscribe 解耦通信，异常隔离 |

### 5.3 数据与隐私边界

- 用户数据默认存放在 `~/.openofficeagent/`（日志/历史/用户目录）；
- 凭据使用系统密钥链 + Fernet 加密；配置文件不落明文密钥（环境变量优先）；
- 文件访问显式授权弹窗（允许一次 / 始终允许此目录 / 拒绝）；
- 外部插件加载前静态沙箱扫描（import 白名单 + 高危模式拦截），市场安装包防路径穿越（Zip Slip）；
- 插件生成代码三重校验（高危模式正则 + 语法编译 + SDK 契约），上架进市场待审核。

---

## 六、插件生态

### 6.1 插件协议

- **清单**：`plugin.json`（name / version / type / entry_point / dependencies / permissions / lazy 等，严格校验）；
- **入口**：`entry_point: "main.py:ClassName"`；
- **SDK 基类**：`BasePlugin` / `ToolPlugin`（`execute(page, **kwargs)`）/ `LLMAdapterPlugin`（`chat(messages)`）/ `SkillPlugin` / `UIExtensionPlugin`；
- **生命周期**：`configure(config)` → `on_load()` → `register_hooks()` → `set_services(services)`；卸载反向执行，副作用可逆。

### 6.2 插件市场（market，:8765）

- 零第三方依赖 HTTP 服务（Python 标准库），可独立部署或本地运行；
- 完整 API：列表 / 详情 / 版本 / 下载（计数）/ 图标 / 评分（按 user_id 去重）/ 语义搜索 / 热门榜 / 统计；
- **审核流转**：上传默认 `pending`（待审核）→ 管理员审核 `approved` / `rejected` → 通过前不可见不可下载；携带管理令牌可直达通过；
- **严格模式**：未配置管理令牌时拒绝一切写操作（上传/审核/删除），防止开放市场被滥用。

### 6.3 即时生产插件（plugin_generator）

用户用自己的大模型，按 few-shot 模板生成符合 SDK 规范的插件：

```
自然语言需求 → LLM 生成 {name, version, description, dependencies, code}
  → JSON 提取 → 安全审计（高危模式）→ 语法编译 → SDK 契约校验
  → 写入 plugins/tools/<name>/ 并热加载 → 可选打包上架市场（进审核）
```

### 6.4 社区（community，:8767）

- 基于 FlaskBB 2.x 的开源论坛（版块/主题/回复/搜索/管理），内嵌在工作台标签页内使用，不跳出应用；
- 面向使用交流、插件分享、问题求助，是插件生态的"人"的连接层。

---

## 七、技术栈与开源组装

OOA 坚持**不重复造轮子**：核心能力全部复用成熟开源项目，只写薄薄的胶水插件接入统一插件系统。

| 领域 | 开源组件 |
|---|---|
| AI 浏览器 Agent | browser-use · Playwright |
| 网页内容提取 | trafilatura · readability-lxml · markdownify |
| 知识库 / 数据 | chromadb · duckdb · SQLAlchemy |
| OCR / 语音 | easyocr · Whisper · edge-tts |
| 文档 / 表格 | python-docx · fpdf2 · openpyxl · pypdf · pdfplumber |
| 本地大模型 | Ollama · transformers · sentence-transformers |
| 社区 / 后台 | FlaskBB · Flask-Admin |
| 支付 | Stripe |
| 桌面 / 打包 | PyQt6 · PyInstaller · Inno Setup |
| 调度 / 运维 | schedule · apscheduler · bandit · psutil · pip-audit |

> 各组件保留其自身许可证（Apache-2.0 / MIT / BSD / GPL 等），完整清单见 [内置插件清单](plugins.md)。

---

## 八、安全与隐私

1. **数据本地优先**：RAG 知识库、记忆、凭据、历史、工作流全部存于本机，不上传；
2. **凭据加密**：系统密钥链 + Fernet 对称加密，配置不落明文；
3. **插件沙箱**：外部插件加载前 AST 静态检查（import 白名单 / 禁 eval·exec·open 写 / 高危调用拦截），严格模式可拒绝高危插件；
4. **下载安全**：市场安装包解压前逐条目校验，防 Zip Slip 路径穿越；
5. **生成代码审计**：LLM 生成插件必经高危模式扫描 + 语法编译 + SDK 契约三重校验，禁 eval/exec/系统调用；
6. **权限弹窗**：Agent 访问沙箱外文件需用户显式授权；
7. **市场治理**：上传进审核、严格模式令牌、AutoOps 关键字屏蔽与插件审计、管理后台审计日志；
8. **服务鉴权**：admin/community secret 随机生成或环境变量注入，不硬编码默认口令。

---

## 九、商业模式（Open Core 开放核心）

OOA 采用 **Chrome/Chromium、VS Code 模式**的 Open Core 分层：

| 层 | 内容 | 许可/分发 | 商业意图 |
|---|---|---|---|
| 🟢 开源层 | 插件 SDK、插件市场服务器、文档站、内置插件、安装打包工具 | **MIT**（GitHub 公开仓库） | 换生态、换信任、换开发者 |
| 🟡 社区层 | 内嵌论坛、基础工具插件 | MIT | 生态内容与用户粘性 |
| 🔴 商业层 | 核心 Agent 编排引擎、官方管理后台、会员订阅、AutoOps 运维 | **闭源**（随安装包二进制分发） | 保壁垒、保安全、保收入 |

**变现链路**：

1. **免费获客**：开源层 MIT + 一键安装 + 本地 LLM 兜底，零门槛使用；
2. **会员订阅**：免费 / 基础（¥19/月）/ 专业（¥49/月）/ 企业（¥199/月）四级权益，Stripe Billing 管理（无 Key 降级本地模式）；
3. **插件分成**：付费插件 / 技能包市场，作者与平台分成（未来）；
4. **源码授权**：企业二次开发 / 自部署，付费获取商业层源码；
5. **生态运营**：插件市场网络效应 + 社区 + AutoOps 自动化运维，形成平台护城河。

---

## 十、成本模型（Cost Guard）

省成本引擎是 OOA 的护城河之一——"同样的功能，谁便宜用户用谁"：

```
用户任务
   ↓ ① 语义缓存命中？（chromadb，相似度 > 0.88）── 是 → 0 token ✅
   ↓
   ↓ ② 任务简单？（点击/填写/滚动/等待…）── 是 → 本地 Ollama 小模型（免费）✅
   ↓ ③ 复杂任务（推理/拆解/生成）── → 云端大模型
   ↓ ④ 上下文裁剪：页面快照只发必要部分 + 历史只留最近 3 步
   ↓ ⑤ 回复存入缓存，下次相似任务命中
```

- **分层路由**：关键词判定简单/复杂任务，本地优先、云端兜底；
- **语义缓存**：历史请求语义去重，命中免调 LLM（每次命中约省 200 token）；
- **上下文裁剪**：快照保留头尾截断、历史截断，控制 token 增长；
- **硬件智能推荐**：按内存/显存/磁盘推荐 qwen2.5 模型档位（1.5b / 3b / 7b / 14b），更大模型效果更好、云端兜底更少；
- **实时统计**：总调用 / 缓存命中率 / 本地路由率 / 预估节省 token 可视化报告。

---

## 十一、V1.0 发布范围与路线图

### 11.1 V1.0 已交付能力

- ✅ AI Agent 引擎（观察-思考-行动循环，多 LLM，工作线程执行，步骤轨迹可视化）
- ✅ 47 个内置工具插件 + 3 个技能包 + LLM 适配器
- ✅ 插件市场（上传/审核/下载/评分/语义搜索/统计）+ 应用内市场窗口
- ✅ 即时生产插件（LLM 生成 → 三重校验 → 安装 → 上架）
- ✅ 标准工作流协议（Task Blueprint）+ 跨网页流水线（tabs + watch）
- ✅ 个性化与记忆（偏好/凭据/永久记忆/多用户/跨设备同步）
- ✅ 本地知识库 RAG + 省成本引擎（路由/缓存/裁剪）
- ✅ 定时任务（schedule / cron）与执行历史
- ✅ 内嵌社区（FlaskBB）+ 官方管理后台（Flask-Admin）+ AutoOps 运维
- ✅ 会员与订阅（四级 + Stripe Billing）
- ✅ 一键安装（PyInstaller + Inno Setup + 环境自动补齐 + 本地模型智能推荐）
- ✅ Open Core 双仓库分发（`scripts/export_public.py` 生成公开快照）

### 11.2 路线图（V1.x → V2.0）

| 版本 | 方向 |
|---|---|
| V1.1 | 安装包自动更新、官网下载站、错误上报与崩溃恢复 |
| V1.2 | 付费插件市场与作者分成、插件评分/评论体系完善 |
| V1.5 | 移动端（手机遥控 / 任务查看）、企业版集中管理（策略下发/审计） |
| V2.0 | "个人 Agent 操作系统"：多 Agent 协作、工作流编排器可视化、跨设备实时同步、插件工作台 |

---

## 十二、附录

### 12.1 仓库目录结构

```
openofficeagent/
├── main.py               # 应用入口（装配）
├── core/                 # 引擎层（插件管理 / Agent 循环 / 省成本 / 配置 / 用户 / 工作流…）
├── ui/                   # PyQt6 界面（主窗口 / Agent 面板 / 市场 / 设置 / 会员…）
├── plugins/              # 插件（llm/ tools/ skills/）
├── sdk/                  # 插件开发 SDK（plugin_base.py）
├── market/               # 插件市场服务器（:8765）
├── admin/                # 官方管理后台（:8766）
├── community/            # 内嵌社区（FlaskBB，:8767）
├── ops/                  # AutoOps 运维（审计/监控/安全/屏蔽词）
├── installer/            # 打包（PyInstaller spec + Inno Setup + 环境搭建器）
├── docs/                 # 文档站（mkdocs）
├── examples/             # 示例插件
├── scripts/              # 公开仓库导出等工具
├── config.json           # 应用配置
└── services.yaml         # 后端服务编排（端口/令牌/数据目录）
```

### 12.2 本地服务端口

| 服务 | 端口 | 说明 |
|---|---|---|
| 插件市场 market | 8765 | 零依赖 HTTP |
| 管理后台 admin | 8766 | Flask-Admin |
| 社区 community | 8767 | FlaskBB |
| Ollama（外部） | 11434 | 本地 LLM |

### 12.3 术语表

| 术语 | 说明 |
|---|---|
| OOA | Open Office Agent（开源办公助手） |
| Agent 循环 | 观察 → 思考 → 行动 的迭代执行过程 |
| 插件三级兜底 | 内置插件 → 市场检索安装 → LLM 即时生成 |
| Task Blueprint | 六要素标准工作单（目标/输入/步骤/逻辑/验收/汇报） |
| Cost Guard | 省成本引擎（语义缓存 + 分层路由 + 上下文裁剪） |
| Open Core | 开源核心 + 商业服务分层的分发模式 |
| AutoOps | 自动运维（插件审计 / 探活重启 / 安全检测 / 社区治理） |

---

*本白皮书基于 OOA V1.0 代码库（`core/`、`plugins/`、`market/`、`admin/`、`community/`、`ops/`、`installer/`）与产品文档整理。Open Core 分层：开源层代码公开于 GitHub（MIT），商业层随安装包二进制分发。*
