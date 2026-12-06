# social-auto-upload 接入可行性验证报告

日期：2026-11-30  
对象：`dreammis/social-auto-upload`（17,134 star，主体 MIT，18 个 Skill MIT-0，最近提交 2026-11-27）  
审计方式：GitHub API 定点下载到 `H:/ooa/private-state/sau-audit/`，**只做静态核查，不登录任何平台、不执行任何发布**。  
对应任务：#60 草稿模式与人工确认、#61 第三方运行时许可、#62 登录态与 profile 复用。

---

## 一、结论先行

| 关键问题 | 结论 |
|---|---|
| 1. `sau` 能否只生成草稿/准备内容，不真发？ | **不能全平台做到。** 只有 `dayu` / `tencent` / `wechat` / `xueqiu` / `zhihu` 的 CLI 提供了 `--prepare-only` / `--draft` / `--show-options`。抖音、快手、小红书、B站、微博等 CLI 没有只准备参数；抖音代码已确认会点击“发布”。 |
| 2. 第三方运行时许可是否允许闭源商用打包/多租户转售？ | **没有硬阻断，但不能“拿来即用”。** 主体 MIT、Skill MIT-0；主要第三方运行时为 MIT / BSD / Unlicense / WTFPL / Apache-2.0。必须随包附版权声明；`biliup` 自动下载 GitHub Release 和 Node.js 22+ Markdown 主题依赖必须隔离或禁用。 |
| 3. 登录态/profile 能否复用 OOA 现有持久化 profile？ | **不能“直接复用”，只能做桥接。** `sau` 用 `storage_state` JSON 文件，OOA 用 Chromium `user_data_dir` 持久化目录；两者不是同一种存储。`launch_persistent_context()` 当前签名不支持 `storage_state`。 |

### 最终决策

> **不默认接入自动发布链。** 状态从 `cataloged` 改为 `feasibility_done`，继续保留 `integration: optional_backend`。

允许接入的边界：

- ✅ 第一阶段只考虑 5 个有“只准备/草稿”参数的平台：`dayu`、`tencent`、`wechat`、`xueqiu`、`zhihu`。
- ✅ 必须放在 OOA 租户闸门、审计日志、人工确认之后；`sau` 只当底层执行器。
- ✅ 抖音/快手/小红书/B站等主力平台继续走现有 `gateway/publish_skill.py`，不要替换为 `sau` 的一键真发。
- ❌ 不允许把 `sau` 当“只生成草稿”的通用后端。
- ❌ 不允许把 `biliup` 自动下载、Node.js 22+ 主题依赖带进默认安装包。
- ❌ 不允许把 OOA 持久化 profile 目录直接当成 `sau` 的 cookie 文件。

---

## 二、证据链

### 2.1 登录态存储方式

| 证据文件 | 关键内容 |
|---|---|
| `private-state/sau-audit/sau_commands/arguments.py:16-19` | `resolve_account_file()` 返回 `BASE_DIR / "cookies" / f"{platform}_{account_name}.json"`。 |
| `private-state/sau-audit/conf.example.py:3` | `BASE_DIR = Path(__file__).parent.resolve()`，账号文件在项目内 `cookies/`。 |
| `private-state/sau-audit/uploader/douyin_uploader/main.py:112-134` | `cookie_auth()` 用 `browser.new_context(storage_state=account_file)` 校验登录态。 |
| `private-state/sau-audit/uploader/douyin_uploader/main.py:265-329` | 扫码登录成功后 `context.storage_state(path=account_file)` 写回账号文件。 |
| `private-state/sau-audit/uploader/douyin_uploader/main.py:976-983` | 上传时再次 `browser.new_context(storage_state=f"{self.account_file}")`。 |
| `private-state/sau-audit/uploader/douyin_uploader/main.py:1095-1113` | 真发路径：`publish_button.click(force=True)`，成功后再次写回 `storage_state`。 |
| `private-state/sau-audit/docs/install.md:122-127` | 抖音卡 login 时要 VNC 手动登录，再执行 `export_douyin_cookie.sh --account <name>`。 |
| `private-state/sau-audit/docs/CLI.md:174-176` | 一个 `account_name` 对应一个账号文件，可准备多个账号并发使用。 |

### 2.2 OOA 现有 profile 机制

| 证据文件 | 关键内容 |
|---|---|
| `core/session_profile.py:9-16` | 约定 `data/browser_profiles/<scope>/` 为 Playwright 持久化 context，按租户隔离。 |
| `core/session_profile.py:32-46` | `scope_from_tenant()` 对租户 ID 做白名单清洗并追加哈希，防路径穿越和碰撞。 |
| `gateway/publish_skill.py:102-116` | 发布技能按 `租户 scope / 平台` 建 `user_data_dir`，用 `launch_persistent_context()`。 |
| `core/browser_backend.py:43-47` | `launch_persistent_context(pw, user_data_dir, ...)` 只接收 `user_data_dir`。 |
| 本机 Playwright 1.65.2 | `inspect.signature(BrowserType.launch_persistent_context)` 无 `storage_state` 参数。 |

