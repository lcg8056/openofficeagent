Open Office Agent 用户个性化与记忆系统 — 技术架构说明
目标：让 Open Office Agent 具备用户偏好、永久记忆、凭据安全存储能力，所有功能来自开源项目组装，不重复造轮子。

一、要达成的用户体验
用户通过自然语言即可操作：

用户说的话	系统应该做的事
“记住我叫张三，我是产品经理”	写入用户画像（姓名、角色）
“以后图表都用暗色主题”	写入偏好配置
“保存 github.com 的密码，账号是 zhangsan@email.com”	加密存储凭据，后续自动填充
“上周我让你干什么了”	检索历史对话/任务记录
“自动登录微博”	读取凭据 → 自动填写登录表单
“我偏好输出用 Markdown”	写入输出偏好，后续 Agent 据此决策
二、整体架构
在现有 29 插件体系上增加 3 个新插件（或合并为 1 个 personalization_tool 大插件），后端用 3 个独立服务/存储层支撑。

text
┌─────────────────────────────────────────────────────────────┐
│                    Open Office Agent 主程序                     │
├─────────────────────────────────────────────────────────────┤
│                                                             │
│   ┌─────────────────┐  ┌─────────────────┐  ┌───────────┐  │
│   │ preferences_tool│  │ credential_tool │  │ memory_tool│  │
│   │  (读写偏好)      │  │  (加密存密码)   │  │ (记忆系统) │  │
│   └─────────────────┘  └─────────────────┘  └───────────┘  │
│                                                             │
├─────────────────────────────────────────────────────────────┤
│                      存储层（后端）                          │
│   ┌──────────────┐  ┌──────────────┐  ┌──────────────┐    │
│   │ YAML/JSON    │  │ 加密文件     │  │ SQLite       │    │
│   │ (用户偏好)   │  │ (凭据)       │  │ (记忆库)     │    │
│   └──────────────┘  └──────────────┘  └──────────────┘    │
│                                                             │
│   密钥存储：系统密钥链 (Windows Credential Manager /        │
│   macOS Keychain / Linux Secret Service) 或 本地加密文件    │
└─────────────────────────────────────────────────────────────┘
三、三个插件的详细规格
插件1：preferences_tool（用户偏好）
开源依赖：

pyyaml 或 ruamel.yaml —— YAML 读写（人类可读）

或直接使用 json（标准库）

存储位置：
~/.openofficeagent/preferences/user_preferences.yaml

功能清单：

方法	作用	参数
get(key)	读取某个偏好	key: string
set(key, value)	写入/更新偏好	key: string, value: any
get_all()	获取全部偏好	无
reset()	恢复默认	无
Agent 调用示例：

text
preferences_tool.get("chart_style") → "dark"
preferences_tool.set("default_llm", "ollama/qwen2.5:1.5b")
默认偏好结构（首次启动自动生成）：

yaml
user:
  name: ""
  role: ""
  language: "zh-CN"
  timezone: "Asia/Shanghai"

work:
  default_workspace: "~/OOAWorkspace"
  default_browser: "pyqt"  # pyqt | playwright

output:
  preferred_format: "markdown"   # markdown | pdf | excel
  chart_style: "light"           # light | dark
  summarization_length: "medium" # short | medium | long

privacy:
  auto_save_sessions: true
  clear_history_on_exit: false

automation:
  max_steps: 30
  default_timeout: 60
  confirm_dangerous_actions: true
插件2：credential_tool（凭据安全存储）
开源依赖：

cryptography —— 加密（Fernet 对称加密）

可选：keyring —— 对接系统密钥链（Windows Credential Manager / macOS Keychain / Linux Secret Service）

存储策略（二选一，优先方案 A）：

方案	实现方式	优点	缺点
A. 系统密钥链（推荐）	keyring 库	安全、用户无感、操作系统管理	Windows/macOS/Linux 行为略有差异
B. 本地加密文件（备选）	cryptography	跨平台一致	需要用户设置主密码
功能清单：

方法	作用	参数
save(domain, username, password, extra)	保存凭据	domain, username, password, extra(optional)
get(domain)	获取凭据	domain → {username, password, extra}
list()	列出所有已保存的域名	无 → [domain1, domain2, ...]
delete(domain)	删除凭据	domain
fill_form(page, domain)	自动填充表单（由 Agent 调用）	page, domain
存储格式（凭据项）：

json
{
  "username": "zhangsan@email.com",
  "password": "encrypted_password",
  "extra": {
    "note": "公司邮箱",
    "url": "https://github.com/login"
  },
  "updated_at": "2026-08-19T10:00:00"
}
Agent 调用示例：

text
credential_tool.save("github.com", "zhangsan@email.com", "mypassword")
credential_tool.get("github.com") → {username: "...", password: "..."}
credential_tool.fill_form(page, "github.com")  # 自动填入
插件3：memory_tool（永久记忆）
开源依赖：

