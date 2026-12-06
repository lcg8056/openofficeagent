# 💰 省成本架构（Cost Guard）— Open Office Agent 的护城河

## 为什么省成本是护城河

用户对 token 消耗高度敏感。**同样的功能，谁便宜用户用谁**。
Open Office Agent 通过"本地优先 + 缓存 + 裁剪"把云端 token 消耗降到最低，
实现：**0 基础小白用 Agent 自动化工作，还便宜** → 用户规模 → 护城河。

## ⚠️ 现状核对（2026-12-01，以代码为准）

早期文档把多项规划中能力写成了"已实现"。核实后的真实状态如下，验收请以此表为准：

| 文档曾写 | 代码真实状态 |
|---|---|
| 语义缓存（chromadb）命中即 0 token | **未接入决策链路**。`gateway/llm_gateway.py` 的缓存默认关闭（`cache_enabled: false`），且是整条消息精确匹配、不是语义相似。关闭是刻意的——浏览器决策依赖实时 DOM，开缓存会拿旧快照误操作 |
| local/cloud 路由已生效 | **此前长期空转**。判据实际拿到的是页面 JSON 片段而非用户任务，18/18 次全判 cloud，`cost_stats.json` 显示 `local_calls=0`。2026-12-01 提示词分层后用户目标移到 user 消息开头，路由才首次拿到真正任务文本 |
| 快照裁剪 + 历史只留 3 步 | **2026-12-01 才真正实现**（`run_headless._compact_snapshot` / `_history_context`）；此前只有源码级固定切片，无动态裁剪。现在是"早期成功压成计数 + 近期 3 步明细 + 失败永不丢"，不是简单丢掉旧历史 |
| `core/cost_guard.py` 实现裁剪 | 不存在。该文件只有统计/路由/缓存三组方法，无任何 trim/crop 函数 |
| `core/agent_engine.py::_think` 集成裁剪 | 不存在。GUI 侧 `_think` 直接 `json.dumps(snapshot, indent=2)`，反而增大体积 |
| 用便宜模型替换 deepseek-chat 更省 | **实测反例**：`deepseek-flash` 内置 thinking，同样输出一个动作 JSON 花 281 输出 token；`deepseek-chat` 仅 9 且 chat 接口兼容正常。换过去输出成本涨约 30 倍 |

**实测成本结构（2026-11-30 真实任务日志 `data/gateway.db::usage_log`）**：
一次 5 步任务 8,686 token，prompt 8,525、completion 161——输入占 **98.1%**，输出仅 1.9%。
所以省钱主战场是**减少重复输入**（同一份 5,763 字符系统提示每步重发、历史全量回传），
不是换便宜模型，也不是精调路由精度。

## 三大策略（目标架构；落地状态见上表）

```
用户任务
   │
   ▼ ① 语义缓存命中？ ── 是 → 直接返回（0 token）✅
   │
   ▼ ② 任务简单？（点击/填写/滚动/等待…）
   │     是 → 本地 Ollama 小模型（免费）✅
   │     否 → 云端大模型（deepseek/openai/claude）
   │
   ▼ ③ 上下文裁剪：快照只发必要部分 + 历史只留 3 步
   ▼ ④ 回复存入缓存，下次相似任务命中
```

## ④ 硬件检测 → 智能推荐本地模型（新增）

**默认只下载 1.5b 是"最低门槛"而不是"最优选择"**。现在大多数电脑性能很好，
安装时自动检测配置并推荐更大的模型——更大模型效果更好 → 云端兜底更少 → 更省成本。

### 内存/磁盘双约束推荐

| 内存 | 推荐模型 | 下载 | 说明 |
|---|---|---|---|
| ≥32GB 或 显存≥12G | qwen2.5:**14b** | 9GB | 高配 |
| ≥16GB 或 显存≥8G | qwen2.5:**7b** | 4.7GB | 主流 |
| ≥8GB 或 显存≥4G | qwen2.5:**3b** | 1.9GB | 入门 |
| <8GB 且显存<4G | qwen2.5:**1.5b** | 1GB | 低端兜底 |

- **双约束**：内存/显存决定"候选档位"，磁盘剩余（模型×1.5）是第二道硬约束，
  两者取更保守的档——内存 32G 但磁盘只剩 5G → 降级 3b
- 检测项：CPU / 内存 / 显存（torch 优先，nvidia-smi 兜底）/ 磁盘
- 用户可在 config.json `hardware.recommended_model` 覆盖

### 国内镜像下载（魔搭 ModelScope）

Ollama 官方源（huggingface）国内极慢，**用户卡在模型下载 = 流失**。
installer 自动降级方案：官方 `ollama pull` 失败/超时 → 从 **ModelScope 魔搭**
（阿里云 CDN）下载 GGUF → `ollama create` 本地导入，国内秒装：

```
官方源 ollama pull（快则用）
   ↓ 失败/慢
魔搭 modelscope.cn 下载 GGUF（阿里云 CDN，国内快 10 倍+）
   ↓
ollama create <model> -f Modelfile（本地导入，无需 registry）
```

