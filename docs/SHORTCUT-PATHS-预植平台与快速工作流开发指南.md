# 预植平台与快速工作流（Shortcut Paths）开发指南

> 2026-12-12 v2.2 · 面向所有开发者
>
> **核心理念**：智办不是通用浏览器自动化框架——我们预植主流平台 + 预置高频场景工作流，让 Agent 走**固定快路径**而不是每次从零推导。快路径比通用路径快 5~10 倍，成功率高 3~5 倍。用户感知就是"这个软件真的懂我要做什么"。
>
> **本文档是权威规范**：所有新增预植平台 / 快路径工作流必须遵循本文档的三层解耦架构。本文档已吸收 2026-12-12 全部架构事故教训（见§十、§十一）。

---

## 一、设计原则

### 1.1 为什么要预植

| 维度 | 通用路径（从零推导） | 预植快路径 |
|---|---|---|
| **步骤数** | 8~15 步（理解意图→选 URL→猜选择器→试错） | 3~6 步（打开预植页→填空→读结果） |
| **稳定性** | 选择器漂移、SPA 懒加载、登录墙随机触发 | URL 固定、选择器有 hint + fallback、站已预热 |
| **速度** | 30~90 秒 | 5~15 秒 |
| **成本** | 每步都要 LLM 决策（贵） | 计划层完全本地规则（便宜） |
| **用户体验** | "等半天不知道在干嘛" | "秒出结果，看得见每一步" |

### 1.2 三种快路径

| 类型 | 触发方式 | 示例 |
|---|---|---|
| **搜索 URL 构造** | 把用户自然语言参数拼进标准搜索 URL（预植核心） | 抖音"荣昌铺盖面" → `douyin.com/search/荣昌铺盖面` |
| **URL 预植（硬编码）** | 固定 URL，不走意图理解 | 抖音个人中心 → `douyin.com/user/{uid}` |
| **步骤模板** | 固定 3~6 步，每步的 capability 都写死 | "抖音搜索" → observe→fill_field→wait→video_cards |

### 1.3 核心区分：模板 ≠ 平台

| 层面 | 职责 | 变化频率 |
|---|---|---|
| **动作模板** | "搜索类"、"翻看类"、"路线规划类" | 低——新增一个抖音搜索 ≈ 加一个 B站搜索，动作模式一样 |
| **平台 URL / 选择器** | 每个平台的具体 URL 构造函数 + 选择器字典 | 高——平台改搜索页 / 改 DOM 结构就变 |

**架构规则：模板不知道平台 URL、不知道选择器。URL 和选择器走 `core/platform_urls.py` 真源。**

---

## 二、三层解耦架构

### 2.1 整体链路

```
用户说："去抖音搜索荣昌铺盖面，把第一个视频的播放量告诉我"
  │
  ├─ Layer 1: 意图抽取（platform_urls.extract_search_params）
  │   → {platform="douyin", kind="search", keyword="荣昌铺盖面", post_action="播放量"}
  │
  ├─ Layer 2: 模板匹配（platform_task_templates）
  │   → 命中 douyin_search 动作模式：observe → fill_field → wait → video_cards → verify
  │
  ├─ Layer 3: 参数注入（cross_agent_dispatch.build_plan）
  │   → platform_urls.build_search_url("douyin", "荣昌铺盖面") = ... 直接搜好的 URL
  │   → platform_urls.platform_selectors("douyin") = {...} 选择器字典
  │   → 注入 plan["platform_context"]
  │
  ├─ 路由链（main_window._on_unified_submit）
  │   → 7 层判据 → target="browser" → 自动切浏览器代理窗口
  │
  └─ 浏览器代理执行
      → navigate(platform_context.url)  ← 直接打开搜好的搜索页！
      → （如果 URL 已经是搜索结果页，fill_field 自动 skip）
      → video_cards 读第一个视频的播放量
```

### 2.2 三层真源文件

| 层 | 文件 | 职责 |
|---|---|---|
| **URL / 选择器 / 意图抽取真源** | `core/platform_urls.py` | 每个平台注册 URL builder + 选择器字典 + 关键词列表；`extract_search_params()` 从自然语言里抽 {platform, keyword, kind, post_action} |
| **动作模板真源** | `core/platform_task_templates.py` | 每种"动作模式"（搜索 / 翻看 / 路线 / 商品 / 商家）的固定步骤数组；**不耦合任何具体平台** |
| **计划生成 + 参数注入** | `core/cross_agent_dispatch.py` | 模板匹配 → platform_urls 抽参数 → 构造 URL → 注入 plan["platform_context"] |

### 2.3 platform_context 字段规范

build_plan 返回的 plan 里 `platform_context` 字段长这样：

```json
{
  "platform_context": {
    "platform":    "douyin",
    "kind":        "search",
    "keyword":     "荣昌铺盖面",
    "post_action": "播放量",
    "url":         "https://www.douyin.com/search/%E8%8D%A3%E6%98%8C%E9%93%BA%E7%9B%96%E9%9D%A2",
    "selectors": {
      "search_input":    "input[placeholder*='搜索'], input.search, #searchinput",
      "video_card":      "[data-e2e='video-card'], .search-result-item",
      "video_title":     "[data-e2e='video-title'], h3, .title",
      "video_playcount": "[data-e2e='play-count'], .play-count, [class*='play']"
    }
  }
}
```