**关键技术差异：**

```text
sau:      browser.new_context(storage_state=<platform_account>.json)   # 一次性快照
OOA:      browser.launch_persistent_context(user_data_dir=<tenant>/<platform>)  # 长期目录
```

- `storage_state` 是 cookies + origins localStorage 的 JSON 快照；不包含 sessionStorage。
- `user_data_dir` 是完整 Chromium 用户数据目录，包含 cookie DB、site data、IndexedDB 等。
- 二者可以通过工具转换，但**不能直接把文件后缀改一下复用**。

### 2.3 草稿/只准备模式覆盖

在 `private-state/sau-audit/sau_commands/*.py` 中检索 `--prepare-only` / `--draft` / `--show-options`：

| 平台 | 参数 | 证据 |
|---|---|---|
| `dayu` | `--prepare-only` | `sau_commands/dayu.py:57,71` |
| `tencent` | `--draft` | `sau_commands/tencent.py:47` |
| `wechat` | `--prepare-only` | `sau_commands/wechat.py:38` |
| `xueqiu` | `--prepare-only` | `sau_commands/xueqiu.py:41` |
| `zhihu` | `--prepare-only` / `--show-options` | `sau_commands/zhihu.py:47,60,65` |

**未发现上述参数**的平台：`alipay`、`article`、`baijiahao`、`bilibili`、`douyin`、`facebook`、`facebook_page`、`hupu`、`instagram`、`kuaishou`、`weibo`、`xiaohongshu`、`youtube`。

其中抖音已经从源码确认真发路径：

```python
# uploader/douyin_uploader/main.py:1095-1098
publish_button = page.get_by_role("button", name="发布", exact=True)
if await publish_button.count():
    await publish_button.click(force=True)
```

因此**不能**把 `sau` 的 `upload-video` / `upload-note` 当成“只生成草稿”。

### 2.4 第三方运行时许可

已核文件：`pyproject.toml`、`requirements.txt`、`LICENSE`、`utils/article_renderer/BAOYU-LICENSE`、`utils/article_renderer/DOOCS-LICENSE`、`skills/*/references/runtime-requirements.md`。

| 组件 | 许可 | 处置 |
|---|---|---|
| `social-auto-upload` 主体 | MIT | 可闭源商用，保留版权声明。 |
| 18 个 Skill | MIT-0 | 可商用，随包保留声明即可。 |
| `biliup` | MIT | 可商用，但自动下载 GitHub Release 不可进默认链。 |
| `xhs` | MIT | 可商用。 |
| `ykdl` | MIT | 可商用。 |
| `yt-dlp` | Unlicense | 可商用。 |
| `streamlink` | BSD-2-Clause | 可商用，保留声明。 |
| `doocs/md` | WTFPL | 可商用，保留声明。 |
| BAOYU 文章渲染 | MIT | 可商用。 |
| `uv` | Apache-2.0 | 仅构建工具，保留声明。 |

**许可结论**：不是商用阻断项；但“第三方运行时仍受各自许可证约束”是上游明示条款，必须生成 `THIRD_PARTY_NOTICES.md` 随包分发。

### 2.5 运行时与依赖约束

`pyproject.toml`：

```toml
requires-python = ">=3.10,<3.13"
dependencies = [
  "loguru==0.7.3",
  "opencv-python>=4.13.0.92",
  "patchright==1.58.2",
  "qrcode==8.2",
  "requests==2.32.3",
  "segno>=1.6.6",
  "tinycss2>=1.4.0,<2",
]
```

`requirements.txt` 还含 `biliup==0.4.98`、`playwright==1.52.0`、`xhs==0.2.13`、`ykdl==1.8.2`、`yt-dlp==2025.5.22`、`streamlink==7.3.0`、`Flask[async]==3.1.1`。

本机 OOA 环境实测：

```text
playwright 1.65.2
patchright 1.64.4
requests   2.33.0
loguru     0.8.0
```

**结论**：不能直接在 OOA 主环境执行 `uv pip install -e .`，会与现有 playwright/patchright 版本冲突。若接入，必须 vendor 源码并按 OOA 版本收敛依赖，或在隔离子进程中固定运行时；后者会加重“装了就能用”的包体与运维成本。

---

## 三、平台接入矩阵

| 平台 | `sau` 草稿能力 | 建议 |
|---|---|---|
| `dayu` | ✅ `--prepare-only` | 可进入第一阶段候选，仍需租户闸+人工确认。 |
| `tencent` | ✅ `--draft` | 可进入第一阶段候选。 |
| `wechat` | ✅ `--prepare-only` | 可进入第一阶段候选。 |
| `xueqiu` | ✅ `--prepare-only` | 可进入第一阶段候选。 |
| `zhihu` | ✅ `--prepare-only` / `--show-options` | 可进入第一阶段候选。 |
| `douyin` | ❌ 无只准备参数；源码确认真发 | 继续用 OOA 现有 `publish_skill.py`，不要接 `sau` 真发。 |
| `kuaishou` | ❌ 无只准备参数 | 暂不接；要接需先改上游或自己做停点。 |
| `xiaohongshu` | ❌ 无只准备参数 | 暂不接；继续用 OOA 现有路径。 |
| `bilibili` | ❌ 无只准备参数 + `biliup` 自动下载 | 暂不接；自动下载必须禁用。 |
| `weibo` / `baijiahao` / `alipay` / `hupu` | ❌ 无只准备参数 | 暂不接。 |
| `facebook` / `facebook_page` / `instagram` / `youtube` | ❌ 无只准备参数；多为海外网络 | 不进入国内第一版。 |
| `article` | 涉及 Markdown/Node.js 22+ 主题依赖 | 暂不接。 |

