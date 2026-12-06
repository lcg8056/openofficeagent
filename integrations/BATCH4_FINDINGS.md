# 第四批开源组件深挖报告（2026-11-30 21:15）

## 筛选标准（沿用用户定调，不变）

**纯本地能跑 / 装了就能用 / 不多装服务 / 不多用外部 API / 可闭源商用（多租户转售）/ 国内网络可用**。
所有 star、许可证、活跃度均用 **GitHub API 实读**；许可链必须分三层核：代码 / 模型权重 / 附加条款。

---

## 一、结论先行

| 优先级 | 项目 | 许可 | star | 补什么缺口 | 建议动作 |
|---|---|---|---|---|---|
| 🔴 P0 | **RapidOCR** | Apache-2.0（代码+模型） | 8,669 | 本地图片/截图 OCR，喂给 Agent 与文档链 | ✅ 直接落地适配器 |
| 🔴 P0 | **dreammis/social-auto-upload** | MIT（Skill 为 MIT-0） | 17,134 | 发布平台覆盖从 6 个扩到 18 个，CLI + Agent Skill | 登记为可选发布后端，先不默认接入 |
| 🟠 P1 | **hiroi-sora/Umi-OCR** | MIT | 49,110 | 离线 OCR 桌面端、截图识别、水印排除 | 参考其 CLI；不引入 GUI 应用本体 |
| 🟠 P1 | **QwenLM/Qwen-Agent** | Apache-2.0 | 17,295 | 中文工具调用 Agent 框架 | 目录登记，暂不引入（与现有引擎重叠） |
| ⚪ 参考 | opub / opub-skill | MIT | 1 / 1 | 7 平台发布 CLI | 0.9 起核心转为编译 wheel，默认不依赖 |
| ⚪ 参考 | anything-llm | MIT | 68,784 | 本地知识库 | 需 Docker 多服务，与"装了就能用"冲突 |
| ⛔ 排除 | MatrixMedia | GPL-2.0 | 1,833 | 媒体管理 | 闭源转售不合规 |

---

## 二、GitHub API 实读数据

| 仓库 | star | license | 最后提交 | 结论 |
|---|---|---|---|---|
| `RapidAI/RapidOCR` | 8,669 | Apache-2.0 | 2026-11-30 | ✅ 当日活跃，许可干净 |
| `dreammis/social-auto-upload` | 17,134 | MIT | 2026-11-27 | ✅ 活跃，主体 MIT / 18 个 Skill MIT-0 |
| `hiroi-sora/Umi-OCR` | 49,110 | MIT | 2025-11-20 | 可用但一年未更新 |
| `QwenLM/Qwen-Agent` | 17,295 | Apache-2.0 | 2026-03-04 | 可用，与自研引擎重叠 |
| `Mintplex-Labs/anything-llm` | 68,784 | MIT | 2026-11-24 | 许可可用，形态太重 |
| `huanggenghg/opub` | 1 | MIT | 2026-09-25 | 历史 MIT 权利保留，0.9 后核心迁移 |
| `huanggenghg/opub-skill` | 1 | MIT | 2026-11-17 | 以编译 wheel 分发，透明度低 |
| `Damonhhh/creator-flow` | 276 | MIT | 2026-08-24 | 小众，仅参考 |
| `CzzzzzzJ/mdldm-maitian` | 2,491 | MIT | 2026-11-30 | 小说推文垂类，非通用需求 |

---

## 三、逐个评估

### 3.1 RapidOCR（P0，已落地）

- **补的缺口**：现有文档链 markitdown 处理 PDF/Word，但用户截图、发票照片、合同照片、验证码图片里的文字没有本地入口。RapidOCR 把这些图片转纯文本，喂给 Agent 做填表/归档。
- **本地性**：README 原文 `rapidly offline deployment`；`pip install rapidocr onnxruntime` 即可，官方文档明确给清华源 `pip install rapidocr -i https://pypi.tuna.tsinghua.edu.cn/simple/`，国内友好。
- **🔴 模型随包**：安装文档原文 `rapidocr 包大小约为 27.2M 左右，包含三个模型：文本检测、文本行方向分类和文本识别……都已打到 whl 包，可直接 pip 安装使用`。所以不需要额外预下载模型，也不会首次联网。
- **许可链**：README 原文 `RapidOCR source code and engineering components ... Apache License, Version 2.0`；模型段原文 `converted model artifacts, including ONNX representations produced by RapidOCR, are redistributed under the same license terms`（上游 PaddleOCR 权重 Apache-2.0）。代码与权重均可闭源商用打包。
- **API**：`engine = RapidOCR()`；`result = engine(local_path)`；`result.txts` 是文本行元组，`result.scores` 是置信度。新包 `rapidocr>=2.0.6` 不再自带 onnxruntime，必须显式安装推理引擎。
- **落地方式**：`RapidOCRAdapter` + GUI「🔍 图片 OCR」子页 + `--ocr` 精准安装；租户缓存隔离；远程 URI / 非图片格式 / 超大文件全拒。

### 3.2 dreammis/social-auto-upload（P0 候选，先登记不默认接入）