**执行层和 Agent 必须读 `plan["platform_context"]` 字段，不要自己猜 URL、不要自己找选择器。**

### 2.4 为什么三层解耦（而不是每个平台写一个模板）

| 对比项 | 每个平台写一个模板 | 三层解耦 |
|---|---|---|
| 新增"B站搜索" | 复制 douyin_search 改 80% 内容 | platform_urls 注册 B站 URL builder + 选择器；模板直接复用 douyin_search 动作模式 |
| 平台改搜索页 URL | 改 10 个模板里的 url_builder | 改 platform_urls 里一个函数 |
| 选择器漂移 | 每个模板里找 selector 硬编码 | 改 platform_urls 里的 selectors dict |
| intent 正则互相冲突 | 每个平台各写一条正则，越写越长 | 动作模板不知道平台；平台关键词在 platform_urls 里 |

---

## 三、预植平台注册表（platform_urls.py）

### 3.1 已登记平台

| 平台 | platform_id | 首页 | 搜索 URL | 需要 WebView2 |
|---|---|---|---|---|
| 抖音 | `douyin` | douyin.com | douyin.com/search/... | ✅ |
| 快手 | `kuaishou` | kuaishou.com | kuaishou.com/search/video | ✅ |
| B站 | `bilibili` | bilibili.com | search.bilibili.com/all | ✅ |
| YouTube | `youtube` | youtube.com | youtube.com/results | ✅ |
| 高德 | `amap` | amap.com | amap.com/search | ❌ |
| 百度 | `baidu` | baidu.com | baidu.com/s | ❌ |
| 淘宝 | `taobao` | taobao.com | s.taobao.com/search | ❌ |
| 京东 | `jd` | jd.com | search.jd.com/Search | ❌ |

### 3.2 每个平台注册的三件事

```python
# core/platform_urls.py

# 1. 选择器字典
PLATFORM_SELECTORS["douyin"] = {
    "search_input":     "input[placeholder*='搜索'], input.search, #searchinput",
    "video_card":       "[data-e2e='video-card'], .search-result-item",
    "video_title":      "[data-e2e='video-title'], h3, .title",
    "video_playcount":  "[data-e2e='play-count'], .play-count, [class*='play']",
    "author":           "[data-e2e='author'], .author, .user-name",
    "gate_signals":     "登录|验证码|滑块|安全验证",
}

# 2. URL builder 函数
def _douyin_search(kw: str) -> str:
    return f"https://www.douyin.com/search/{urllib.parse.quote(kw)}"

# 3. 平台关键词（含领域关键词——让"找花店"也能识别到高德）
_PLATFORM_KEYWORDS["amap"] = [
    "高德", "amap", "地图", "找店",
    "附近", "周边",           # ← 让"帮我找附近的..."也能识别到高德
    "花店", "餐馆", "餐厅", "酒店", "加油站", "超市",  # ← 本地生活领域词
    "路线", "怎么走", "导航",  # ← 路线规划领域词
]
```

### 3.3 URL builder API

```python
from core.platform_urls import (
    detect_platform,           # "去抖音搜索..." → "douyin"
    build_search_url,          # ("douyin", "荣昌铺盖面") → URL
    build_url,                 # ("douyin", "home") → 首页
    platform_selectors,        # ("douyin") → 选择器字典
    extract_search_params,     # 完整意图抽取
    all_platforms,             # 所有已登记 platform_id
)
```

### 3.4 detect_platform 识别优先级

1. **URL 域名优先**：`search.bilibili.com` → `bilibili`
2. **平台关键词**：指令里出现"抖音" → `douyin`
3. **领域关键词兜底**：指令里出现"附近"/"花店"/"路线" → `amap`

---

## 四、动作模板规范（platform_task_templates.py）

### 4.1 现有动作模式

| 模板 ID | 动作模式 | 典型平台 | 步骤数 |
|---|---|---|---|
| `douyin_search` | 搜索视频 → 读结果 | douyin / kuaishou / bilibili / youtube | 5 |
| `douyin_feed_review` | 翻看个人作品 / 个人中心 | douyin | 6 |
| `local_place_search` | 搜周边商家 → 读电话/地址 | amap | 6 |
| `video_media_check` | 视频能否播放 | 通用 | 3 |
| `news_article_extract` | 搜新闻 → 读正文 | baidu / toutiao | 3~5 |
| `generic_browser_task` | 兜底通用浏览器 | 通用 | 灵活 |

### 4.2 模板结构

