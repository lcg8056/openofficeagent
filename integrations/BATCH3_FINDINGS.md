# 第三批开源组件深挖报告（2026-11-30 16:52）

## 筛选标准（用户定调，不变）

**纯本地能跑 / 装了就能用 / 不多装服务 / 不多用外部 API / 可闭源商用（多租户转售）**。
本轮所有 star、许可证、活跃度均用 **GitHub API 实读**（`api.github.com/repos/...`），不采用二手文章数字。

---

## 一、结论先行

| 优先级 | 项目 | 许可 | star | 补什么缺口 | 建议动作 |
|---|---|---|---|---|---|
| 🔴 P0 | **faster-whisper** | MIT | 27,124 | 本地视频/音频 → SRT 字幕，直接喂给现有 `capcut-cli` 剪映草稿适配器 | ✅ 已接入（2026-11-30） |
| 🔴 P0 | **markitdown** | MIT | 199,055 | PDF/Word/PPT/Excel → Markdown，给 Agent 读文档 | ✅ 已接入（2026-11-30，43/43 PASS） |
| 🟠 P1 | **docling** | MIT（代码）+ 模型逐项核 | 71,210 | 高级 PDF 版面/表格/公式解析，带 MCP server | 许可核验完成：默认配置可商用但须随包附 CDLA 文本；暂不接入 |
| 🟠 P1 | **Tencent/BrowserSkill** | MIT | 10,813 | 复用已登录浏览器、独立窗口不打断用户、验证码人工接管 | 可选增强，默认不依赖 |
| ⚪ 参考 | FunASR / Stagehand / xilixili | MIT | 21k / 26k / 0 | 方言 ASR / 确定性脚本优先设计 / 重试只补失败平台 | 只借鉴设计，不引代码 |
| ⛔ 排除 | Skyvern / Notte / Marker / MinerU | AGPL / SSPL / OpenRAIL-M / 附加条款 | — | 多租户闭源商用不合规 | 不进包 |

---

## 二、GitHub API 实读数据（避免二手数字误导）

| 仓库 | star | license | 最后提交 | 结论 |
|---|---|---|---|---|
| `microsoft/markitdown` | 199,055 | MIT | 2026-11-07 | 可用 |
| `docling-project/docling` | 71,210 | MIT | 2026-11-28 | 可用（模型另核） |
| `SYSTRAN/faster-whisper` | 27,124 | MIT | 2026-11-25 | 可用 |
| `browserbase/stagehand` | 26,190 | MIT | 2026-11-30 | 可用但需 Node |
| `Skyvern-AI/skyvern` | 23,565 | **AGPL-3.0** | 2026-11-30 | 排除 |
| `modelscope/FunASR` | 21,173 | MIT | 2026-11-28 | 参考 |
| `Tencent/BrowserSkill` | 10,813 | MIT | 2026-11-30 | 可用 |
| `nottelabs/notte` | 2,081 | **NOASSERTION（SSPL 系）** | 2026-11-30 | 排除 |
| `MichealMin928/xilixili-video-distribution` | 0 | MIT | 2026-07-20 | 停滞，仅参考 |
| `openai/whisper` | 113,786 | MIT | — | 权重链干净 |

---

## 三、逐个评估

### 3.1 faster-whisper（P0，最值得动手）