- **能力**：MIT 主体，18 个平台（抖音 / 快手 / 小红书 / B站 / 视频号 / 百家号 / 大鱼号 / 支付宝生活号 / 微博 / 虎扑 / 知乎 / 微信公众号 / 雪球 / YouTube / TikTok / Facebook / IG 等），统一 `sau` CLI + Agent Skill。
- **本地性**：登录一次复用本地会话（`sau <platform> login --account <name>`），浏览器自动化而非云代发；cookie 存在本地。
- **🔴 约束**：Bilibili 首次运行自动下载 `biliup`；Markdown 主题文章需要 Node.js 22+；第三方运行时工具"仍受其各自许可证约束"（README 明示），闭源转售前必须逐项核。Skill 目录为 MIT-0，与仓库主体 MIT 不同。
- **建议**：作为**可选发布后端**登记。我们已有 `publish_skill.py` 覆盖 6 平台且默认人工确认；该项目的价值是补齐快手/微博/知乎/公众号等长尾平台。要接入时需保留我们的租户闸门与人工确认，不允许 CLI 直接真发。

### 3.3 Umi-OCR（P1，参考不引入）

- 49k star，MIT，纯离线 OCR，支持截图/批量/PDF，基于 PaddleOCR-json C++ 引擎；最近提交 2025-11-20。
- 形态是桌面 GUI 应用 + 独立引擎目录，和我们"轻量内置能力"路线不一致；RapidOCR 已覆盖同一缺口且更轻，因此只借鉴其"忽略水印区域 / 段落合并"的产品思路。

### 3.4 其余登记项

- **Qwen-Agent**：Apache-2.0、17k star，中文工具调用框架；与我们自己的 AgentEngine + 插件体系重叠，暂不引入。
- **opub / opub-skill**：MIT 历史权利保留，但 0.9 后核心以编译 wheel 分发，透明度低、star 少；不默认依赖。
- **anything-llm**：MIT 但需 Docker 多服务，直接违反"不让用户本地部署很多服务"。
- **MatrixMedia**：GPL-2.0，闭源转售排除。

---

## 四、本轮新增认知

1. **国内可用性要单独判**：RapidOCR 官方文档直接给清华源，这类项目比"star 高但下载要翻墙"的项目更适合我们的用户。
2. **模型是否随包决定能不能"装了就能用"**：RapidOCR 把三个 ONNX 模型打进 whl（约 27MB），和 faster-whisper 需要从 HF 拉模型形成鲜明对比——前者可以直接装，后者要走预置/降级。
3. **许可证要看到权重那一层**：RapidOCR 明确写了 ONNX 转换产物沿用 Apache-2.0，这种表述才能直接采信；只写"代码 MIT"的项目都要继续追。
4. **发布类项目不能只看平台数量**：`social-auto-upload` 覆盖 18 平台很诱人，但自动下载 biliup、Node.js 依赖、第三方运行时许可证都在我们的租户计费链之外，必须先做隔离评估再接。

---

## 五、下一步建议

1. ✅ RapidOCR 适配器落地（本轮）。
2. ✅ 对 `social-auto-upload` 做"可选发布后端"可行性验证：详见 `SOCIAL_AUTO_UPLOAD_FEASIBILITY.md`。
3. 其余保持 `cataloged`，不做默认依赖。

---

## 六、social-auto-upload 可行性验证收口（2026-11-30）

三个关键问题全部查清：

1. **草稿模式**：只有 `dayu` / `tencent` / `wechat` / `xueqiu` / `zhihu` 的 CLI 提供 `--prepare-only` / `--draft` / `--show-options`。抖音、快手、小红书、B站、微博等没有只准备参数；抖音源码 `uploader/douyin_uploader/main.py:1095-1098` 已确认会点击“发布”。**不能把 sau 当通用草稿后端**。
2. **许可**：主体 MIT、Skill MIT-0；`biliup` MIT、`xhs` MIT、`ykdl` MIT、`yt-dlp` Unlicense、`streamlink` BSD-2-Clause、`doocs/md` WTFPL、BAOYU MIT、`uv` Apache-2.0。没有闭源商用硬阻断，但必须随包附版权声明；`biliup` 自动下载 GitHub Release 与 Node.js 22+ Markdown 主题依赖必须隔离或禁用。
3. **登录态**：`sau` 用 `BASE_DIR/cookies/<platform>_<account>.json` 的 Playwright `storage_state`；OOA 用 `data/browser_profiles/<scope>/<platform>` 的 `user_data_dir`。本机 Playwright 1.65.2 的 `launch_persistent_context()` 无 `storage_state` 参数，**不能直接复用**，只能做导出/导入桥接。OOA 的 `profile_lock` 目前尚未在 `publish_skill.py` / `marketing_runner.py` 接线，桥接前必须补锁。

**最终决策**：`catalog.json` 状态改为 `feasibility_done`，继续保持 `optional_backend`，不默认接入收费主链。第一阶段若接入，只考虑 5 个有草稿参数的平台，且必须保留租户闸、审计、人工确认与租户隔离会话；抖音/快手/小红书/B站继续走 OOA 现有 `publish_skill.py`。

**新增认知**：发布类项目不能只看平台数量；草稿能力、登录态存储格式、运行时自动下载这三项才是能否并入“装了就能用 + 多租户可控”主链的真实门槛。