```python
_TEMPLATES["douyin_search"] = {
    "label": "视频平台关键词搜索+读结果视频",
    "domains": (),        # 🔴 空 tuple：不耦合任何具体域名！
    "surface": "consumer",
    # 🔴 intent 规则：见§4.3——双向匹配"搜索动词"和"平台词"
    "intent": re.compile(
        r"(?:(?:抖音|快手|B站|b站|bilibili|视频).*?(?:搜索|搜|查找|查一下|找))"
        r"|(?:(?:搜索|搜|查找|查一下|找).*?(?:抖音|快手|B站|b站|bilibili|视频))"
    ),
    "steps": [
        _s("observe_page"),
        # 🔴 fill_field 的 selector 走 platform_urls.platform_selectors(platform).search_input
        # 执行层会自动注入——模板里不写平台具体选择器
        _s("fill_field", label="搜索框", text_from="user_intent"),
        _s("wait_ready"),
        _s("video_cards", fields=["标题", "作者", "播放量", "点赞"]),
        _s("verify_receipt"),
    ],
    # 🔴 URL 不硬编码：执行层读 plan["platform_context"]["url"]
    "note": "执行层优先 navigate(platform_context.url) 直接打开搜索结果页。"
            "如果 navigate 已经是搜索页了，fill_field 自动 skip。",
}
```

### 4.3 模板 intent 匹配规则（铁律）

| 规则 | 说明 | 反面例子（事故） |
|---|---|---|
| **❌ 禁止 intent 里写独立平台关键词** | 禁止写 `抖音\|快手\|B站` 这种单独的平台词 | 2026-12-12 事故：`video_media_check intent=视频\|播放\|抖音\|B站\|快手` → 任何含平台词的指令都被 video_media_check 抢占，导致"在快手搜..."命中错误模板 |
| **✅ intent 只匹配"动作词 + 平台词组合"** | 必须同时出现动作词和平台词，且支持双向顺序 | douyin_search intent = `(平台.*动词) \| (动词.*平台)` — 覆盖"在快手搜..."和"搜 抖音 ..."两种语序 |
| **✅ 纯动作模板不带平台词** | video_media_check intent 只写 `视频.*能.*看/播放` — 不写任何平台词 | 这样"这个视频能不能播"命中 video_media_check，"在快手搜..."命中 douyin_search，互不干扰 |
| **✅ 浏览类模板加触发场景词** | douyin_feed_review intent 加 `个人中心\|我的.*作品\|我的.*视频` — 让"打开抖音进入我的个人中心"能命中 | 个人中心是浏览场景，不是搜索场景 |
| **✅ 动作模板不耦合平台** | `domains=()` 空 tuple；选择器、URL 全走 platform_urls | 新增"B站搜索"直接复用 douyin_search 动作模式 |

### 4.4 模板匹配优先级

匹配按 `_TEMPLATES` 注册顺序，**先注册的先匹配**。因此：

```
douyin_search   ← 先注册：搜索动作优先（"在快手搜..." → 命中这里）
douyin_feed_review  ← 后注册：浏览动作次之
video_media_check    ← 最后注册：兜底视频能否播放
```

**规则**：更具体的 intent（需要动作词+平台词组合）先注册；更宽泛的 intent（纯动作词）后注册。

---

## 五、开发方法：新增一条快路径的完整流程

### 5.1 典型例子：高德"搜周边花店 → 打电话"快路径

**用户指令**："帮我找荣昌区海德皓月附近的花店电话"

#### Step 1：platform_urls 注册三件事

```python
# 如果 amap 已登记，只需确保领域关键词覆盖到"花店"
_PLATFORM_KEYWORDS["amap"] = ["高德", "amap", "地图", "找店",
    "附近", "周边",                           # 场所定位
    "花店", "餐馆", "餐厅", "酒店", "加油站", "超市",  # 商家类型
    "路线", "怎么走", "导航",                   # 路线规划
]

# 如果是新平台，还要加选择器和 URL builder
PLATFORM_SELECTORS["new_platform"] = { "search_input": "...", ... }
def _new_platform_search(kw): return f"https://...?q={urllib.parse.quote(kw)}"
```

#### Step 2：确认动作模板存在

"搜周边商家" → `local_place_search` 动作模板已存在 ✅。

#### Step 3：真机验证 extract_search_params

```bash
.venv/Scripts/python - <<'PY'
from core import platform_urls as pu
ps = pu.extract_search_params("帮我找荣昌区海德皓月附近的花店电话")
assert ps["platform"] == "amap", f"platform={ps['platform']}"
assert ps["kind"] in ("search", "poi_search"), f"kind={ps['kind']}"
assert ps["keyword"], "keyword empty!"
url = pu.build_search_url(ps["platform"], ps["keyword"])
assert url and "amap.com/search" in url, f"url={url}"
sels = pu.platform_selectors(ps["platform"])
assert "place_phone" in sels, "selector place_phone missing"
print("✅ 全部通过")
PY
```

#### Step 4：真机验证 build_plan

```bash
.venv/Scripts/python - <<'PY'
from core import cross_agent_dispatch as d
plan = d.build_plan("帮我找荣昌区海德皓月附近的花店电话")
tpl = plan["template"]["id"]
pc = plan.get("platform_context")
assert tpl in ("local_place_search", "generic_browser_task"), f"template={tpl}"
assert pc and pc.get("url"), "platform_context.url missing"
assert pc.get("selectors"), "platform_context.selectors missing"
has_navigate = any(s["capability"] == "navigate" for s in plan["steps"])
assert has_navigate, "步骤里没有 navigate（应该直接打开搜索 URL）"
print("✅ 全部通过")
PY
```