- **补的缺口**：现有 `capcut-cli` 草稿适配器要求用户**自己提供 SRT 字幕**。faster-whisper 能把视频/音频本地转成 SRT，形成 `视频 → 字幕 → 剪映草稿` 全自动闭环。
- **本地性**：CTranslate2 实现，`device="cpu", compute_type="int8"`，small 模型约 0.5GB 内存，无需 GPU。
- **许可链**：代码 MIT；`openai/whisper` 代码与权重同为 MIT（API 实读），商用链干净。
- **🔴 上游复核纠正（重要）**：初版报告写"需要 ffmpeg 解码音频、Windows 要加 PATH"是**错的**。上游 README 原文：`Unlike openai-whisper, FFmpeg does not need to be installed on the system. The audio is decoded with the Python library PyAV which bundles the FFmpeg libraries in its package.` —— **不需要内置 ffmpeg**。真正需要随包内置的是 **CTranslate2 模型**：按模型名加载会从 HuggingFace 联网下载，离线环境必须预置到 `tools/faster-whisper/models/small/`。照 capcut 便携包方式预下载模型即可。
- **租户隔离**：转写缓存按租户目录隔离（`data/subtitle_cache/<tenant>/`），避免一个租户的字幕串到另一个租户；模型是只读共享资产，无需按租户复制。
- **已落地（2026-11-30）**：`FasterWhisperAdapter` + GUI「📝 字幕生成」子页 + 一键送入剪映草稿；`--asr` 一键安装；构建前预下载模型（当前沙箱 HF 502，降级不阻断）；30 项离线验收 `ASR_ADAPTER_PASS`。

### 3.2 markitdown（P0，默认文档入口）

- **补的缺口**：Agent 读 PDF/Word/Excel/合同/发票的能力目前靠通用工具，解析质量参差。
- **本地性**：README 明确写内置转换器是 `Offline, format-specific extraction`、`Local compute only`；只有图像描述、语音转录、Azure 系列走 web-hosted services —— **我们只用内置转换器，外部 API 一个都不开**。
- **安装**：`pip install 'markitdown[pdf,docx,pptx,xlsx]'`，Python 3.10–3.14，按格式按需装，不强制 Docker/GPU。
- **许可**：MIT（API 实读）。199k star 意味着生态与问题解答充足，维护风险低。
- **范式**：可选依赖按格式切片，正好符合"装了就能用"——不为没人用的格式付安装体积。
- **已落地（2026-11-30）**：`MarkItDownAdapter` 注册进 `integrations/plugin_adapters.py`。硬编码 `MarkItDown(enable_plugins=False)`（插件会引 LLM Vision）、只调 `convert_local()` 不走通用 `convert()`；远程 URI（http/https/file/ftp/data）全拒、图片/音频/ZIP 拒、>50MB 拒；缓存 `data/doc_cache/<tenant>/` 与输出 `data/doc_output/<tenant>/` 按租户隔离；`--doc` 按需装四个切片且明确不装 `[all]`；GUI「📄 文档转换」页 worker 化执行。新增 `verify_markitdown_adapter.py` **43/43 PASS（DOC_ADAPTER_PASS）**，假 `markitdown` 模块零依赖覆盖完整转换路径。

### 3.3 docling（P1，可选增强）

- **优势**：PDF 版面、阅读顺序、表格结构、公式解析显著强于 markitdown；支持气隙环境；自带 MCP server；LF AI & Data 项目。
- **🔴 许可坑**：README 原文 `The Docling codebase is under MIT license. For individual model usage, please refer to the model licenses found in the original packages.` —— **代码 MIT 不等于模型 MIT**。
- **✅ 核验结论（2026-11-30，只读取证）**：代码 MIT（LF AI & Data）；**默认模型许可干净** —— layout / table structure / reading order 均 Apache-2.0；OCR 走 RapidOCR（Apache-2.0）与 OCRMac（MIT），上游明确声明无 CDLA 限制；embedding `sentence-transformers/paraphrase-MiniLM-L3-v2` 为 Apache-2.0；可选 VLM（Granite / Dolphin）为 Apache-2.0 或 CDLA。
- **两条必须登记的约束**：①项目本身随附 CDLA 协议文本，README 明确要求分发时保留 —— **闭源安装包必须一并附上 CDLA 文本与版权声明**；②若启用 NVIDIA Nemotron OCR，另行受 NVIDIA 社区许可约束，商用前单独评估。
- **落地建议**：默认配置可以闭源商用，但为控制条款义务与包体积，**暂不接入，保持 `cataloged`**；等有复杂表格/公式刚需，再按"只启用已确认模型 + 随包附 CDLA 文本"的口径升级为 `adapter_ready`。

