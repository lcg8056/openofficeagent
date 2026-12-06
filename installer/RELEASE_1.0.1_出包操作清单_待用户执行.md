# OOA 1.0.1 出包操作清单（待用户本人执行）

> 本清单由 WorkBuddy 于 2026-12-06 19:1x 只读调查后生成。**我不会代提交、不打 tag、不出包、不上传**——这些动作按发布纪律与交付清单由你本人执行。
> 每一步都给出命令、判据与回滚点。任何一步判据不满足，立即停止，不要跳步。

---

## 0. 当前状态（只读调查结论）

| 项 | 现状 | 判据 |
|---|---|---|
| 发布门禁 `verify_release_readiness.py` | **FAIL**（2 项） | 工作区不干净 + 缺 `v1.0.1` tag |
| `version_guard check-public` | PASS（版本 1.0.1） | ✅ |
| 构建规则（脱敏 config + 白名单） | PASS | ✅ |
| 1.0.1 便携包 | 已产出 `776941117` 字节 | 旧的 740.9MB 是历史值，以实测为准 |
| Ed25519 签名 | 验签 PASS | ✅ |
| SHA256 | `8a55a2660b45c5371431d927b887aaf34a4405258812d29691d393679f42f0a6` | 与 `SHA256SUMS.txt` 一致 ✅ |
| tag | 仅 `v1.0.0` | 需你打 `v1.0.1` |
| `version_history/v1.0.1.json` | `status: draft` | 打 tag 后改 `released` |

**卡点只有一个**：工作区不干净 + 缺 tag。这是 git 提交纪律问题，不是代码质量问题。

---

## 1. 🔴 先读红线（决定"该怎么提交"，别跳过）

主仓库 `.gitignore` 已把商业核心层排除在公开仓库外：
`main.py` / `core/*` / `ui/` / `gateway/` / `data/` / `tools/*`（除 align_guard）/ `config.json` / `*.bak_*` / `private-*`。

主仓库工作区里 229 项未提交分成三类，**绝不能 `git add -A` 一把梭**：

| 类别 | 例子 | 去向 |
|---|---|---|
| A. 公开层改动（该进主仓库） | 38 个已跟踪 M：`docs/*`、`installer/*`、`plugins/*`、`README.md`、`config.example.json` 等 | 主仓库 `.git` |
| B. 公开层新增该入库的 | `RELEASE_NOTES.md`、`docs/*-20261206.md`、`installer/CHANGELOG.md`、`installer/version.json`、`installer/version_history/`、`installer/make_portable_zip.py`、`installer/packaging_rules.py`、`installer/sign_release.py`、新插件目录 `plugins/tools/{community_tool,content_adapter,...}/` | 主仓库 `.git`（逐项目视） |
| C. 不该进公开仓库 | `verify_*.py`、`probe_*.py`、`_probe_*.py`、`*.log`、`*.png`、`debug.log`、私域 `core/*`/`ui/`/`gateway/`/`data/` | private-state / private-core / private-ui-tools，或不入库 |

`verify_*`/`probe_*` 归 private-state（已跟踪 86 个、未跟踪 30 个）；`core/*` 归 private-core；`ui/`、`tools/smoke/*` 归 private-ui-tools（其 work-tree 指向 `H:/ooa`）。

---

## 2. 归集提交（你本人逐仓执行）

### 2.1 主仓库（公开层）—— 只提交 A + 你确认要公开的 B

```bash
cd /h/ooa
# 先看 38 个已跟踪改动，确认都是可公开文档/配置
git diff --stat
git status --short

# 精确加入"公开层已跟踪改动"——用白名单，不用 -A
git add README.md ARCHITECTURE.md CONTRIBUTING.md mkdocs.yml requirements.txt \
  config.example.json build.bat .gitignore .github/workflows/align-guard.yml \
  docs/*.md installer/README.md installer/installer.iss installer/ooa.spec \
  installer/setup_environment.py installer/CHANGELOG.md installer/version.json \
  installer/version_history/ installer/make_portable_zip.py installer/packaging_rules.py \
  installer/sign_release.py installer/fetch_optional_tools.py installer/fetch_enhance_pack.py \
  installer/build_enhance_pack.py \
  integrations/README.md integrations/base.py integrations/catalog.json integrations/registry.py \
  plugins/README.md plugins/llm/llm_adapter/main.py plugins/tools/browser_kit/main.py \
  plugins/tools/browser_use_tool/main.py plugins/tools/browser_use_tool/plugin.json \
  plugins/tools/clipboard_tool/main.py plugins/tools/content_distributor/main.py \
  plugins/tools/tabs_tool/main.py \
  plugins/tools/community_tool/ plugins/tools/content_adapter/ plugins/tools/data_collector/ \
  plugins/tools/desktop_tool/ plugins/tools/lead_hub_tool/ plugins/tools/marketing_review/ \
  plugins/tools/publish_calendar/ plugins/tools/web_lead_scout/ \
  RELEASE_NOTES.md docs/*-20261206.md docs/COMPLIANCE-REDLINES.md docs/DEPLOYMENT-COMMERCIAL.md \
  docs/LLM-USAGE-CREDITS-CONTRACT.md docs/JKGJ-API-CONTRACT.md docs/JKGJ-OOA-API-CONTRACT.md

# 🔴 提交前必须逐项核对暂存区，绝不能出现 core/、ui/、*.bak、verify_*.py、probe_*.py、*.log、*.png
git diff --cached --name-only
# 若上面出现私域/测试垃圾，用 git restore --staged <file> 剔除后再提交

git commit -m "docs+installer: 1.0.1 发布文档、验签链、隐私决策与板块契约收敛"
```