#### Step 5（可选）：加模糊指令别名兜底

```python
# core/local_planner.py _SITE_ALIAS
"高德":  "https://www.amap.com/",
"地图":  "https://www.amap.com/",
```

### 5.2 开发 Checklist

```
□ platform_urls 注册三件事：选择器字典 + URL builder + 关键词列表
  □ 关键词覆盖领域词（"附近"/"花店"/"路线" 等——让用户不用先说"高德"也能识别）
  □ SEARCH_VERBS 含单独的"搜"/"找"/"看"（覆盖省略用法如"帮我找"）
  □ POST_MODIFIERS 含动作收尾词（"电话"/"路线"/"价格"——keyword 不包含）
□ detect_platform() 对"指令文本"和"URL 域名"都能识别到
□ build_search_url() / build_url("home") 返回正确的预构造 URL
□ platform_selectors() 返回正确的平台选择器
□ 已有的动作模板能覆盖；如果不能 → 加动作模板（不写平台关键词）
  □ intent 支持双向顺序：(平台.*动词) | (动词.*平台)
  □ 不写独立平台关键词（防误伤）
□ build_plan 返回的 plan["platform_context"] 含 url + selectors + intent 抽取
□ 真机验证：指令命中正确模板；platform_context.url 被执行层 navigate 打开
□ 路由链自动切到 browser 窗口
```

### 5.3 PR 必跑回归（10 条基准指令）

新增或修改模板 / platform_urls 后，**必须**跑这 10 条指令的 build_plan，全部命中预期模板才算 PR 合格：

```bash
.venv/Scripts/python tools/verify_platform_templates.py
```

基准指令 & 预期模板：

| 指令 | 预期模板 |
|---|---|
| 去抖音搜索荣昌铺盖面，把第一个视频的播放量告诉我 | `douyin_search` |
| 帮我找荣昌区海德皓月附近的花店电话 | `local_place_search` |
| 在B站搜最新的AI教程，告诉我前三个视频标题 | `douyin_search` |
| 帮我规划从家到机场的路线 | `generic_browser_task`（后续加 route 模板） |
| 在淘宝找 5000 以内的 iPhone | `generic_browser_task` |
| 打开抖音，进入我的个人中心 | `douyin_feed_review` |
| 看看百度上人工智能的最新进展 | `news_article_extract` |
| 在快手搜今天的热门美食 | `douyin_search` |
| 这个视频能不能正常播放 | `video_media_check` |
| 视频播放不出来怎么办 | `video_media_check` |

---

## 六、已登记快路径清单

### 6.1 抖音全链路（核心竞争力方向）

> 抖音自动化营销是智办的**核心竞争力方向**，全链路预植快路径是最高优先级。
> 每个环节的 URL builder + 选择器字典 + 动作模板 **三层解耦**，新增/调整只需改对应层。

| 阶段 | 环节 | 指令示例 | kind | 动作模板 | platform_context.url |
|---|---|---|---|---|---|
| **内容调研** | 关键词搜索 | "去抖音搜索荣昌铺盖面，看第一个视频播放量" | search | douyin_search | `douyin.com/search/荣昌铺盖面` |
| | 话题/标签页 | "看看抖音上 #荣昌美食 有哪些热门视频" | topic | douyin_topic | `douyin.com/search/challenge/荣昌美食` |
| | 热门榜单 | "抖音今天美食榜 TOP10 是什么" | topic | douyin_topic | 同上 |
| **竞品分析** 🆕 | @指定账号主页 + 作品 + 互动数据 | "@汽车评测老王 看看他的作品和播放数据" | user_profile | **douyin_user_profile** | `douyin.com/user/{handle}` 直接进主页！ |
| | 模糊用户名主页 | "看看 罗永浩 的抖音主页" | user_profile | **douyin_user_profile** | 同上（handle 从指令提取） |
| **数据复盘** | 个人作品列表 | "打开抖音，进入我的个人中心" | feed_review | douyin_feed_review | `douyin.com/` |
| | 创作数据看板 | "看看抖音创作数据中心的作品表现" | creator_data | douyin_creator_data_patrol | `creator.douyin.com/` |
| **粉丝运营** | 粉丝列表 | "看看我的抖音粉丝都是哪些人" | fans | douyin_fans_list | `douyin.com/` |
| | 私信收件箱 | "看看抖音有没有新的私信" | dm | douyin_dm_inbox | `douyin.com/message` |
| | 视频评论列表 | "打开抖音看看最新的评论列表" | comment | douyin_comment_list | `douyin.com/` |
| **商单变现** | 商单中心 | "看看抖音商单中心有没有新的接单机会" | merchant | douyin_merchant | `creator.douyin.com/` |
| **内容发布** | 发布视频/图文 | "帮我把视频发到抖音上" | publish | douyin_publish | `creator.douyin.com/creator-micro/content/upload` |