---

## 四、若未来决定接入，必须先满足的条件

### 4.1 租户与确认闸

1. 调用 `sau` 前必须经过 `gateway/publish_skill.py::_preflight()` 或同等租户闸门：租户有效、未到期、额度足够、enabled。
2. 每次调用写 `admin_audit`，记录 `tenant_id / platform / account_scope / prepare_only / 操作结果`。
3. `confirm=True` 时必须传 `--prepare-only` / `--draft` / `--show-options`；如果平台没有该参数，直接拒绝，不允许 fallback 到真发。
4. 租户宽带限期、额度不足、总开关关闭时，不能因为绕过 `publish_skill` 而继续可用。

### 4.2 会话桥接（必须新建 adapter，不复用目录）

**OOA → sau（可行）**

```python
# 在持锁、关闭该 profile 所有 browser context 后
ctx = launch_persistent_context(pw, user_data_dir=str(profile_dir), ...)
ctx.storage_state(path=account_file)   # 导出 cookies + origins localStorage
```

**sau → OOA（可行但要手写，不能靠 launch_persistent_context 参数）**

```python
state = json.loads(account_file.read_text(encoding="utf-8"))
ctx.add_cookies(state.get("cookies", []))
# origins[].localStorage 需要逐条 page.evaluate / add_init_script 注入
# sessionStorage 不在 storage_state 中，不能指望恢复
```

硬要求：

- 账号文件名必须用 `scope_from_tenant(tenant_id)` 生成，禁止把原始 `tenant_id` 拼进路径（`sau.resolve_account_file()` 没有清洗）。
- 会话文件放 `data/private-state/sau-sessions/`，不放 `integrations/`，避免被 PyInstaller 收录。
- OOA 已有 `core/session_profile.py::profile_lock`，但当前**没有在 `publish_skill.py` / `marketing_runner.py` 接线**；桥接前必须补锁，否则并发打开同一 `user_data_dir` 会损坏 profile。
- 不能承诺“登录一次两边都自动同步”；只能承诺“桥接导出/导入”。`sau` 写回的 `storage_state` 必须显式同步回 OOA profile。

### 4.3 运行时隔离

- vendor 源码到 `integrations/social_auto_upload/`，保留 MIT / MIT-0 声明，不执行 `uv pip install -e .`。
- 依赖版本收敛到 OOA 当前 playwright/patchright；若无法收敛，必须走独立子进程并如实标注额外体积。
- `biliup`：禁止运行时访问 GitHub Release；要么预置白名单二进制并验签，要么禁用 `bilibili` 平台。
- `article` / Markdown 主题：Node.js 22+ 未纳入 OOA 安装链，默认禁用。
- `conf.py` / `cookies/` / `.local/` / `verify_code.txt` 必须加入打包排除清单。

### 4.4 隐私与合规

- 生成 `integrations/THIRD_PARTY_NOTICES.md`，逐项列出上表许可与版权声明。
- 多租户环境下禁止跨租户复用账号文件；`account_name` 与租户绑定。
- 二维码、短信验证码文件属于临时凭证，必须落在租户私有目录并在成功后删除，不能放项目根共享路径。

---

## 五、收口口径

可以对用户说：

> 我们已把 `social-auto-upload` 的登录态、草稿能力、第三方运行时许可都核查完。它不是“装了就能一键接”的插件：只有少数平台支持只生成草稿，主力平台会真发；登录态格式和我们现有浏览器 profile 不一样；运行时还带自动下载依赖。所以我们把它登记为可选后端，不默认接进收费主链。后面如果确实要扩长尾平台，会按白名单 + 租户闸 + 草稿优先 + 会话桥接的方式小范围接。

不能说：

- “已接入 18 平台自动发布”。
- “可以直接复用现有登录态”。
- “所有平台都能只生成草稿”。
- “许可全部干净，无需附带声明”。

---

## 六、状态更新

- `integrations/catalog.json`：`social_auto_upload.status` 从 `cataloged` 改为 `feasibility_done`，`integration` 保持 `optional_backend`，note 写入本结论。
- `integrations/BATCH4_FINDINGS.md`：追加本节验证收口。
- `RESTORE_STATUS.md`：追加 2026-11-30 验证段。
- 不新增适配器、不改 GUI、不改启动链；用户明确“先不建安装包”，本轮只做可行性验证与文档收口。
