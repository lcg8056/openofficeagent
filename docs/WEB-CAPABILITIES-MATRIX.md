# 浏览器代理 · Web 应用能力矩阵（2026-12-07）

> 目标：不是"为视频加功能"，而是让浏览器代理能覆盖各种用户的各种 Web 需求。
> 单一真源：`core/web_capabilities.py`（39 项 WebAttribute 全部有归属）；
> 权限类能力走 `core/browser_engine.py` 的人工闸门。

## 1. 分级原则

| 级别 | 含义 | 谁决定 |
|---|---|---|
| DEFAULT_ENABLE（20 项） | 安全、通用、无骚扰，所有 Web 应用都该有 | 软件默认 |
| DEFAULT_DISABLE（6 项） | 安全红线或骚扰源，**有意关闭**，审计可见 | 红线，不放宽 |
| ON_DEMAND（3 项） | 剪贴板/粘贴/弹窗，需站点 profile 或显式请求 | 站点配置或调用方 |
| KEEP_DEFAULT（9 项） | Qt 默认即合理，或属用户偏好，本层不强改 | Qt / 用户 |
| HUMAN_GATE（1 项 attribute + 10 类权限） | 摄像头/麦克风/定位/通知/屏幕捕获等 | **真人逐次确认，默认拒绝** |

## 2. 默认开（20 项）

覆盖绝大多数 Web 应用的基本面：

- 基础渲染：`JavascriptEnabled`、`AutoLoadImages`、`AutoLoadIconsForPage`、`WebGLEnabled`、`Accelerated2dCanvasEnabled`
- 状态与文档：`LocalStorageEnabled`、`PluginsEnabled`、`PdfViewerEnabled`
- 交互与体验：`FullScreenSupportEnabled`、`ScrollAnimatorEnabled`、`NavigateOnDropEnabled`、`ShowScrollBars`、`FocusOnNavigationEnabled`、`LinksIncludedInFocusChain`、`TouchEventsApiEnabled`
- 性能：`BackForwardCacheEnabled`、`DnsPrefetchEnabled`
- 可见性：`ErrorPageEnabled`（加载失败必须可见，不谎报成功）
- 隐私增强：`WebRTCPublicInterfacesOnly`（阻止 WebRTC 泄漏内网 IP）
- 媒体兼容：`PlaybackRequiresUserGesture=False`（用户已拍板的视频/自动播放兼容）

## 3. 默认关（红线，6 项）

| 开关 | 为什么关 |
|---|---|
| `AllowRunningInsecureContent` | HTTPS 页加载 HTTP 资源，混合内容攻击面 |
| `AllowGeolocationOnInsecureOrigins` | 非安全源获取定位 |
| `AllowWindowActivationFromJavaScript` | JS 抢焦点，页面劫持 |
| `HyperlinkAuditingEnabled` | ping 追踪，隐私外泄 |
| `LocalContentCanAccessFileUrls` | 本地页读本地文件 |
| `LocalContentCanAccessRemoteUrls` | 本地页读远程资源 |

## 4. 按需开（3 项）

| 开关 | 开启条件 | 典型场景 |
|---|---|---|
| `JavascriptCanAccessClipboard` | profile `allow_clipboard` | 在线文档、邮箱、富文本编辑 |
| `JavascriptCanPaste` | profile `allow_paste` | 粘贴板交互 |
| `JavascriptCanOpenWindows` | profile `allow_popups` | OAuth 登录回跳 |

调用 `BrowserEngine.apply_profile_capabilities(url)` 会读 `core/site_profiles.py` 的
profile 并按上述字段开启，不全局放开。

## 5. 人工闸门（不自动同意）

`featurePermissionRequested` 信号 → `BrowserEngine._on_feature_permission_requested`
→ UI 弹窗逐次确认（默认 No），拒绝/同意都记入审计日志（带租户、无口令、无页面内容）。

| 权限 | 用户看到 | 场景 |
|---|---|---|
| Geolocation | 获取你的位置 | 地图/本地服务 |
| Notifications | 发送桌面通知 | 消息提醒 |
| MediaAudioCapture | 使用麦克风 | 语音/会议 |
| MediaVideoCapture | 使用摄像头 | 视频通话 |
| MediaAudioVideoCapture | 摄像头和麦克风 | 会议 |
| DesktopVideoCapture | 录制屏幕 | 屏幕共享 |
| DesktopAudioVideoCapture | 录制屏幕和系统声音 | 演示 |
| MouseLock | 锁定鼠标 | 网页游戏/3D |
| ClipboardReadWrite | 读写剪贴板 | 富文本 |
| LocalFontsAccess | 读取本机字体 | 设计工具 |

`ScreenCaptureEnabled` attribute 保持 False，真正放行必须经上述闸门。
急停/停止状态下所有权限请求直接拒绝，不弹窗绕过。

## 6. 有意不动（9 项）

深色模式、打印页眉/背景/边距、canvas 读取、空间导航、触屏图标、
无障碍标识裁剪、XSS Auditing（Qt 已弱化，交内核默认处理）。

## 7. 按应用类型看能力覆盖

| 应用类型 | 依赖能力 | 当前状态 |
|---|---|---|
| 普通门户/资讯 | JS、图片、DNS 预取、前进后退缓存 | ✅ 默认开 |
| 文档/PDF | PdfViewer、LocalStorage、打印项 | ✅ 默认开 / 打印保持默认 |
| 在线办公（富文本） | 剪贴板、粘贴、LocalStorage | ⚙️ 需 profile 开剪贴板 |
| 邮件/OAuth 登录 | window.open | ⚙️ 需 profile 开弹窗 |
| 视频/音乐 | 自动播放、全屏、WebGL | ✅ 默认开；H.264 缺 → 系统浏览器回退 |
| 地图/位置 | WebGL、Geolocation | ✅ WebGL 开；定位走人工闸门 |
| 会议/语音 | 摄像头/麦克风权限 | ✅ 走人工闸门（默认拒绝） |
| 网页游戏/3D | WebGL、Canvas、MouseLock | ✅ 前两项开；鼠标锁走闸门 |
| 图表/BI | 2D Canvas、WebGL | ✅ 默认开 |
| 电商/后台 | JS、LocalStorage、拖放上传 | ✅ 默认开 |
| 企业内网 | 系统代理、证书 | ⚠️ 代理只读探测；证书依赖系统库 |
| 老系统 | 见 BROWSER-COMPATIBILITY-20261207.md | ⚠️ Win10 1809+ 才支持 |

## 8. 红线（不可放宽）

- 不伪造 UA、IP、指纹，不绕验证码/风控。
- 不自动同意任何权限，不静默放行混合内容或非安全源定位。
- 所有回执如实带 applied / failed / skipped / redlines，不把跳过说成成功。

## 9. 验证

```bash
.venv/Scripts/python -m py_compile core/web_capabilities.py core/browser_engine.py ui/main_window.py
.venv/Scripts/python - <<'PY'
import sys; sys.path.insert(0,'.')
from core import web_capabilities as w
class S:
    def __init__(self): self.v={}
    def setAttribute(self,a,x): self.v[str(a)]=x
    def testAttribute(self,a): return self.v.get(str(a),False)
s=S(); r=w.apply_web_capabilities(s)
print(r['ok'], len(r['applied']), r['redlines_kept_closed'])
PY
```

GUI 内验证：打开任一网页 → 访问需要定位/摄像头的站 → 应弹出确认框且默认"拒绝"。
