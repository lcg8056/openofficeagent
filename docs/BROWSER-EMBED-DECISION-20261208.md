# 浏览器代理「框内内核」决策记录（2026-12-08）

## 背景：为什么走到这一步

抖音等 H.264 视频在当前 GUI 内置浏览器（QWebEngineView / PyQt6 官方 wheel）里
显示"不支持的音频/视频格式"。根因早已定位：**官方 PyQt6 wheel 的 QtWebEngine
不编入 H.264/AAC 专有编解码器**（不是浏览器版本旧、不是网络问题）。同一 URL
在系统 Edge / Chrome 里能播，因为官方构建自带编解码器。

2026-12-08 上一轮把视频站点"预防式甩给外部原生浏览器"，被用户明确否决：
外部 Edge 是独立窗口，Agent 拿不到受控页面对象，浏览器代理形同虚设。
用户要求：把系统 Edge/WebView2 作为控件真正嵌进我们的浏览器代理框内，
且 Agent 能逐条操作、用户全程无感。

## 本轮已做（可验证）

1. **撤销错误的外部浏览器默认路线**（`ui/main_window.py`），专项自检 11/11 PASS：
   - 启动标签恢复框内直接打开默认页（抖音），不再 `about:blank` 占位；
   - 进台面、地址栏导航、主页都不再自动外跳；
   - 外部浏览器仅保留为用户显式点击顶栏「浏览器」按钮的手动兜底。
   - 先前修好的地址栏同步、前进/后退历史按钮一并保留。

2. **摸清框内内核的技术事实**（只读探测）：
   - WebView2 Runtime 已安装：122.0.2365.80；
   - WebView2Loader.dll 可被 64 位 Python 加载，导出函数齐全；
   - comtypes 1.5.0 / pywin32 可用；
   - 离屏探针 `tools/probe_webview2_com_1208.py` 走通了 Environment 异步创建
     和 IUnknown::QueryInterface，证明底层 COM 机制成立。

## 重大突破（同日续，comtypes 路线）

用户拍板路线 A 后，改用 comtypes（自动生成 vtable，规避裸 ctypes 封送崩溃），
并从 NuGet 下载与 Runtime 122 精确匹配的 SDK 头文件（1.0.2365.46）核对方法顺序：

- **整条 COM 链走通**：Environment 异步创建（拿到 BrowserVersion 122.0.2365.80）
  → Controller 异步创建并绑定 HWND → get_CoreWebView2（拿到 64 位真实指针）
  → put_Bounds/put_IsVisible/Navigate/ExecuteScript 全部 hr=0；
  ExecuteScript 回调正确拿到结果指针。
- **关键坑已解**：
  1. 手写 ctypes vtable 在 x64 下 this 指针错位崩溃 → 改 comtypes COMObject；
  2. ICoreWebView2Controller 方法顺序随 SDK 版本变化（新版 get_CoreWebView2 在
     vtable[17]，1.0.2365 在 vtable[25]），错位会调到 get_ParentWindow 返回 HWND
     小值 → 用精确匹配头文件核对；
  3. ExecuteScript 回调的 LPCWSTR 经 comtypes 封送恒为 null → 回调第二参改 c_void_p
     接裸指针，Python 端 wstring_at 读取。
- 产品化模块 `core/webview2_embed.py`（暴露 evaluate/execute_js/navigate/reload/
  resize/close，对齐 page_adapter）；自检 `tools/smoke/verify_webview2_embed_1208.py`
  12/12 PASS，离屏 COM 链探针 `tools/probe_webview2_comtypes_1208.py` 多次 PASS。

## 未验证（如实记录，不谎报）

- **抖音在框内真实播放、Agent 逐条操作、焦点/resize/多标签、用户无感——
  全部尚未做真机 GUI 目视验证。** 当前环境无法完成目视。
- 离屏探针中 ExecuteScript 结果恒为 JSON null：STATIC 隐藏窗口无真实渲染上下文；
  需在真实可见 GUI 窗口里确认脚本能读到 DOM。离屏连续瞬启偶发资源竞态（诊断项，
  非逻辑错误）。
- 下一步：做最小 GUI PoC（可见窗口嵌 WebView2 → 打开抖音 → 目视播放 →
  ExecuteScript 读 DOM），再把 `WebView2Embed` 接入主窗口浏览器标签与 page_adapter。

## 三条路线取舍（需用户拍板）

| 路线 | 框内 | Agent可操作 | H.264 | 依赖/风险 | 真机目视 |
|---|---|---|---|---|---|
| A. WebView2 原生嵌入（comtypes 完整绑定 / 随包固定版本） | 是 | 是 | 是 | 需精确 COM 绑定；Win7 不支持；Win10 1803+ 需更新；缺 Runtime 需引导安装 | 必须，未做 |
| B. 重编译 QtWebEngine 带专有编解码器 | 是 | 是 | 是 | 需 Qt 源码+构建链，产物大、升级维护重 | 必须，未做 |
| C. 外部原生浏览器兜底（上一轮方案） | 否 | 否 | 是 | 已否决：Agent 拿不到页面对象 | — |

**结论**：用户要的"框内 + Agent 可操作 + H.264 + 用户无感"，只有 A 或 B 能满足；
C 已被否决。A 的工程量和验证成本可控且更贴近"用系统原生内核"的诉求，是首选；
但无论 A 还是 B，都**必须在真机上做目视验证**才能宣布解决——当前环境做不到，
这一步不能跳过，也不能用"自检通过"冒充"用户无感已验证"。

## 建议的下一步（按用户拍板执行）