### 6.2 竞品账号分析快路径（douyin_user_profile）设计规范 🆕

> 竞品账号分析是抖音自动化营销的高频需求：**给定 @用户名 → 自动进入主页 → 读账号头信息 + 作品列表 + 互动数据**。
> 快路径不走"打开抖音首页 → 搜索 @用户名 → 点进主页"（4 步），而是**直接 navigate 到预构造好的用户主页 URL**（1 步），提速 4×。

#### 6.2.1 完整链路

```
用户说："帮我分析 @雷军 的抖音账号"
  ↓
Layer 1: platform_urls.extract_search_params()
  detect_platform("@雷军...") → "douyin"         ← @xxx 格式优先识别为抖音
  creator_data_keywords = None → 不命中           ← creator_data 在 user_profile 前面判断但不命中
  user_profile_keywords / @符号 → kind="user_profile"
  user_handle 提取（两条路，先 @xxx 再 fallback）：
    1) m = re.search(r"@([A-Za-z0-9_\-\u4e00-\u9fa5]{2,30})", intent) → 命中 → handle="雷军"
    2) 如果没 @ → m2 = re.search(r"(?:看看|分析|研究).{0,8}用户名.{0,8}的.{0,8}(?:抖音)?主页", intent)
       → 强制边界 \s*的\s* 防止把 "的抖音" 当用户名
  ↓
Layer 2: platform_task_templates.match()
  注册顺序（关键！）：douyin_creator_data_patrol → douyin_user_profile → douyin_feed_review
  intent 匹配：
    douyin_creator_data_patrol: "创作数据|数据中心|创作者数据" → 不命中 "分析 @雷军"
    douyin_user_profile: "@[A-Za-z0-9_...]+ | 竞品/账号/主页.*分析 | 看看.*用户名.*的.*主页" → 命中 ✅
  score 相同 → 按注册顺序（sort key=_order[tid]）→ creator_data 先但不命中 → user_profile 被选中
  ↓
Layer 3: cross_agent_dispatch.build_plan()
  URL 注入（关键！）：
    if kind == "user_profile" and user_handle:
      url = build_url("douyin", "user", "雷军")
          = "https://www.douyin.com/user/雷军"    ← 直接进主页！
    platform_context = {
        platform, kind, keyword, user_handle, url,
        selectors: { user_avatar, user_fans_count, user_video_card, user_video_playcount, ... }
    }
  ↓
执行层：
  navigate(platform_context.url)               ← 1 步直达
  extract_content("账号昵称", "简介", "粉丝数", "关注数", "总获赞数")
  video_cards(limit=30, fields=[标题, 发布时间, 播放量, 点赞, 评论])
  verify_receipt → 汇总返回
```

#### 6.2.2 handle 提取铁律（platform_urls.py）

| # | 规则 | 代码位置 | 反面例子 |
|---|---|---|---|
| 1 | **@xxx 优先**：先匹配 `@([A-Za-z0-9_\-\u4e00-\u9fa5]{2,30})` | `extract_search_params` step 4 | 没 @ 符号才走 fallback |
| 2 | **fallback 强制边界**：`\s*的\s*` 分隔用户名和目标词，禁止 `.{0,5}` 贪婪 | 同上 | "看看 罗永浩 的抖音主页" → handle="罗永浩"（正确），不能是 "的抖音" |
| 3 | **排除占位词**：handle 不能是 "的"/"抖音"/"快手"/"B站" | 同上 | 上一轮事故 |
| 4 | **关键词 4 个字符范围**：`[\u4e00-\u9fa5A-Za-z0-9_]{2,20}` | 同上 | 太短（1 字）可能是代词，太长（>20 字）几乎不存在 |

#### 6.2.3 kind 判断优先级（platform_urls.py）

```
creator_data_keywords   → kind="creator_data"    ← 最具体：抖音自己的创作数据中心
@符号 / user_profile_kw → kind="user_profile"    ← 竞品/指定账号（含 @xxx 和 "看看 XX 的主页"）
topic_keywords          → kind="topic"           ← 话题/榜单
merchant_keywords       → kind="merchant"        ← 商单中心
publish_keywords        → kind="publish"         ← 发视频/图文
fans_keywords           → kind="fans"             ← 粉丝列表
dm_keywords             → kind="dm"               ← 私信
comment_keywords        → kind="comment"          ← 评论列表
search                  → kind="search"           ← 通用搜索
feed_review_keywords    → kind="feed_review"     ← 自己的个人中心
route_keywords / poi    → kind="route" / "poi_search"
home                    → kind="home"             ← 打开首页
```

**铁律**：**更具体的 kind 先判断**。`creator_data` 必须在 `user_profile` 前面，因为"创作数据中心的作品表现"里 "作品" 也能触发 `user_profile`，但 `creator_data` 是更精确的意图。

#### 6.2.4 模板 intent 匹配规则（platform_task_templates.py）

