# 浏览器代理兼容性加固清单（2026-12-07）

> 目标：用户装了软件后，浏览器代理在各种电脑上都能用；视频站点能播；
> 老系统出问题时能查、能指引，而不是一句"打不开"。

## 0. 先说清楚两件事

**1）"都能播视频"有两条路，目前只走了第一条。**

| 路径 | 做法 | 现状 |
|---|---|---|
| A. 回退到系统浏览器 | 内置内核缺 H.264 → 点顶栏「浏览器」→ Chrome / Edge / 系统默认打开 | ✅ 已实现，用户能看到视频 |
| B. 应用内原生播放 | 随包分发带 H.264/AAC 的 QtWebEngine 内核 | ❌ 需重编译，见 `docs/qtwebengine-h264-build.md`；商业分发前还要确认编解码器专利许可 |

所以**别对外宣称"应用内已能播抖音"**——真相是"一键交给本机 Chrome/Edge 播"。
要真正做到应用内播，必须走 B。

**2）系统边界不可放宽。**
Qt 6.12 官方只支持 **Windows 10 1809（build 17763）及以上 / Windows 11**。
Win7、Win8、XP 上不是"浏览器打不开"，而是整个 Qt 应用不在支持范围。
安装包现在会在装之前提示，但不会替用户升级系统。

## 1. 本次已落地的加固（都可实测）

| 能力 | 文件 | 行为 |
|---|---|---|
| 多层浏览器回退 | `core/media_codec_probe.py` | Chrome → Edge → 系统默认浏览器；只按用户点击、只 http/https、参数列表不经 shell、不下载不改 UA |
| 顶栏「浏览器」按钮 | `ui/main_window.py` | 原先只认 Chrome，没装就失败；现在自动找 Edge（Win10/11 自带）兜底 |
| 视频站点检测与提示 | `ui/main_window.py` | 导航到抖音/B站等站点时探测真实 H.264 能力，缺则提示一次，幂等、不挡路 |
| 内核健康自检 | `core/web_engine_health.py` + 设置页按钮 | 系统版本 / VC++ 运行库 / WebEngine DLL / 系统代理 / H.264 / WebGL 逐项探测，只读不改 |
| 安装包预检 | `installer/installer.iss` | 安装前查系统 build 与 VC++ 运行库，明确提示但不静默安装 |

## 2. 故障矩阵：症状 → 根因 → 判据 → 处理

| 症状 | 可能根因 | 怎么判 | 处理 |
|---|---|---|---|
| 视频模糊占位、`00:00/00:00` | 内置内核无 H.264/AAC | 自检里「内置 H.264：不支持」 | 点顶栏「浏览器」；根治走重编译 |
| 视频慢、页面卡 | 播放器反复重试 + 老显卡软解 | 自检看 WebGL 与 H.264 | 更新显卡驱动；视频交系统浏览器 |
| 整个应用起不来 | 缺 VC++ 2015-2022 运行库 | 安装包预检 / 自检 | 装微软官方 `VC_redist.x64.exe` |
| 浏览器页空白或组件初始化失败 | WebEngine 组件未落盘 | 自检里「WebEngine 组件：异常」 | 重新安装完整包，勿只拷 exe |
| 网页打不开、各种渲染错 | 系统低于 Win10 1809 | 安装包预检 / 自检 | 升级系统；无兼容承诺 |
| HTTPS 站点证书报错 | 系统根证书库过旧 | 自检不覆盖，看报错原文 | 更新系统根证书（Windows Update） |
| 企业内网网页全打不开 | 系统代理拦截 | 自检里「系统代理：已启用 …」 | 确认代理可用；软件不改用户代理 |
| 页面动画/图表异常 | WebGL 不可用（老显卡/驱动） | 自检里「WebGL：不可用」 | 更新驱动；或用系统浏览器看该页 |
| 中文方框/乱码 | 系统缺字体 | 自检不覆盖 | 安装中文字体，或装系统语言包 |
| 浏览器进程起不来 | 杀软拦截 QtWebEngine 子进程 | 看杀软日志 | 加白名单，不绕安全软件 |

## 3. 分发注意事项

1. **不要静默替换默认浏览器或偷偷装 VC 运行库** —— 安装包只提示，用户自己决定。
2. **视频回退依赖本机有现代浏览器**：Win10/11 基本自带 Edge，覆盖率极高；
   若用户极其精简的系统连 Edge 都没有，会明确回执"未打开任何窗口"，不谎报成功。
3. **H.264 许可**：Qt 官方文档明确警告分发专有编解码器库需取得许可。
   重编译随包分发前先过合规，别直接把自编 DLL 塞进出包。
4. **每次出包前跑一次自检脚本**（见第 5 节），别只看构建是否成功。

## 4. 建议加、但本次没做（需你拍板优先级）

| 优先级 | 事项 | 理由 |
|---|---|---|
| P0 | 重编译带专有编解码器的内核并随包分发 | 唯一能真正做到"应用内播视频"的路径；有许可与编译成本 |
| P1 | GPU 失败自动降级到软件渲染（`--disable-gpu` / SwiftShader） | 老显卡上可减少白屏；但 Chromium flags 是进程级，必须谨慎评估 |
| P1 | 自检结果落一份本地诊断日志 | 用户反馈问题时可直接附日志，减少来回 |
| P2 | 证书库 / 字体 / DPI 缩放检测 | 补齐矩阵里"自检不覆盖"的三项 |
| P2 | Playwright 内核作为 Agent 侧视频页默认观察器 | 已实测支持 H.264，用于任务需要"看懂"视频页时 |
| P3 | 崩溃后自动切系统浏览器打开当前 URL | 需确认令牌与用户确认链，不能无人值守 |

⚠️ 不要做的事：改 UA 伪装 Chrome、绕验证码/风控、伪造指纹/IP —— 这些是项目红线，
且会引来平台风控，不是兼容性修复。

## 5. 验证入口

```bash
# 1) 语法与模块自检
.venv/Scripts/python -m py_compile core/media_codec_probe.py core/web_engine_health.py ui/main_window.py ui/board_settings_panels.py

# 2) 浏览器回退链（应列出 Chrome 与 Edge）
.venv/Scripts/python -c "import sys; sys.path.insert(0,'.'); from core import media_codec_probe as m; print(m.find_browsers())"

# 3) 系统级健康报告
.venv/Scripts/python -c "import sys; sys.path.insert(0,'.'); from core import web_engine_health as h; print(h.recommendations(h.full_report()))"

# 4) GUI 内：设置页 →「浏览器自检」按钮；视频站点 → 顶栏「浏览器」按钮
```

相关文件：`core/media_codec_probe.py`、`core/web_engine_health.py`、
`docs/qtwebengine-h264-build.md`、`backups/installer.iss.bak_webcompat_20261207_203721`、
`backups/main_window.py.bak_h264_fallback_20261207_200959`。