### 3.4 Tencent/BrowserSkill（P1，可选增强）

- **优势**：复用用户**已登录的真实浏览器**，跑在独立 Agent Window 不打断本人操作；遇到验证码/登录可主动请用户接管，完成后继续；数据不出本机。
- **代价**：`bsk` CLI + 内置 daemon + Chrome/Edge 扩展，安装摩擦明显高于现有持久化 profile 方案。
- **定位**：与 `publish_skill.py` 互补而非替代——后者适合租户"一次登录长期复用"，前者适合"用户就在电脑前、需要人工过验证码"的场景。默认不依赖，作为高级可选。

### 3.5 参考不引入

- **FunASR**：中文/粤语/方言覆盖强，有 ONNX 端侧形态；但整体偏服务端与模型仓库，先做中文场景备选。
- **Stagehand**：`act/observe/extract` + "确定性脚本优先、AI 只补不确定部分"的设计很值得吸收到 `run_headless.py`；但 TypeScript/Node 生态与"装了就能用"冲突。
- **xilixili**：0 star、7 月后停更，代码不引入；两个设计可直接借鉴——**重试只补失败平台**（不重传已成功的）、**输入任务编号二次确认最终发布**（比通用二次确认更防误触）。

### 3.6 明确排除

- **Skyvern**：AGPL-3.0（API 实读），多租户闭源商用不合规；反爬能力在托管云，本地版缺关键能力。
- **Notte**：NOASSERTION / SSPL 系，商用需评估。
- **Marker**：代码 Apache-2.0 但权重 OpenRAIL-M，含 500 万美元营收限制。
- **MinerU**：Apache-2.0 + 附加条款，超 1 亿 MAU 或 2000 万美元月营收需授权（小老板场景无影响，但条款需登记）。

---

## 四、本轮新增认知（可复用范式）

1. **许可证必须分三层核实**：代码许可 / 模型权重许可 / 附加商业条款。docling 与 Marker 都是"代码干净、权重有坑"的典型；MOSS-TTS-Nano 是少数代码与权重都 Apache-2.0 的正面案例。
2. **GitHub API 是唯一可信数据源**：二手文章把 notte 写成 SSPL-1.0（API 实读为 NOASSERTION）、把 xilixili 描述成成熟工具（实际 0 star 停更）。引入前必须实读。
3. **"离线"要看具体功能**：markitdown 整体看似支持一堆云能力，但内置转换器明确 local compute；只要不开启图像描述/语音转录就零外部 API。**按功能而非按项目判断本地性**。
4. **star 数不等于可用**：199k 的 markitdown 与 0 star 的 xilixili，结论分别来自"生态成熟度"和"停更风险"，不能只用 star 排名。
5. **与现有资产拼接才有价值**：faster-whisper 单独是 ASR，接上 capcut-cli 才变成"视频→字幕→剪映草稿"闭环；markitdown 单独是格式转换，接上 Agent 才变成"读合同/发票并填表"。

---

## 五、下一步建议

1. ✅ **faster-whisper 已落地**：预置 CTranslate2 模型（不是 ffmpeg，见 3.1 纠正）+ SRT 输出 + 租户缓存隔离 + GUI 一键送入剪映，30 项离线验收全绿。
2. ✅ **markitdown 已落地**：只装 pdf/docx/pptx/xlsx 四个切片，禁用所有 web-hosted 功能与插件；43/43 离线验收 `DOC_ADAPTER_PASS`。当前四个轻量适配器：`capcut_cli` / `moss_tts_nano` / `faster_whisper` / `markitdown`，GUI 子页五个。
3. docling / BrowserSkill 保持 `cataloged`：docling 许可已核清（默认可商用但要随包附 CDLA 文本），暂不接入；BrowserSkill 因 daemon + 扩展与"装了就能用"冲突。等有明确用户需求再升级为 `adapter_ready`。
4. 所有新适配器沿用现有安全闸门：`shell=False`、动作白名单、`check_commercial_safety()`、未安装时 health 如实报 `available=False`。