| # | 规则 | 原因 | 反面例子 |
|---|---|---|---|
| 1 | **三个分支（OR）**：@xxx | `(?:@[A-Za-z0-9_...]+)` | "@汽车评测老王 看看他的作品" 命中分支 1 |
| 2 | **三个分支（OR）**：平台词 + 动作词 双向 | `(?:竞品|账号|主页).*?(?:分析|看看|查看|研究)` | "竞品账号分析" 命中分支 2 |
| 3 | **三个分支（OR）**：动作 + 用户名 + 的 + 平台 + 目标 | `.{0,8}用户名.{0,8}的.{0,8}(?:抖音)?(?:主页|作品|账号|表现)` | "看看 罗永浩 的抖音主页" 命中分支 3 |
| 4 | **分支 3 结尾去掉 "视频"** | "视频" 太泛，话题指令里"热门视频"也会被误匹配 | 2026-12-12 事故 |
| 5 | **.sort key 用注册索引** | 不能用 tid 字符串字典序（`"feed_review" < "user_profile"`） | 同 score 时 creator_data 先于 user_profile |

#### 6.2.5 template 注册顺序（platform_task_templates.py _TEMPLATES）

```
douyin_search              ← 最常用：搜索动作优先匹配（双向 intent）
douyin_topic               ← 话题/标签/榜单
douyin_creator_data_patrol ← 创作者自己的数据看板（必须在 user_profile 前面！）
douyin_user_profile        ← 竞品/@指定账号主页分析
douyin_feed_review         ← 自己的个人中心/作品浏览
douyin_comment_draft       ← 评论草稿
douyin_fans_list           ← 粉丝列表
douyin_dm_inbox            ← 私信
douyin_comment_list        ← 评论列表
douyin_merchant            ← 商单中心
douyin_publish             ← 发布
video_media_check          ← 兜底视频能否播放
... 其他平台模板
generic_browser_task       ← 最后兜底
```

**注册顺序决定同 score 时谁先匹配**（因为 sort key = `_order[tid]`）。**更具体的 intent 先注册**。

#### 6.2.6 解决过的 5 个坑（事故复盘）

| # | 现象 | 根因 | 修复 |
|---|---|---|---|
| 1 | "@汽车评测老王" 被 douyin_feed_review 抢 | sort key 用 tid 字符串字典序（f<u），feed_review 先排 | sort key 改注册索引；creator_data + user_profile 都移到 feed_review 前面 |
| 2 | "看看 罗永浩 的抖音主页" 匹配不上 | intent 里 `.{0,3}` 太窄 | 改 `.{0,8}` |
| 3 | handle 提取成 "的抖音" | regex `.{0,5}` 贪婪吃了边界 | 用 `\s*的\s*` 强制边界分隔 |
| 4 | creator_data 抢 topic 和 user_profile | intent 含 "作品表现" 太宽 | 收紧为 "创作数据中心"/"数据看板"/"创作者数据" |
| 5 | "热门视频" 触发 user_profile | intent 分支 3 结尾含 "视频" | 去掉 "视频"，用 "表现" 替代 |

---

### 6.3 其他平台

| 优先级 | 指令示例 | 平台 | 动作模板 | platform_context.url |
|---|---|---|---|---|
| **P0** | "帮我找荣昌区海德皓月附近的花店电话" | amap | local_place_search | `amap.com/search?query=...` |
| **P0** | "在B站搜最新的AI教程，告诉我前三个标题" | bilibili | douyin_search | `search.bilibili.com/all?keyword=...` |
| P1 | "淘宝找 5000 以内的 iPhone" | taobao | generic_browser_task | `taobao.com/` (需增强) |
| P1 | "百度上人工智能最新进展总结" | baidu | news_article_extract | `baidu.com/s?wd=...` |
| P1 | "帮我规划从家到机场的路线" | amap | generic_browser_task | 需加 route 模板 + URL builder |
| P2 | 京东商品详情 | jd | generic_browser_task | jd.com (需增强) |
| P2 | 天气预报 | (独立 API) | — | 不走浏览器 |
| P2 | 股市行情 | (独立 API) | — | 不走浏览器 |

---

## 七、GUI 线程安全规范

### 7.1 为什么需要统一安全调度

**2026-12-12 Qt 崩溃事故**（每次相同栈）：

```
故障模块: Qt6Core.dll 6.12.1.0
异常代码: 0xc0000409 (STATUS_STACK_BUFFER_OVERRUN)
偏移量:   0x000000000001cfe8   ← 每次都一样
触发链:   urlChanged → _maybe_divert_page_by_url → _new_tab → navigate
          → 新页 bootstrap 又发 urlChanged → 回到 _maybe_divert_page_by_url
          → 嵌套 QEventLoop → Qt6Core 栈溢出
```

**根因**：在 Qt 信号回调里做 `_new_tab` / `navigate` / `setCurrentIndex` 这类重量级 GUI 操作会触发新的 Qt 信号派发，与当前信号栈交叉形成嵌套 QEventLoop。

### 7.2 safe_gui_action 用法

所有 `.connect` 回调里的 GUI 重量级操作，**统一走 `core/gui_safety.safe_gui_action()`**：