1. 选定 A：用 comtypes 完整定义 WebView2 接口（方法顺序已从权威 WebView2.h
   取得），或随包分发固定版本 WebView2 + 匹配定义，避免 Runtime 版本差异。
2. 做一个**最小可运行 GUI PoC**：一个独立小窗口嵌 WebView2、打开抖音、目视确认
   视频播放；再确认 ExecuteScript 能读到 DOM。
3. PoC 目视通过后，才接入主窗口浏览器标签和 page_adapter，
   并从 config 增加内核开关（QWebEngine / WebView2），默认按用户无感原则选内核。
4. 真机回归：抖音播放、地址栏/前进后退、多标签、焦点、Agent 逐条读填点。

## GUI PoC 阶段的关键阻碍（同日续，如实记录）

写了两个最小 GUI PoC 做真窗口验证：
- `tools/poc_webview2_gui.py`：Qt 窗口嵌 WebView2（QTimer 消息泵 + winId 作父 HWND）；
- `tools/poc_webview2_win32.py`：纯 Win32 对照窗口，排除 Qt 集成因素。

**实测结果（本机 session 1 交互桌面，1920x1080，可见窗口）**：
- COM 控制层全部成功：env/ctrl 回调 hr=0、get_CoreWebView2 拿到 64 位指针、
  Navigate/ExecuteScript 调用均返回 hr=0、ExecuteScript 回调 errorCode=0；
- **但 WebView2 控件不渲染**：`get_Source` 恒为 about:blank（导航不生效），
  ExecuteScript 结果恒为 JSON `null`（连 `'hello'`/`1+1` 都 null），截图窗口内容为空白；
- **`msedgewebview2.exe` 渲染进程始终未启动**（tasklist 无该进程，尽管 Runtime 目录
  里 `msedgewebview2.exe` 存在且完整）；
- 排除了：Qt 集成问题（纯 Win32 同样症状）、窗口最小化（已修到可见坐标）、
  Loader 版本不匹配（换成与 Runtime 精确匹配的 SDK 1.0.2365.46 Loader 仍一样）、
  profile 损坏（全新 profile 仍一样）、非交互会话（当前是 session 1 交互桌面）。

**结论**：COM 控制层可靠，但本机 Runtime 122 的 WebView2 渲染进程无法启动，
导致框内内核实际不可用。这是**运行时环境问题**，不是 Agent 逻辑或宪法/SOP 问题。
真机（其他用户机器）是否已安装可用的 WebView2 Runtime、渲染进程能否启动，
必须逐机目视验证，不能假设。

**下一步选项（需用户拍板）**：
1. 升级/修复 WebView2 Runtime（本机 122 过旧；装 Evergreen 最新版）后重跑 PoC；
2. 随包分发固定版本 WebView2 Runtime（Fixed Version），绕开用户机器 Runtime 差异；
3. 回退路线 B（重编译 QtWebEngine 带 H.264），彻底不依赖 WebView2 渲染进程；
4. 如果真机上 PoC 能渲染（本机特殊），则直接推进 GUI 集成——但本机证据不支持此假设。

## 升级 Runtime 后复测（用户拍板选项 1，同日续，如实记录）

执行：微软官方 `MicrosoftEdgeWebview2Setup.exe`（Evergreen 引导程序，签名 Valid，
SHA256=10FD2720374297D03886C70BB3EF26DCDF985D55B30EF885DA05233037FA0375）静默安装，
**Runtime 122.0.2365.80 → 158.0.4370.61**，安装退出码 0；另从 NuGet 取 SDK
1.0.4370.26 官方 x64 Loader（版本与 Runtime 158 精确同代）。

**唯一确定的正面变化**：Qt 可见窗口 PoC 运行期**抓到了 3 个 `msedgewebview2.exe`
渲染进程**（pid 12952/13548/16288）——升级前该进程始终为 0。说明升级 Runtime
确实解开了"渲染进程不启动"这个最大的环境障碍。

**仍未通过（如实记录）**：
- 脚本执行仍拿不到真实结果：升级后 GUI PoC `s1='hello'` 返回 `null`，
  `s2/s3` 报 `0x8007139F`（组或资源状态不正确）；get_Source 读数未变化。
- 换成与 Runtime 158 精确匹配的官方 Loader 1.0.4370.26 后，三次执行**全部**
  报 `0x8007139F`（比旧 Loader 更差）→ **排除"Loader 版本错配"假设**。
- 纯 Win32 PoC（可见/隐藏两种）恒为 `about:blank` + `null`；离屏探针 COM 链仍
  hr=0 但 script=null。**故障从"环境问题"收敛为 COM 脚本执行层的代码问题**。

**结论**：升级 Runtime 是有效且必要的一步（渲染进程活了），但单靠它不足以让
框内内核可用。剩余障碍已从"运行时环境"转为"ExecuteScript / 页面上下文"这一
代码层问题，继续深挖是另一个独立工程，不建议无限投入。下一步按用户拍板：
①回退路线 B（重编译 QtWebEngine 带 H.264，彻底不依赖 WebView2）；
②随包固定版本 Runtime + 专门攻 ExecuteScript 代码层；
③换真机验证是否为本机特例。**本机证据不支持"直接推进 GUI 集成"。**

**新增产物**：`data/webview2_upgrade/`（官方引导程序、SDK nupkg、官方 x64 Loader）、
`data/poc_after_upgrade.json`、`data/poc_official_loader.json`、
`data/poc_win32_after_upgrade.json`、`data/poc_win32_visible.json`。