覆盖 qwen2.5:1.5b/3b/7b/14b 四个档位的官方 GGUF 仓库直链。

### ① 语义缓存（chromadb + sentence-transformers）
- 请求摘要 → 向量 → chromadb（cosine 相似度）
- 完全重复或**语义相近**（>0.88）的请求直接命中缓存，不调 LLM
- 无嵌入模型时自动降级哈希特征（缓存仍可用，精确匹配）
- 命中率/节省 token 实时统计

### ② 分层路由（本地小模型兜底）
- **简单任务**（点击/填写/滚动/等待/读取/导航/切换标签）→ 本地 Ollama（免费）
- **复杂任务**（搜索/分析/总结/生成/拆解/工作流）→ 云端大模型
- 无本地模型时自动降级云端（不会误判）

### ③ 上下文裁剪（2026-12-01 已落地，CLI 主链路）
- 页面快照：`run_headless._compact_snapshot` 按决策价值裁剪——正文 → dom → interactive 逐级裁，
  `last_extract`（任务结果）、`snapshot_error`、`vision_hint` 永不裁；普通页约 800 字符**不触发**，
  超 8,000 字符才启用，省略量如实写入 `_trimmed` 并打印
- 历史：`run_headless._history_context` 保留最近 3 步完整 params（截到 180 字符），
  更早成功步骤压成 `action×次数` 摘要；**任何失败步骤无论多早都完整保留**——
  旧版"只留 3 步"会把早期失败一起丢掉，导致 LLM 在失败基础上谎报成功
- 提示词分层：`system` 只放逐字不变的动作说明（吃 DeepSeek 自动前缀缓存，命中价约 1/50），
  用户目标/记忆/快照/历史全在 `user` 侧，按稳定性从前往后排列
- 注意：GUI 链路（`ui/agent_worker.py`）尚未同步此改造，是后续工作项

## 成本报告（用户可见）

```json
{
  "total_calls": 4,
  "cache_hits": 2,
  "cache_hit_rate": 50.0,
  "local_calls": 0,
  "cloud_calls": 0,
  "tokens_saved_est": 400,
  "local_ratio": 0.0
}
```

Agent 可调用 `cost_guard` 工具查询，用户随时看到"帮你省了多少钱"。

## 开源组件

| 组件 | 用途 | 成本 |
|---|---|---|
| [Ollama](https://github.com/ollama/ollama) | 本地小模型（qwen2.5:1.5b） | 免费 |
| [chromadb](https://github.com/chroma-core/chroma) | 语义缓存向量库 | 本地 |
| [sentence-transformers](https://github.com/UKPLab/sentence-transformers) | 语义嵌入 | 本地 |
| DeepSeek 等云端 | 复杂任务大模型 | 按量（已最小化） |

## 与开源工作流框架的关系

调研结论（LangGraph/CrewAI/Dify/AutoGen 对比）：
- **不引入重型编排框架**（LangGraph/CrewAI）——它们与我们的插件架构冲突，且编排本身消耗 token
- **吸收 Dify 的成本优化思路**（模型路由/缓存/上下文管理）组装进自研 Cost Guard
- 开源工作流的价值已通过 **Task Blueprint 协议** 实现（六要素工作单，声明式执行，省 token 因为不用每步让 LLM 重新想）

## 实测验证

- `private-state/verify_input_slim.py`（2026-12-01，22/22 PASS）：
  历史窗口化（失败永不丢/早期压计数/params 截断）、快照裁剪（小页不动/大页到阈值、
  `last_extract` 完整/裁剪量如实标注）、提示词分层（system 跨步逐字不变、
  用户目标在 user 开头/记忆不进 system）
- 主链路回归：`tools/smoke/regression.py` 7 场景门禁（见当次执行记录）
- 早期"语义缓存 20/20"指 CostGuard 纯函数单测，**不代表已接入决策链路**；
  当前生产链路缓存默认关闭，勿据此宣称已省 cache token

## 实现位置

- `core/hardware.py` — 配置检测（CPU/内存/显存/磁盘）+ 双约束推荐
- `installer/setup_environment.py` — 一键安装：按配置推荐模型 + 魔搭国内镜像下载
- `ui/setup_wizard.py` — 首次向导显示检测结果与推荐模型
- `main.py` — 无用户配置时按硬件推荐默认模型；旧 1.5b 自动升级提示
- `core/cost_guard.py` — CostGuard 引擎（统计/路由/缓存 API；**不含裁剪**，裁剪在 run_headless）
- `plugins/tools/cost_guard/` — Agent 接口（stats/route/clear/cache_info）
- `run_headless.py` — `_history_context` / `_compact_snapshot` / 主循环提示词分层（2026-12-01 实际裁剪实现）
- `core/agent_engine.py` — GUI `_think`，**未集成**裁剪（后续工作项）

## 下一步优化方向

- 云端 Provider 单价/模型路由（deepseek 便宜 → 优先，claude 贵 → 兜底）
- 按用户会员等级配额（免费用户强制本地+缓存）
- 工作单模板复用（已实现，天然省 token——相同流程不再让 LLM 重新拆解）
