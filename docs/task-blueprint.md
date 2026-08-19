# 📋 用户↔Agent 标准工作流协议（Task Blueprint）

## 为什么需要协议

用户随口一句话，Agent 自由发挥 → 结果不可控、不可回溯、不可复用。
就像软件工程需要 PRD→设计→开发→验收，用户和 Agent 之间需要**共同的工作协议**，
让用户知道怎么描述工作、Agent 知道按什么流程执行。

## 工作单六要素

| 要素 | 对应软件工程 | 说明 |
|---|---|---|
| 🎯 **objective** 目标 | 需求 | 一句话：要达成什么 |
| 📥 **inputs** 输入 | 资源盘点 | 可用资源：网页标签/文件/剪贴板/凭据（Agent 拆解依据） |
| 🪜 **steps** 步骤 | 设计 | 任务拆解序列：每步含 action/params/依赖/条件 |
| ⚙️ **logic** 逻辑 | 执行规则 | 超时/重试/失败处理/权限边界 |
| ✅ **acceptance** 验收 | 测试 | Definition of Done：什么算完成 + 产物 |
| 📄 **report** 汇报 | 交付 | 完成后如何汇报 |

## 用户使用流程

```
用户："A 页生成完把结果搬到 B 页提交，B 处理完登记到 C 页"
   │
   ▼ ① Agent 调用 workflow create → 解析出六要素工作单
   ▼ ② 工作单文本展示给用户确认（可修改）
   ▼ ③ 用户同意 → workflow run confirm=true 按单执行
   ▼ ④ 每步调用对应工具（fill/click/watch/tabs/read…），依赖顺序执行
   ▼ ⑤ 按 acceptance 验收 → 按 report 汇报
   ▼ ⑥ 好用 → save 存模板，下次 load 一键复用
```

## 工具

`workflow_tool`（插件）：
- `create description="用户原话"` — 用 LLM 解析为六要素工作单
- `show` — 展示工作单文本（确认）
- `run confirm=true` — 按单执行（未确认会拦截）
- `save name=xxx` / `list` / `load name=xxx` — 模板管理（`~/.openofficeagent/workflows/`）
- `validate` — 校验完整性（objective/steps/acceptance 必填，依赖检查）

## 关键设计

1. **执行前确认**：`run` 默认拦截，必须 `confirm=true`——信任机制，防止跑偏
2. **条件等待自动执行**：步骤的 `if` 条件（如"A页出现生成完成"）会自动调用
   `watch` 工具真实等待，而非跳过
3. **依赖链**：`depends_on` 保证前序步骤完成才执行下一步
4. **失败策略**：`logic.on_error` 支持 ask/skip/abort；`retries` 自动重试
5. **可复用**：工作单存为 JSON 模板，形成用户的"个人自动化流程库"

## 与跨网页流水线的关系

`workflow_tool` 是**协议层**（描述怎么做），`tabs_tool`/`watch_tool` 是**能力层**
（多页穿梭 + 页面监听）。协议层编排能力层，即可自动化任意跨网页搬运任务。

## 实现位置

- `core/workflow.py` — 工作单数据模型（六要素）+ 校验 + 模板持久化
- `plugins/tools/workflow_tool/` — 协议工具插件（create/show/run/save/list/load/validate）
- Agent 系统提示词内置"标准工作流协议"规则（复杂任务必用）