```python
from core.gui_safety import safe_gui_action

# ❌ 错误：直接在信号回调里做 GUI 操作
def _on_page_url_changed(self, page, url):
    self._new_tab(url)  # ← 可能触发新信号派发 → 嵌套 → 崩溃

# ✅ 正确：用 safe_gui_action
def _on_page_url_changed(self, page, url):
    safe_gui_action(self._new_tab, url)

# ✅ 支持 lambda 和参数绑定
safe_gui_action(lambda: self._nav_to("browse"))
safe_gui_action(lambda: self.tab_widget.setCurrentIndex(2))
safe_gui_action(self.close, delay_ms=200)
```

### 7.3 safe_gui_action 的自动决策逻辑

```
safe_gui_action(func, *args)
  │
  ├─ 当前在信号派发栈 / safe_gui_action 嵌套里？
  │    YES → QTimer.singleShot(0, func) 异步调度
  │    NO  → 同步执行（干净事件循环 context）
  │
  ├─ GUI 线程？
  │    YES → 正常执行
  │    NO  → 如果 fallback_to_sync=True 就在当前线程执行；否则抛 RuntimeError
  │
  └─ 异常？
       → 默认打 traceback 到 stderr，不崩溃 GUI 线程
       → 可以传 on_error= 自定义处理
```

### 7.4 "GUI 重量级操作"清单

以下操作在 GUI 线程信号回调里做时，**必须套 safe_gui_action**：

| 操作 | 为什么危险 |
|---|---|
| `_new_tab()` / `navigate()` | 新建 tab + 页面 bootstrap + loadFinished |
| `setCurrentIndex()` / `setCurrentWidget()` | Tab 切换 → 当前页隐藏/新页显示 |
| `show()` / `hide()` / `raise_()` | 窗口显示/隐藏 → 可能触发 showEvent |
| `close()` / `deleteLater()` / `setParent(None)` | 控件销毁 → 子控件 cleanup |
| WebView2Engine / BrowserEngine 的任何 navigate 调用 | 页面加载过程中会发 loadFinished / urlChanged |

### 7.5 已套 safe_gui_action 的 connect 点（main_window.py）

| 行号 | connect | 操作 |
|---|---|---|
| 1413 | `urlChanged → _on_page_url_changed → _maybe_divert_page_by_url → _new_tab` | ✅ |
| 2131 | `scene_requested → _nav_to` | ✅ |
| 2369 | nav_button clicked → `_nav_to` | ✅ |
| 5282 | new_tab_btn clicked → `_new_tab` | ✅ |

**开发铁律**：任何新增 `.connect` 回调里有危险操作，必须套 safe_gui_action。Review 时必须检查。

---

## 八、红线

### 8.1 不做什么

| 红线 | 原因 |
|---|---|
| 不调平台私有 API / 不内置 API key | 合规风险 + key 泄露风险 + 平台随时改接口 |
| 不伪造 UA / 不改指纹 / 不绕验证码风控 | 合规红线 + 封号风险 |
| 不自动批量 / 不快节奏 | 真人节奏才有人值守的意义，批量是爬虫 |
| 快路径不跳过登录闸门 | 抖音个人中心要登录，如实触发登录流程，不自动填凭据 |
| 不编造数据 | 读不到就说没读到，不兜底瞎报 |
| **GUI 信号回调里不直接做重量级操作** | Qt 栈溢出崩溃（见§七） |
| **模板 intent 里不写独立平台关键词** | 会被 video_media_check 这类宽泛模板抢占（见§十） |
| **不自己在执行层构造平台 URL** | URL 统一从 `plan["platform_context"]["url"]` 取 |

### 8.2 合规红线一致

快路径的核心优势是**已知 URL + 已知选择器 + 已知步骤数**——但它仍是**真人操作浏览器**，不是爬虫。所有合规红线（见 `docs/COMPLIANCE-REDLINES.md`）在快路径里**同样适用**。

---

## 九、代码速查表

| 要做什么 | 改哪个文件 |
|---|---|
| 加新平台注册（URL + 选择器 + 关键词） | `core/platform_urls.py` |
| 加新动作模板 | `core/platform_task_templates.py` |
| 改意图抽取 / 关键词 | `core/platform_urls.py` → `extract_search_params()` 内 SEARCH_VERBS / POST_MODIFIERS / _PLATFORM_KEYWORDS |
| 改计划生成 / 参数注入 | `core/cross_agent_dispatch.py` → `build_plan()` 里 `_platform_ctx` 段 |
| GUI 线程安全调度 | 所有 UI 文件 → `core/gui_safety.py.safe_gui_action()` |
| 加模糊指令别名 | `core/local_planner.py` → `_SITE_ALIAS` |
| 路由判据调整 | `ui/main_window.py` → `_on_unified_submit` 7 层判据链 |
| 自动切窗口 | `ui/main_window.py` → submit_intent 成功后切窗口 |
| 预设书签 | `core/site_profiles.py` → `preset_bookmark_lines()` |

---

## 十、架构教训（2026-12-12 两次崩溃 + 两次模板误套）

### 10.1 Qt 崩溃事故