sqlite3（Python 标准库） —— 结构化记忆

chromadb（已有） —— 语义记忆/向量检索

存储位置：
~/.openofficeagent/memory/memory.db

功能清单：

方法	作用	参数
remember(key, value)	记住一条信息	key, value(any)
recall(key)	回忆一条信息	key → value
remember_conversation(goal, steps, result)	记住一次任务	goal, steps(json), result
search_memory(query)	语义搜索记忆（用 chromadb）	query → [{content, source, time}]
get_history(limit)	获取历史任务	limit(optional) → [列表]
forget(key)	忘记某条信息	key
记忆类型：

类型	说明	示例
用户事实	用户主动告知的信息	"我是产品经理" → key: "user.role", value: "产品经理"
任务记忆	完成的任务及结果	"上周你帮我爬了微博数据"
上下文	任务中的中间信息	"这个项目用的是 Python 3.14"
语义记忆	通过语义检索找回	"关于 PDF 的事情" → 检索相关记忆
Agent 调用示例：

text
memory_tool.remember("user.role", "产品经理")
memory_tool.recall("user.role") → "产品经理"
memory_tool.remember_conversation("爬取微博数据", [...], "成功爬取100条")
memory_tool.search_memory("微博") → 找到之前的任务记录
四、用户画像（自动生成，无需单独插件）
由 preferences_tool + memory_tool 共同支撑，不新增独立插件。

用户画像数据存储在 preferences_tool 的 user.* 命名空间下，由 Agent 自动学习：

触发	动作
用户说“我是产品经理”	preferences_tool.set("user.role", "产品经理")
用户说“用暗色图表”	preferences_tool.set("output.chart_style", "dark")
用户反复使用某个工具	记录频率，Agent 优先推荐高频工具
五、数据目录规范
text
~/.openofficeagent/
├── preferences/
│   └── user_preferences.yaml          # YAML 偏好文件
├── memory/
│   ├── memory.db                      # SQLite 记忆库
│   └── chromadb/                      # 向量索引（由 chromadb 自动管理）
├── credentials/
│   ├── key.key                        # 加密密钥（方案 B 使用）
│   ├── github.com.enc                 # 加密凭据（方案 B 使用）
│   └── weibo.com.enc
└── config.json                        # 已有，不重复
六、与现有 29 插件的集成方式
这三个插件以标准插件形式放入 plugins/tools/，由 PluginManager 自动发现。

text
plugins/tools/
├── preferences_tool/
│   ├── plugin.json
│   └── main.py
├── credential_tool/
│   ├── plugin.json
│   └── main.py
└── memory_tool/
    ├── plugin.json
    └── main.py
Agent 启动后，25 个工具变成 28 个工具（新增 3 个）。

七、依赖新增
在 requirements.txt 追加：

text
# 用户个性化插件新增依赖
pyyaml>=6.0.0          # YAML 读写
cryptography>=42.0.0   # 加密
keyring>=24.0.0        # 系统密钥链（可选）
八、给 DeepSeek 的指令（复制到对话框）
text
请组装用户个性化与记忆系统，从开源市场找项目，不重造轮子：

【插件1：preferences_tool】
- 依赖：pyyaml
- 功能：读写 ~/.openofficeagent/preferences/user_preferences.yaml
- 方法：get(key), set(key, value), get_all(), reset()
- 首次启动自动生成默认偏好模板

【插件2：credential_tool】
- 依赖：cryptography 或 keyring
- 功能：安全存储/读取/删除凭据
- 方法：save(domain, username, password, extra), get(domain), list(), delete(domain)
- 优先方案：用 keyring 对接系统密钥链（Windows Credential Manager / macOS Keychain / Linux Secret Service）
- 备选方案：用 cryptography 本地加密存储

【插件3：memory_tool】
- 依赖：sqlite3（标准库）+ 已有的 chromadb
- 功能：永久记忆 + 语义检索
- 方法：remember(key, value), recall(key), remember_conversation(goal, steps, result), search_memory(query), get_history(limit), forget(key)
- 两种记忆：结构化记忆（SQLite）+ 语义记忆（chromadb）

要求：
1. 三个插件都以标准插件格式放入 plugins/tools/
2. plugin.json + main.py 完整
3. 所有方法可被 Agent 自然语言调用
4. 加密密钥/主密码方案由系统密钥链管理，用户无感
5. 兼容 Windows/macOS/Linux
6. 与现有 29 插件体系无缝集成
九、预期效果
完成后，Open Office Agent 将具备：

能力	用户怎么说
记住我是谁	“记住我叫张三”
记住我的偏好	“以后都用暗色图表”
存密码	“保存 github 密码”
自动登录	“登录 github”
回忆历史	“上周我做了什么”
语义搜索	“我之前关于 PDF 的讨论”
