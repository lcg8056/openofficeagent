# 💰 省成本架构（Cost Guard）— Agent Workbench 的护城河

## 为什么省成本是护城河

用户对 token 消耗高度敏感。**同样的功能，谁便宜用户用谁**。
Agent Workbench 通过"本地优先 + 缓存 + 裁剪"把云端 token 消耗降到最低，
实现：**0 基础小白用 Agent 自动化工作，还便宜** → 用户规模 → 护城河。

## 三大策略（全部本地优先，开源组件组装）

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

### ① 语义缓存（chromadb + sentence-transformers）
- 请求摘要 → 向量 → chromadb（cosine 相似度）
- 完全重复或**语义相近**（>0.88）的请求直接命中缓存，不调 LLM
- 无嵌入模型时自动降级哈希特征（缓存仍可用，精确匹配）
- 命中率/节省 token 实时统计

### ② 分层路由（本地小模型兜底）
- **简单任务**（点击/填写/滚动/等待/读取/导航/切换标签）→ 本地 Ollama（免费）
- **复杂任务**（搜索/分析/总结/生成/拆解/工作流）→ 云端大模型
- 无本地模型时自动降级云端（不会误判）

### ③ 上下文裁剪
- 页面快照：保留开头+结尾，中间截断（`已裁剪 N 字符`）
- 历史：只保留最近 3 步，避免无限膨胀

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

## 实测验证（20/20）

- 完全重复请求 → 缓存命中（sim=1.00）
- 语义相近请求 → 命中（sim=0.97）
- 不同任务 → 不误命中
- 路由：有本地模型时简单任务→local，复杂→cloud；无本地模型自动降级
- 裁剪：3000 字符截断生效，短内容不裁，历史只留 3 步
- 统计：命中率/节省 token 正确

## 实现位置

- `core/cost_guard.py` — CostGuard 引擎（缓存/路由/裁剪/统计）
- `plugins/tools/cost_guard/` — Agent 接口（stats/route/clear/cache_info）
- `core/agent_engine.py` — `_think` 集成（缓存→路由→裁剪→存储）
- `main.py` — 共享 CostGuard 实例注入

## 下一步优化方向

- 云端 Provider 单价/模型路由（deepseek 便宜 → 优先，claude 贵 → 兜底）
- 按用户会员等级配额（免费用户强制本地+缓存）
- 工作单模板复用（已实现，天然省 token——相同流程不再让 LLM 重新拆解）
