# QtWebEngine 补齐 H.264/AAC 编解码器清单

> 2026-12-07。给「应用内原生播放抖音等视频」用的执行清单。
> 兜底方案已先行落地：`core/media_codec_probe.py` + 顶栏 `Chrome` 按钮（见本文末尾「已实施的兜底」）。

## 1. 现状（实测，不是推测）

当前环境：`PyQt6 6.12.1` / `PyQt6-WebEngine 6.140.1` / `Qt 6.12.0`，内核 UA 为
`QtWebEngine/6.140.0 Chrome/140.0.0.0`。

| 能力 | 内置 QtWebEngine | 本机 Chrome |
|---|---|---|
| `video/mp4; codecs="avc1.42E01E"` | `''`（不支持） | `probably` |
| `audio/mp4; codecs="mp4a.40.2"` | `''`（不支持） | `probably` |
| `MediaSource.isTypeSupported(H.264)` | `false` | `true` |
| `video/webm; codecs="vp9"` | `probably` | `probably` |

Qt 官方文档明确说明：**Qt WebEngine 只有在配置时启用专有编解码器，才支持 MP4/H.264/MP3**；
官方预编译 wheel 默认不带。所以这不是"版本旧"，是**构建选项差异**。

> ⚠️ 许可提示：Qt 文档原文警告「分发专有编解码器库必须取得相应许可」。
> 本项目是商业交付，若替换带 H.264/AAC 的 DLL 后随安装包分发，需要先确认 H.264/MP3
> 的专利许可（或改用 OpenH264 等开源实现）。这一步不能省。

## 2. 三条路线（按改动量排序）

### 路线 A：换 DLL（最快，但 ABI 要求最严）

只替换 `Qt6WebEngineCore.dll`，不动 Python 代码。

1. 备份现有文件：
   ```
   H:\ooa\.venv\Lib\site-packages\PyQt6\Qt6\bin\Qt6WebEngineCore.dll   (约 204 MB)
   H:\ooa\.venv\Lib\site-packages\PyQt6\Qt6\bin\QtWebEngineProcess.exe
   ```
2. 取得**同版本**（Qt 6.12.0 / Chromium 140 / PyQt6-WebEngine 6.140.1）
   且用 `-webengine-proprietary-codecs` 编译出的这两个文件。
3. 停掉所有运行中的 OOA 进程，替换，重启。
4. 用第 3 节验证。失败就把备份拷回。

风险：编译器版本、运行库、配置开关任一不一致都会导致 ABI 不匹配、启动即崩。
来源必须是自己编译或可信来源，不要下载来路不明的 DLL。

### 路线 B：vcpkg 编译（工程化推荐，但要管住版本）

前置环境（Windows）：
- Visual Studio 2022 Community **17.13.6**（17.14.0 有已知编译问题，官方建议回退）
- Python 3.12（项目唯一 `.venv` 版本）、`git`、`cmake`、`ninja`
- `vcpkg`，磁盘预留 **60 GB 以上**，构建目录放到非系统盘避免路径过长

```bat
git clone https://github.com/microsoft/vcpkg.git
cd vcpkg
bootstrap-vcpkg.bat
vcpkg.exe install --editable qtwebengine[proprietary-codecs] --x-buildtrees-root=D:\b
```

`--editable` 保留源码方便打补丁；`--x-buildtrees-root` 把构建树放到短路径。
编译中断时直接重跑 `cmake --build . --parallel` 续编。
产物里的 `Qt6WebEngineCore.dll` 按路线 A 替换并验证。

⚠️ 必须确认 vcpkg 拉到的 Qt 版本与 6.12.0 一致；版本不同不要替换。

### 路线 C：Qt 源码 + PyQt6-WebEngine 全量编译（最彻底，最慢）

1. 用 Qt Online Installer 安装 **Qt 6.12.0 源码（Sources）**。
2. 工具链：`VS2022 C++ 桌面开发`、`Python 3.12`、`Perl`、`gperf`、
   `flex`/`bison`（WinFlexBison，改名为 `flex.exe`/`bison.exe`）、`html5lib`、Node.js。
   全部加入 PATH；把 `C:\Qt\6.12.0\Src` 也加入 PATH。
3. 在与源码同一磁盘建构建目录：
   ```bat
   C:\Qt\6.12.0\Src\configure.bat -release -platform win32-msvc -opensource -confirm-license ^
     -submodules qtbase,qtwebengine -webengine-proprietary-codecs
   cmake --build . --parallel
   ```
   中断就重复 `cmake --build . --parallel` 直到通过。UTF-8 报错需开启 Windows Beta UTF-8 支持。
4. 用编出的 Qt 重新构建 PyQt6-WebEngine 6.140.1（版本必须与当前 wheel 一致），
   安装到 `.venv`，覆盖原 wheel。
5. 第 3 节验证。

预估：路线 A 数分钟（取决于找 DLL）；路线 B/C 数小时，磁盘 60 GB+。

## 3. 统一验证（不要靠肉眼）

用项目里的探测模块，不靠"看着能播了"判断：

```bash
cd H:/ooa
QT_QPA_PLATFORM=offscreen QTWEBENGINE_CHROMIUM_FLAGS="--no-sandbox --disable-gpu" \
  .venv/Scripts/python - <<'PY'
import sys; sys.path.insert(0, "H:/ooa")
from PyQt6.QtCore import Qt, QUrl, QEventLoop, QTimer
from PyQt6.QtWidgets import QApplication
QApplication.setAttribute(Qt.ApplicationAttribute.AA_ShareOpenGLContexts, True)
app = QApplication([])
from PyQt6.QtWebEngineWidgets import QWebEngineView
from core import media_codec_probe as m
v = QWebEngineView(); v.load(QUrl("about:blank"))
loop = QEventLoop(); t = QTimer(); t.setSingleShot(True); t.timeout.connect(loop.quit)
v.loadFinished.connect(loop.quit); t.start(8000); loop.exec(); t.stop()
box = {}
def cb(r): box['r'] = r; loop.quit()
v.page().runJavaScript(m._PROBE_JS, cb)
t2 = QTimer(); t2.setSingleShot(True); t2.timeout.connect(loop.quit); t2.start(8000); loop.exec(); t2.stop()
r = box.get('r') or {}
print("h264:", r.get('h264'), "aac:", r.get('aac'), "mse_h264:", r.get('mse_h264'))
PY
```

通过判据：`h264=True` 且 `aac=True` 且 `mse_h264=True`。
当前基线是三个全 `False`（离屏环境偶有 GPU 崩溃，重试或换实机 GUI 验证）。

## 4. 已实施的兜底（本次）

- 新增 `core/media_codec_probe.py`：探测内核真实能力、识别视频站点、调用本机 Chrome 打开。
  只接受 http/https，subprocess 参数列表不经 shell，不下载、不自动跳转、不改 UA、不绕风控。
- `ui/main_window.py`：顶栏加 `Chrome` 按钮；导航到视频站点或首次进入浏览器台面时，
  若探测确认缺 H.264，则在状态栏和左对话各提示一次（幂等，不阻断原页面）。
- 备份：`backups/main_window.py.bak_h264_fallback_20261207_200959`。
- 改用系统 Chrome 后即可正常播放抖音；Agent 侧保留 Playwright 内核（实测支持 H.264/AAC），
  用于需要观察视频页的任务。

## 5. 注意

20:12 有另一进程并发改写了 `ui/main_window.py`（加入跨代理计划/回执代码）。
本次补丁与该改动共存，`py_compile` 已通过；后续编辑前建议先确认没有其它工具在写同一文件。
