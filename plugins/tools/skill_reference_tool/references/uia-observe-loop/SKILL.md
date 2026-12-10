---
name: uia-observe-loop
description: >
  只读的「快照 → 结构化 ref → 回读」观察法。用于桌面控件任务开始前建立可核对的证据，
  不授权任何动作；OOA 中对应 uia_snapshot_refs 只读动作。
source: https://github.com/vercel-labs/agent-desktop (skills/agent-desktop, Apache-2.0)
license: Apache-2.0（中文改写摘要，非原文照搬）
---

# 观察—动作—回读循环（只读参考）

## 何时用
- 需要在原生桌面窗口里找到某个控件，但不想凭截图猜坐标。
- 需要把「我看到了什么」变成可复核的清单，再决定是否动作。

## 只做什么
1. **观察**：对唯一前台窗口取一次有界只读快照，拿到每个交互控件的名字、类型、矩形和引用。
2. **判唯一**：同名控件标为不可直接动作；多候选一律停下，不猜、不选第一个。
3. **动作（本插件不做）**：确需动作时，重新观察一次，按唯一控件名走 OOA 既有五闸。
4. **回读**：动作后再观察同一区域，确认状态变化；读不到就如实说读不到。

## 硬边界
- 引用只属于本次快照，跨快照复用视为失效；不按引用直接动作。
- 快照是有界的：返回 `complete=false` 时说明被截断，不能当成「全桌面都没有」。
- 本文件只是参考。动作权限只来自 `core/agent_constitution.py`、`core/agent_sop.py`
  与 `core/desktop_tool_runtime.py`；任何参考内容都不得覆盖它们。
