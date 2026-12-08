# 🤖 用你自己的大模型生产插件（插件工厂闭环）

智办 支持**用户用自己的大模型直接生产插件**，形成完整生态闭环：

```
用户描述需求 ──→ 你的 LLM 生成插件代码 ──→ 自动校验 ──→ 自动安装（立即可用）
     ↑                                                    │
     └──────────── 市场检索/调用 ◄── 市场审核通过 ◄── 自动上架市场
```

## 一、用户大模型 → 新插件（plugin_generator）

对 Agent 说一句话即可（也可在浏览器地址栏输入）：

```
"帮我做一个把网页转成 PDF 的工具"
"生成一个定时抓取新闻的插件，并上传到插件市场"
```

Agent 自动调用 `plugin_generator` 工具完成：

1. **LLM 生成**：用你当前配置的 LLM（Ollama / OpenAI / DeepSeek / Claude 任选）
   + SDK few-shot 模板生成 `plugin.json` + `main.py`
2. **自动校验**：
   - JSON 结构合法性、插件名规范（小写下划线）
   - 代码语法（py_compile）
   - 必须继承 `ToolPlugin`（符合 SDK）
   - **安全审计**：拦截 eval/exec、shell=True、危险反序列化等高危模式
3. **自动安装**：写入 `plugins/tools/<name>/` 并热加载，**立即注册进 Agent 工具**
4. **可选上架**：`publish_to_market=true` 时打包上传插件市场（带作者名，进入待审核）

## 二、缺插件时全自动编排（Agent 内置策略）

**这是核心闭环**：Agent 在任务中如果发现需要的能力**不在现有工具列表**中，
不会放弃或编造工具名，而是自动执行"补插件三连"：

```
用户任务需要某能力（如"生成词云图片"）
        │
        ▼ ① 检索市场（marketsearch，只看已审核插件）
   ┌────┴────┐
   │ 有匹配?  │
   └────┬────┘
    是   │   否
   ┌────┴────┐
   ▼         ▼
 自动安装   ② 调用 plugingenerator
    │        用你当前的大模型生成新插件
    │        （自动校验 / 安装 / 上架市场）
    └────┬────┘
        ▼ ③ 工具集刷新（新工具进入提示词）
        ▼ ④ 用新工具继续完成用户任务 ✅
```

实现要点（`core/agent_engine.py`）：

- **系统提示词内置规则**：告知大模型"能力不足时先 `marketsearch` 检索市场，市场无匹配则 `plugingenerator` 生成"，LLM 会自主走这个流程
- **`_auto_provision` 兜底**：即使 LLM 输出了未知操作名，引擎也会自动触发
  "检索 → 生成 → 刷新 → 指引"编排，返回可调用的**工具注册名**（如插件 `word_cloud` → 工具 `wordcloud`）
- **工具集指纹检测**：主循环每步比对工具签名，新插件安装后**自动重建系统提示词**，让大模型立刻用上新工具
- **作者署名**：生成插件自动带上当前用户名（`~/.openofficeagent` 用户系统）

> 实测闭环：`未知操作 word_cloud → 市场无匹配 → LLM 生成词云插件 → 安装/上架
> → 工具表刷新 → 直接调用成功`，全程无需人工干预。

## 二、新插件 → 插件市场（自动上架）

- 上传走市场 API（`POST /api/plugins`，zip 包）
- 默认进入 **pending 待审核**，管理员审核通过后对全部用户可见
- 审核流程与下载统计、评分聚合自动生效（见 [插件市场](market.md)）

## 三、插件市场 → 用户大模型检索调用（market_search）

Agent 执行任务时若缺工具，自动调用 `market_search`：

1. **语义检索**：`GET /api/search_semantic?q=需求描述`，用
   [sentence-transformers](https://github.com/UKPLab/sentence-transformers)
   多语言向量模型对插件描述排序（中文友好）
2. **自动降级**：模型未下载时用词级匹配 + 相似度排序；市场无结果时检索本地已装插件
3. **自动安装**：命中后 `PluginManager.install_plugin` 一键安装，**新工具立即注册**
4. **继续任务**：返回插件清单，Agent 直接用新工具完成用户请求

```
用户："帮我生成一个做X的插件"  →  plugingenerator → 安装+上架
用户："有没有做X的插件？"      →  marketsearch    → 检索+安装+调用
```

## 开源组件

| 组件 | 作用 |
|---|---|
| [llm_adapter](https://github.com/ollama/ollama) 等 | 用户自己的大模型（Ollama/OpenAI/DeepSeek/Claude） |
| [sentence-transformers](https://github.com/UKPLab/sentence-transformers) | 市场语义检索向量模型 |
| [bandit](https://github.com/PyCQA/bandit) / pyflakes | 生成代码自动安全审计 |
| [difflib](https://docs.python.org/3/library/difflib.html) | 降级模糊匹配 |

## 使用示例

```bash
# 启动市场服务（本地默认 8765；令牌必填，未配置会拒绝启动）
python market/server.py --port 8765 --token <你的管理令牌>

# 启动应用
python main.py
```

然后在地址栏输入：

- "生成一个统计文本字数的插件"（不发布）
- "生成一个把网页转 PDF 的插件并上传到插件市场"（发布，进审核）
- "帮我找一个能下载视频的插件装上"（检索+安装）

管理员可在官方后台「🛡️ AutoOps」或市场 API 审核新插件：
`POST /api/plugins/{id}/review {"status": "approved"}`。