| 现象 | 根因 | 修复 |
|---|---|---|
| 每次相同栈（Qt6Core.dll / 0xc0000409 / 0x1cfe8） | 信号回调里的 GUI 操作触发新信号派发 → 嵌套 QEventLoop | 所有危险 GUI 操作套 `safe_gui_action()` |
| 加了重入守卫还崩 | 守卫只挡了一个点，同类递归在 50+ 个 connect 链路里随时发生 | 统一入口 safe_gui_action，自动判断调度方式 |
| 直接 QTimer.singleShot 异步化 | 手动改每个点容易漏 | safe_gui_action 一处入口，统一处理 |

**开发铁律**：`safe_gui_action()` 是商业化稳定性的基础。Review 时必须检查。

### 10.2 模板误套事故

| 现象 | 根因 | 修复 |
|---|---|---|
| "去抖音搜索荣昌铺盖面..." 被误套 douyin_feed_review（没有 fill_field） | feed_review intent 包含独立的"播放量"关键词；一条指令里同时命中"搜索"和"播放量" | 平台关键词从模板 intent 里移除；动作模板 intent 只匹配动作词 + 平台词组合 |
| "在快手搜今天的热门美食" 被误套 video_media_check | video_media_check intent 写了独立的 `抖音\|快手\|B站` | 从 video_media_check intent 移除所有独立平台关键词，只保留纯动作词"视频能否播放" |
| "打开抖音进入我的个人中心" 没命中任何模板 | douyin_feed_review intent 没覆盖"个人中心" | 加 `个人中心\|我的.*作品\|我的.*视频` 触发浏览场景 |
| 快手和B站搜索命中 douyin_search 但 intent 不匹配 | intent 单向正则 `动词.*平台` 不能匹配"在快手搜..."（平台在前） | 改成双向：`(平台.*动词) \| (动词.*平台)` |

---

## 十一、完整意图抽取铁律

`core/platform_urls.extract_search_params()` 的实现必须遵守以下铁律，否则会导致模板匹配失败：

| 铁律 | 原因 | 反面例子 |
|---|---|---|
| **SEARCH_VERBS 必须含单独动词** | 用户会说"帮我找..."、"我想看..."、"搜一下"——"找"和"搜"是单独出现的 | SEARCH_VERBS 里只有"找一下"没有"找" → "帮我找花店"抽不出 keyword |
| **SEARCH_VERBS 按长度降序排列** | 长动词优先匹配，避免短动词误匹配 | "搜索一下"应该先匹配而不是"搜" |
| **_PLATFORM_KEYWORDS 必须含领域词** | 用户不一定说"高德"，会说"附近"/"花店"/"路线" | _PLATFORM_KEYWORDS["amap"] 只有"高德" → "帮我找花店"识别不到 amap |
| **POST_MODIFIERS 必须含动作收尾词** | keyword 里只保留搜索内容，动作词要截断掉 | 没有"电话"收尾 → "帮我找...花店电话" keyword=完整句子 |
| **keyword 抽取用正向扫描，不用复杂 regex** | regex 嵌套容易写错非贪婪匹配 | `.+?` 只吃一个字 → keyword="荣" |
| **kind 判断必须先 platform + keyword** | 没 keyword 但有 platform 时，可能是 feed_review 或 home | 只看 keyword 就判断 → 漏掉"打开抖音个人中心"是 feed_review |

---

## 十二、回归基准

修改 platform_urls 或 platform_task_templates 后，**必须**跑完整回归。

### 12.1 快速验证命令

```bash
.venv/Scripts/python - <<'PY'
import sys; sys.path.insert(0, "H:/ooa")
from core import cross_agent_dispatch as d
tests = [
    ("去抖音搜索荣昌铺盖面...",        "douyin_search",    "douyin"),
    ("帮我找荣昌区海德皓月附近的花店", "local_place_search","amap"),
    ("在B站搜最新的AI教程",            "douyin_search",    "bilibili"),
    ("打开抖音，进入我的个人中心",      "douyin_feed_review","douyin"),
    ("在快手搜今天的热门美食",          "douyin_search",    "kuaishou"),
    ("这个视频能不能正常播放",          "video_media_check", None),
    ("视频播放不出来怎么办",            "video_media_check", None),
]
fail = 0
for intent, exp_tpl, exp_platform in tests:
    plan = d.build_plan(intent)
    tpl = plan["template"]["id"]
    pc = plan.get("platform_context") or {}
    p = pc.get("platform")
    ok = (tpl == exp_tpl) and (exp_platform is None or p == exp_platform)
    if not ok:
        print(f"❌ FAIL: {intent}")
        print(f"     template={tpl} (expect {exp_tpl}), platform={p} (expect {exp_platform})")
        fail += 1
print(f"\n结果: {len(tests)-fail}/{len(tests)} 通过")
PY
```

---

*文档版本：2026-12-12 v2.1 · 作者：总指挥系统设计组*
*更新摘要：新增 §四.3 模板 intent 匹配铁律、§五.3 PR 必跑 10 条基准指令、§十一 完整意图抽取铁律；更新 §三.2 高德领域关键词、§十 模板误套 4 个事故根因*