> **`tools/align_guard/align_guard.py` 与 `version_guard.py`**：这两个是白名单内公开工具，可单独提交；
> 但 `.gitignore` 里 `tools/align_guard/*` 默认排除、只放行这两个文件，加入前确认 `git diff --cached` 只有这两个。

### 2.2 三个私域仓库（你本人逐仓执行）

```bash
# private-core（商业内核 core/*，28 项待提交）
cd /h/ooa/private-core && git status --short && git diff --stat
git add -f <逐个确认的 desktop_twin/*.py>
git commit -m "core: 1.0.1 内核修复收敛"

# private-state（验证脚本/handoff/签名私钥，46 项待提交）
cd /h/ooa/private-state && git status --short && git diff --stat
git add -f <逐个确认的 verify_*.py / handoff/*>
git commit -m "state: 1.0.1 验收脚本与交接留痕收敛"

# private-ui-tools（work-tree=H:/ooa，管 ui/ 与 tools/smoke/*，26 项待提交）
cd /h/ooa/private-ui-tools && git status --short && git diff --stat
git add -f <逐个确认的 ui/*.py / tools/smoke/*.py>
git commit -m "ui-tools: 1.0.1 界面与验收脚本收敛"
# 🔴 永不 add tools/align_guard/
```

### 2.3 清掉不该入库的测试垃圾（可选，你判断）

根目录 `debug.log`、`twin_policy.log`、`verify_four_pages_out.txt`、`_exit_confirm_cn_1205_preview.png`、
`installer/Output/_POLLUTED_1.0.1_corrupt.zip`（2GB 防假包测试的损坏样本）——这些不应进任何仓库。
它们是未跟踪文件，会阻止"工作区干净"，应选择：加入 `.gitignore` 或删除（删除前你自己确认无保留价值）。

---

## 3. 跑全门禁（提交后，打 tag 前）

```bash
cd /h/ooa
.venv/Scripts/python.exe tools/smoke/verify_release_readiness.py
# 期望：工作区干净 PASS（若仍 FAIL，回第 2 步清理剩余未跟踪）
# version_guard check-public PASS、构建规则 PASS 已满足

# 全量回归（确认无回归）
.venv/Scripts/python.exe tools/smoke/regression.py
```

> 门禁脚本第 3、4 项已 PASS；第 1 项在工作区清干净后应转 PASS。

---

## 4. 打 tag + 更新版本状态（你本人执行）

```bash
cd /h/ooa
# 确认 HEAD 就是发布提交
git log -1 --oneline

# 打附注 tag
git tag -a v1.0.1 -m "1.0.1 租户下载包：统一安装包+登录绑定租户+Ed25519验签链"
```

把 `installer/version_history/v1.0.1.json` 的 `"status": "draft"` 改为 `"status": "released"` 并提交：
```bash
git add installer/version_history/v1.0.1.json
git commit -m "release: v1.0.1 标记 released"
# 注意：此提交会让 HEAD 前进，tag 仍指向上一个提交 → 需重新打 tag 指向最新 HEAD
git tag -d v1.0.1
git tag -a v1.0.1 -m "1.0.1 租户下载包：统一安装包+登录绑定租户+Ed25519验签链"
```

再跑一次门禁确认 `tag v1.0.1 指向 HEAD` PASS：
```bash
.venv/Scripts/python.exe tools/smoke/verify_release_readiness.py
# 期望 RELEASE_READINESS_PASS
```

---

## 5. 出包（从干净工作区 + tag 出包）

```bat
:: 双击 build.bat，或命令行
build.bat
```
门禁全绿后 build.bat 才会走到 PyInstaller。产物：
- `installer/Output/OpenOfficeAgent-Win64-1.0.1.zip`
- `installer/Output/SHA256SUMS.txt`（出包后重新生成，SHA256 会变——需同步更新交付清单）
- 签名：`installer/sign_release.py sign <zip>`（私钥在 `private-state/signing/`，离线保管）

---

## 6. 上传与登记（外部动作，你本人执行）

1. 把 `.zip` + `.zip.sig` + `SHA256SUMS.txt` 上传到 HTTPS 可下载地址（GitHub Releases 或对象存储）。
2. ops 后台 `/ops/versions/new` 登记 1.0.1：版本、通道 stable、最低套餐 free、HTTPS 直链、SHA256、大小、勾选发布 + 二次确认。
3. 真机灰度验证：心跳→灰度→下载→验签→确认→重启生效。

---

## 7. 判据与红线（不可放宽）

- 门禁任一 FAIL 立即停止，不放宽判据、不伪造 tag。
- 私域三 git 禁外传；`git add` 用精确清单，永不 `add -A`、永不 add `tools/align_guard/`。
- 明文 Key / `.bak_*` / `config.json` / 真实数据绝不进包（`verify_delivery_hygiene` 会拦）。
- tag 必须指向干净 commit；`version_history/v1.0.1.json` 的 `released` 与 tag 同步。
- 交付清单第 5 条写明「tag 由用户在版本提交就绪后执行」——本清单严格遵守。

---

## 附：本轮已由 WorkBuddy 处理（无需你操作）

- 停止 2 个从 16:47 卡死的 `verify_im_p0_1206.py` 残留进程；删除误创建的 `1`、`1.lock`。
- 只读核查 `/reserve|/settle`：生产判据与参考实现一致；账本 7 户、0 僵尸预留、0 超期未结、5 结算对应 5 用量、0 孤儿——闭环健康。未扣费、未改配置。
- 核实「大模型管理员界面」遗留已完成（19:0x 已部署生产，33/33）。
