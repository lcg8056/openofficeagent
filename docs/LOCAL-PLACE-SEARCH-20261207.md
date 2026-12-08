# 本地生活商家检索 · 真人浏览路径（2026-12-07）

用户场景："给我找到重庆市永川区人民广场附近的修车店"
→ Agent 打开高德地图 → 搜索框输入地点+关键词 → 逐条读可见商家卡片 → 列表展示（店名/电话/地址）。

## 设计口径（就是真人操作浏览器）

1. 打开高德网页 `https://www.amap.com/`（用户自己也能在地址栏打开）。
2. 搜索框输入"重庆市永川区人民广场 修车店"——地点 + 关键词，真人怎么输就怎么输。
3. 页面可见范围内出现约 10 公里商家卡片（店名、电话、地址）。
4. Agent **逐条**读取可见卡片，整理成列表展示。

不调接口、不内置 key、不伪造 UA/IP/指纹、不绕验证码风控；
不批量、不快节奏、不自动拨号/发消息。商家电话是店面前台公开联系方式，
只在本次结果展示，不落盘、不进 prompt 日志。读不到就如实报"未读到"，不编造。

## 代码落点

| 文件 | 作用 |
|---|---|
| `core/map_places.py` | 搜索词拼接、高德选择器提示、逐条读卡片 JS、可见文本结构化（名称/电话/地址） |
| `core/site_profiles.py` | amap.com `local_search` profile（搜索框/卡片选择器提示、懒加载） |
| `core/web_agent_capabilities.py` | `read_place_cards` 能力（只读、无需确认） |
| `core/platform_task_templates.py` | `local_place_search` 任务模板（6 步） |
| `plugins/tools/browser_kit/main.py` | `place_cards` action（逐条读可见商家卡片） |

## 执行链

```
用户一句意图
  → cross_agent_dispatch.build_plan()
  → 模板 local_place_search：
      1 navigate       打开高德
      2 observe_page   看页面结构（定位搜索框）
      3 fill_field     输入"地点 + 关键词"
      4 wait_ready     等结果卡片
      5 read_place_cards  逐条读可见卡片（店名/电话/地址）
      6 verify_receipt 只读核验
  → browser_kit.place_cards → map_places.extract_card_js / normalize_cards
  → 对话里展示列表
```

## 两种输入路径（都支持）

- **搜索框输入（默认）**：`map_places.build_query("重庆市永川区人民广场", "修车店")` → 得到那句话，交给 fill。
- **直接打开搜索页**：`build_search_url()` 生成 `https://www.amap.com/search?query=...`，可复制给真人。

## 读卡片为什么不用改 page_adapter

`browser_kit._a_place_cards` 直接用 `page.evaluate(map_places.extract_card_js(...))`
读可见文本，再 `normalize_cards` 结构化——走既有 `execute_js/evaluate` 通用能力，
不需要新增 adapter 操作。选择器找不到时，JS 退回"可见、含电话、长度合理"的块，
避免整页 body 一把抓；仍读不到就如实报。

## 验证

```bash
.venv/Scripts/python -m py_compile core/map_places.py core/site_profiles.py \
  core/platform_task_templates.py core/web_agent_capabilities.py plugins/tools/browser_kit/main.py

.venv/Scripts/python - <<'PY'
import sys; sys.path.insert(0,'.')
from core import cross_agent_dispatch as d, map_places
p = d.build_plan("给我找到重庆永川人民广场附近的修车店", url="https://www.amap.com/")
print(p['template']['id'], [s['capability'] for s in p['steps']])
print(map_places.build_query("重庆市永川区人民广场","修车店"))
r = map_places.normalize_cards(["永川张记汽修 | 023-12345678 | 人民广场旁"])
print(r['count'], r['places'][0]['name'], r['places'][0]['phone'])
PY
```

已验证：模板命中 local_place_search、6 步计划含 read_place_cards、
place_cards handler 与 schema 就位、搜索词拼接与可见文本结构化正确。

## 边界 / 待真机确认

- 高德页面选择器会随版本变化；`CARD_SELECTOR_HINTS` 是提示不是契约，
  实际以"可见 + 含电话"的兜底策略为准。真机打开一次确认读到的卡片数合理。
- 未做真人节奏逐条点击/滚动视口的真机回归；当前是读"可见范围内"卡片，
  不自动滚动翻页（符合"不批量、不快节奏"）。
- 用户要"先定位再搜附近"也可以：打开高德后走定位（需权限人工闸门），
  再在搜索框输入"修车店"；本模板默认走"地址+关键词一起输入"这条更稳的路径。
