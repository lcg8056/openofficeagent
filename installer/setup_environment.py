# -*- coding: utf-8 -*-
"""
智办 一键环境搭建器
============================
面向"傻瓜式安装"：用户只需要双击运行（或点一次确认），脚本自动完成：
  1. 检测并安装 Python 依赖（pip install -r requirements.txt）
  2. 检测并静默安装 Ollama（官方 Windows 安装器 /S，无需用户操作）
  3. 自动拉取本地大模型（默认 qwen2.5:1.5b，轻量可离线）
  4. 安装 Playwright Chromium 浏览器内核
  5. 检测 git（可选工具）

用法：
  python installer/setup_environment.py           # 交互式，每步只需回车/确认
  python installer/setup_environment.py --yes     # 全自动，全部默认确认
  python installer/setup_environment.py --check   # 只检测并输出报告，不安装

零依赖：仅使用 Python 标准库，任何 Python 3.10+ 均可直接运行。
"""
import argparse
import ctypes
import os
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.request
from pathlib import Path

# ---------------------------------------------------------------------------
# 常量
# ---------------------------------------------------------------------------
# 项目根目录：源码运行时 = 脚本上两级；PyInstaller 打包后 = exe 所在目录
if getattr(sys, "frozen", False):
    ROOT = Path(sys.executable).resolve().parent
else:
    ROOT = Path(__file__).resolve().parent.parent
REQUIREMENTS = ROOT / "requirements.txt"
OPTIONAL_REQUIREMENTS = ROOT / "requirements-optional.txt"

# 默认本地模型（低端兜底；安装时按电脑配置自动推荐更合适的版本）
DEFAULT_MODEL = "qwen2.5:1.5b"

# qwen2.5 模型分级（与 core/hardware.py 一致）：[模型, 需内存GB, 需显存GB, 下载约GB]
MODEL_TIERS = [
    ("qwen2.5:14b", 32, 12, 9),
    ("qwen2.5:7b", 16, 8, 4.7),
    ("qwen2.5:3b", 8, 4, 1.9),
    ("qwen2.5:1.5b", 4, 2, 1.0),
]


def _detect_ram_gb() -> float:
    """检测内存总量（GB，纯标准库）"""
    import ctypes

    try:
        if sys.platform == "win32":
            class MEMORYSTATUSEX(ctypes.Structure):
                _fields_ = [
                    ("dwLength", ctypes.c_ulong),
                    ("dwMemoryLoad", ctypes.c_ulong),
                    ("ullTotalPhys", ctypes.c_ulonglong),
                    ("ullAvailPhys", ctypes.c_ulonglong),
                    ("ullTotalPageFile", ctypes.c_ulonglong),
                    ("ullAvailPageFile", ctypes.c_ulonglong),
                    ("ullTotalVirtual", ctypes.c_ulonglong),
                    ("ullAvailVirtual", ctypes.c_ulonglong),
                    ("ullAvailExtendedVirtual", ctypes.c_ulonglong),
                ]

            ms = MEMORYSTATUSEX()
            ms.dwLength = ctypes.sizeof(MEMORYSTATUSEX)
            if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(ms)):
                return ms.ullTotalPhys / (1024 ** 3)
        else:
            with open("/proc/meminfo") as f:
                for line in f:
                    if line.startswith("MemTotal:"):
                        return int(line.split()[1]) / (1024 * 1024)
    except Exception:
        pass
    return 0.0


def _detect_disk_free_gb() -> float:
    """检测磁盘剩余（GB，纯标准库）"""
    import shutil

    try:
        return shutil.disk_usage(os.path.expanduser("~")).free / (1024 ** 3)
    except Exception:
        return 0.0


def detect_and_recommend_model() -> str:
    """
    检测电脑配置并推荐本地模型（内存 + 磁盘双约束，纯标准库）：
    内存满足更大档位 → 候选更大模型；磁盘不足 → 降级到磁盘能承载的最大档。
    """
    ram_gb = _detect_ram_gb()
    disk_gb = _detect_disk_free_gb()

    # 1) 计算资源档位（按内存）
    compute_idx = len(MODEL_TIERS) - 1
    for idx, t in enumerate(MODEL_TIERS):
        if ram_gb >= t[1]:
            compute_idx = idx
            break

    # 2) 磁盘约束：磁盘能承载的最大档（disk<=0 视为未知，不约束）
    disk_idx = compute_idx
    if disk_gb > 0:
        for idx, t in enumerate(MODEL_TIERS):
            if disk_gb >= t[3] * 1.5:
                disk_idx = idx
                break

    # 3) 双约束同时满足 → 取 index 更大（模型更小、更保守）的档
    return MODEL_TIERS[max(compute_idx, disk_idx)][0]


#: 安装时按配置计算出的推荐模型（懒加载）
RECOMMENDED_MODEL = None


def get_recommended_model() -> str:
    """获取按电脑配置推荐的模型（缓存）"""
    global RECOMMENDED_MODEL
    if RECOMMENDED_MODEL is None:
        RECOMMENDED_MODEL = detect_and_recommend_model()
        say(f"  检测到电脑配置（内存/磁盘），推荐本地模型: {RECOMMENDED_MODEL}", C_CYAN)
    return RECOMMENDED_MODEL

# Ollama 官方 Windows 安装器（开源项目 ollama/ollama 发布页产物）
OLLAMA_INSTALLER_URL = "https://github.com/ollama/ollama/releases/latest/download/OllamaSetup.exe"
OLLAMA_INSTALLER = "OllamaSetup.exe"

# Playwright 浏览器（开源项目 microsoft/playwright）
PLAYWRIGHT_BROWSERS = "chromium"

# WebView2 Runtime：视频站（抖音/快手/B站）框内播放依赖它。
# 只读检测 + 明确提示；不自动下载、不静默安装（红线）。
WEBVIEW2_CLSID = "{F3017226-FE2A-4295-8BDF-00C3A9A7E4C5}"
WEBVIEW2_INSTALL_URL = "https://developer.microsoft.com/microsoft-edge/webview2/"

# 剪映草稿能力：capcut-cli 官方 Windows 便携包（MIT，免装 Node，33MB）
# 随包解压到 tools/capcut-cli/，适配器自动探测，实现"装了就能用"
CAPCUT_VERSION = "0.38.0"
CAPCUT_WIN_ZIP = f"capcut-cli-v{CAPCUT_VERSION}-win-x64.zip"
CAPCUT_URL = (
    f"https://github.com/renezander030/capcut-cli/releases/download/"
    f"v{CAPCUT_VERSION}/{CAPCUT_WIN_ZIP}"
)
CAPCUT_SHA_URL = CAPCUT_URL + ".sha256"

TOOLS_DIR = ROOT / "tools"

C_GREEN = "\033[92m"
C_YELLOW = "\033[93m"
C_RED = "\033[91m"
C_CYAN = "\033[96m"
C_BOLD = "\033[1m"
C_END = "\033[0m"


def say(msg, color=""):
    print(f"{color}{msg}{C_END}" if color else msg, flush=True)


def ok(msg):
    say(f"  [OK] {msg}", C_GREEN)


def warn(msg):
    say(f"  ! {msg}", C_YELLOW)


def fail(msg):
    say(f"  [FAIL] {msg}", C_RED)


def is_windows():
    return sys.platform.startswith("win")


def run(cmd, capture=False, check=False):
    """运行子进程。capture=False 时继承终端输出（进度可见）。"""
    try:
        if capture:
            r = subprocess.run(
                cmd, capture_output=True, text=True, encoding="utf-8", errors="replace"
            )
            return r.returncode, r.stdout, r.stderr
        r = subprocess.run(cmd)
        return r.returncode, "", ""
    except FileNotFoundError:
        return -1, "", f"找不到命令: {cmd[0]}"
    except Exception as e:  # noqa: BLE001
        return -1, "", str(e)


def which(name):
    return shutil.which(name)


# ---------------------------------------------------------------------------
# 检测
# ---------------------------------------------------------------------------
class EnvReport:
    def __init__(self):
        self.python = sys.executable
        self.python_ok = True
        self.deps_ok = None
        self.deps_missing = []
        self.ollama = None
        self.ollama_ok = False
        self.model_installed = False
        self.model_list = []
        self.playwright_ok = False
        self.git = None
        self.capcut_ok = False
        self.tts_ok = False
        self.asr_ok = False
        self.doc_ok = False
        self.ocr_ok = False
        self.enhance_ok = False
        # WebView2 Runtime：视频站内嵌内核的硬前提（只读检测，缺失只提示不代装）
        self.webview2_ok = False
        self.webview2_version = ""

    @property
    def all_ok(self):
        # 两项能力为可选增强，不计入"核心环境是否就绪"，避免老用户被强制下载
        return (
            self.deps_ok
            and self.ollama_ok
            and self.model_installed
            and self.playwright_ok
            and self.webview2_ok
        )

    def print(self):
        print()
        say(f"{C_BOLD}===== 智办 环境检测报告 ====={C_END}")
        say(f"  Python        : {self.python}")
        say(
            f"  依赖包         : {'齐全' if self.deps_ok else '缺失 ' + ', '.join(self.deps_missing)}",
            C_GREEN if self.deps_ok else C_YELLOW,
        )
        say(
            f"  Ollama        : {self.ollama or '未安装'}",
            C_GREEN if self.ollama_ok else C_YELLOW,
        )
        if self.model_list:
            say(f"  已装模型       : {', '.join(self.model_list)}", C_GREEN)
        say(
            f"  推荐模型       : {get_recommended_model()}（按电脑配置）",
            C_GREEN if self.model_installed else C_YELLOW,
        )
        say(
            f"  Playwright    : {'已就绪' if self.playwright_ok else '未安装浏览器内核'}",
            C_GREEN if self.playwright_ok else C_YELLOW,
        )
        say(
            f"  WebView2 Runtime: {self.webview2_version or '未安装'}",
            C_GREEN if self.webview2_ok else C_YELLOW,
        )
        if not self.webview2_ok:
            say(
                f"    视频站（抖音/快手/B站）框内播放需要它，请自行安装：{WEBVIEW2_INSTALL_URL}",
                C_YELLOW,
            )
        say(
            f"  剪映草稿能力  : {'已就绪' if self.capcut_ok else '未安装（可在能力面板一键安装）'}",
            C_GREEN if self.capcut_ok else C_YELLOW,
        )
        say(
            f"  声音克隆能力  : {'已就绪' if self.tts_ok else '未安装（可在能力面板一键安装）'}",
            C_GREEN if self.tts_ok else C_YELLOW,
        )
        say(
            f"  字幕生成能力  : {'已就绪' if self.asr_ok else '未安装（可在能力面板一键安装）'}",
            C_GREEN if self.asr_ok else C_YELLOW,
        )
        say(
            f"  文档转换能力  : {'已就绪' if self.doc_ok else '未安装（可在能力面板一键安装）'}",
            C_GREEN if self.doc_ok else C_YELLOW,
        )
        say(
            f"  图片 OCR 能力  : {'已就绪' if self.ocr_ok else '未安装（可在能力面板一键安装）'}",
            C_GREEN if self.ocr_ok else C_YELLOW,
        )
        say(
            f"  本地AI增强包  : {'已就绪' if self.enhance_ok else '未安装（可选，一键补装）'}",
            C_GREEN if self.enhance_ok else C_YELLOW,
        )
        say(f"  Git（可选）    : {self.git or '未安装'}")
        say(f"{C_BOLD}====================================={C_END}")
        print()


def detect(env: EnvReport):
    """只检测，不修改任何东西。"""
    # 1) Python 依赖
    if REQUIREMENTS.exists():
        rc, out, _ = run(
            [sys.executable, "-m", "pip", "install", "--dry-run", "-r", str(REQUIREMENTS)],
            capture=True,
        )
        # pip --dry-run 返回 0 表示全部已满足
        env.deps_ok = rc == 0
        if rc != 0:
            for line in (out or "").splitlines():
                if "not installed" in line.lower() or "would install" in line.lower():
                    pkg = line.strip().split()[-1]
                    if pkg and pkg not in env.deps_missing:
                        env.deps_missing.append(pkg)
    else:
        env.deps_ok = None

    # 2) Ollama
    env.ollama = which("ollama")
    if env.ollama:
        rc, out, _ = run(["ollama", "--version"], capture=True)
        env.ollama_ok = rc == 0

    # 3) 模型
    if env.ollama_ok:
        rc, out, _ = run(["ollama", "list"], capture=True)
        if rc == 0:
            for line in (out or "").splitlines()[1:]:
                name = line.split()[0].strip() if line.split() else ""
                if name:
                    env.model_list.append(name)
            env.model_installed = any(
                m == DEFAULT_MODEL or m.startswith(DEFAULT_MODEL + ":")
                for m in env.model_list
            )

    # 4) Playwright
    rc, _, _ = run(
        [sys.executable, "-m", "playwright", "--version"], capture=True
    )
    if rc == 0:
        env.playwright_ok = _playwright_browser_installed()
    else:
        # playwright 未安装时也检查浏览器缓存目录
        env.playwright_ok = _playwright_browser_installed()

    # 4b) WebView2 Runtime（视频站内核硬前提；只读检测，缺失不代装）
    env.webview2_ok, env.webview2_version, webview2_reason = _webview2_runtime_info()
    if not env.webview2_ok and webview2_reason:
        say(f"  WebView2 Runtime 检测说明：{webview2_reason}", C_YELLOW)

    # 5) git
    env.git = which("git")

    # 6) 可选能力（剪映草稿 / 声音克隆）：随包便携包或系统 PATH
    env.capcut_ok = _capcut_cli_path() is not None
    env.tts_ok = _tts_cli_path() is not None
    env.asr_ok = _asr_ready()
    env.doc_ok = _doc_ready()
    env.ocr_ok = _ocr_ready()
    env.enhance_ok = _enhance_ready()
    return env


def _capcut_cli_path():
    """探测 capcut CLI：tools 便携包优先，其次系统 PATH。"""
    candidates = [
        TOOLS_DIR / "capcut-cli" / "capcut.cmd",
        TOOLS_DIR / "capcut-cli" / "capcut",
        TOOLS_DIR / "capcut-cli" / "capcut-cli" / "capcut.cmd",
    ]
    for c in candidates:
        if c.is_file():
            return str(c)
    return which("capcut")


def _tts_cli_path():
    """探测 moss-tts-nano CLI：随包 venv 优先，其次系统 PATH。"""
    candidates = [
        TOOLS_DIR / "moss-tts-nano" / "Scripts" / "moss-tts-nano.exe",
        TOOLS_DIR / "moss-tts-nano" / "bin" / "moss-tts-nano",
        TOOLS_DIR / "moss-tts-nano" / "moss-tts-nano",
    ]
    for c in candidates:
        if c.is_file():
            return str(c)
    return which("moss-tts-nano")


def _asr_ready():
    """字幕能力就绪 = faster-whisper 库可导入 且 本地模型已内置。"""
    try:
        import faster_whisper  # noqa: F401
    except Exception:
        return False
    model = TOOLS_DIR / "faster-whisper" / "models" / "small" / "model.bin"
    return model.is_file() and model.stat().st_size > 100 * (1 << 20)


def _doc_ready():
    """文档能力就绪 = markitdown 可导入（只用内置转换器，无模型/服务依赖）。"""
    try:
        import markitdown  # noqa: F401
        return True
    except Exception:
        return False


def _ocr_ready() -> bool:
    """图片 OCR 就绪 = rapidocr 与 onnxruntime 都可导入（模型随 whl 内置）。"""
    try:
        import rapidocr  # noqa: F401
        import onnxruntime  # noqa: F401
        return True
    except Exception:
        return False


def _enhance_ready() -> bool:
    """本地AI增强包就绪 = extensions/site-packages 已安装且带 manifest。"""
    try:
        import fetch_enhance_pack  # noqa: WPS433
    except Exception:
        return False
    return fetch_enhance_pack.enhance_ready(ROOT)


def _playwright_browser_installed() -> bool:
    """检查 Playwright 浏览器内核是否已下载（不依赖 playwright 包存在）。"""
    cache = os.environ.get("PLAYWRIGHT_BROWSERS_PATH")
    if not cache:
        if is_windows():
            cache = str(Path(os.environ.get("LOCALAPPDATA", "~")) / "ms-playwright")
        else:
            cache = str(Path.home() / ".cache" / "ms-playwright")
    p = Path(cache)
    return p.exists() and any(p.iterdir())


def _webview2_runtime_info():
    """只读检测 WebView2 Runtime；不下载、不安装、不写注册表。

    与 core/webview2_runtime.py 使用同一 CLSID 与注册表位置，但本模块必须保持
    零项目依赖（setup_environment.exe 是独立轻量产物），因此本地实现。
    """
    if not is_windows():
        return False, "", "非 Windows 平台"
    try:
        import winreg
        locations = (
            (winreg.HKEY_LOCAL_MACHINE,
             rf"SOFTWARE\WOW6432Node\Microsoft\EdgeUpdate\Clients\{WEBVIEW2_CLSID}"),
            (winreg.HKEY_LOCAL_MACHINE,
             rf"SOFTWARE\Microsoft\EdgeUpdate\Clients\{WEBVIEW2_CLSID}"),
            (winreg.HKEY_CURRENT_USER,
             rf"Software\Microsoft\EdgeUpdate\Clients\{WEBVIEW2_CLSID}"),
        )
        for root, path in locations:
            try:
                with winreg.OpenKey(root, path) as key:
                    value, _ = winreg.QueryValueEx(key, "pv")
                    text = str(value or "").strip()
                    if text and text != "0.0.0.0":
                        return True, text, ""
            except OSError:
                continue
        return False, "", "注册表未发现有效 Runtime 版本"
    except Exception as exc:  # noqa: BLE001
        return False, "", f"{type(exc).__name__}: {str(exc)[:120]}"


# ---------------------------------------------------------------------------
# 安装步骤（全部"确认即可"，不要求用户敲命令）
# ---------------------------------------------------------------------------
def confirm(prompt, default=True, force_yes=False):
    if force_yes:
        return True
    suffix = " [Y/n] " if default else " [y/N] "
    while True:
        ans = input(prompt + suffix).strip().lower()
        if ans in ("", "y", "yes"):
            return default if ans == "" else True
        if ans in ("n", "no"):
            return False
        say("  请输入 y 或 n", C_YELLOW)


def step_deps(force_yes=False):
    """安装 Python 依赖。"""
    if not REQUIREMENTS.exists():
        warn(f"未找到 {REQUIREMENTS}，跳过依赖安装")
        return True
    say(f"{C_CYAN}[1/4] 安装 Python 依赖包（来自 requirements.txt）{C_END}")
    if not force_yes and not confirm("  现在安装/补齐依赖？", default=True):
        warn("跳过依赖安装")
        return True
    # 优先使用当前 venv；无 venv 时提示自动创建
    python = sys.executable
    if "venv" not in str(Path(python)).lower():
        venv_py = ROOT / "venv" / ("Scripts" if is_windows() else "bin") / (
            "python.exe" if is_windows() else "python"
        )
        if venv_py.exists():
            python = str(venv_py)
            ok(f"使用项目自带虚拟环境: {python}")
    say("  正在安装，首次可能耗时数分钟，请耐心等待…")
    rc = run([python, "-m", "pip", "install", "-r", str(REQUIREMENTS)])[0]
    if rc == 0:
        ok("依赖安装完成")
        return True
    fail("依赖安装失败，请检查网络后重试")
    return False


def step_workflow(force_yes=False):
    """只安装可选工作流依赖（langgraph），不影响主依赖链。"""
    if not OPTIONAL_REQUIREMENTS.exists():
        warn(f"未找到 {OPTIONAL_REQUIREMENTS}，跳过可选工作流依赖")
        return False
    say(f"{C_CYAN}安装可选工作流依赖（来自 requirements-optional.txt）{C_END}")
    if not force_yes and not confirm("  现在安装 langgraph 等可选依赖？", default=False):
        warn("跳过可选工作流依赖")
        return False
    python = sys.executable
    if "venv" not in str(Path(python)).lower():
        venv_py = ROOT / "venv" / ("Scripts" if is_windows() else "bin") / (
            "python.exe" if is_windows() else "python"
        )
        if venv_py.exists():
            python = str(venv_py)
    rc = run([python, "-m", "pip", "install", "-r", str(OPTIONAL_REQUIREMENTS)])[0]
    if rc == 0:
        ok("可选工作流依赖安装完成（workflow_graph_tool 可用）")
        return True
    fail("可选工作流依赖安装失败；插件会如实报 needs_dependency")
    return False


def _download(url: str, dest: Path, label: str) -> bool:
    """带进度条下载。"""
    say(f"  下载 {label} …")
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "智办-Setup/1.0"})
        with urllib.request.urlopen(req, timeout=120) as resp:
            total = int(resp.headers.get("Content-Length", 0))
            got = 0
            with open(dest, "wb") as f:
                while True:
                    chunk = resp.read(1 << 20)
                    if not chunk:
                        break
                    f.write(chunk)
                    got += len(chunk)
                    if total:
                        pct = got * 100 // total
                        print(f"\r  {label}: {pct}% ({got // (1 << 20)} MB / {total // (1 << 20)} MB)", end="", flush=True)
            print()
        return True
    except Exception as e:  # noqa: BLE001
        fail(f"下载失败: {e}")
        return False


def step_ollama(force_yes=False):
    """检测并静默安装 Ollama。"""
    say(f"{C_CYAN}[2/4] 本地大模型引擎 Ollama（开源项目 ollama/ollama）{C_END}")
    if which("ollama"):
        ok("Ollama 已安装")
        return True
    if not confirm(
        "  未检测到 Ollama。是否下载官方安装器并一键安装（约 700 MB，自动静默安装）？",
        default=True,
        force_yes=force_yes,
    ):
        warn("跳过 Ollama 安装（本地模型功能不可用）")
        return False
    tmp = Path(tempfile.gettempdir()) / OLLAMA_INSTALLER
    if not _download(OLLAMA_INSTALLER_URL, tmp, "OllamaSetup.exe"):
        return False
    say("  正在静默安装（Ollama 官方安装器 /S，安装后自动启动服务）…")
    rc = run([str(tmp), "/S"])[0]
    if rc != 0:
        # 安装器可能返回非 0 但实际成功，再验证一次
        time.sleep(3)
        if not which("ollama"):
            fail("Ollama 安装失败，请手动安装后重试")
            return False
    ok("Ollama 安装完成")
    return True


def _modelscope_gguf_url(model: str) -> str:
    """
    ModelScope（魔搭）国内镜像 GGUF 下载地址。
    阿里云 CDN，国内下载速度远快于 huggingface。
    映射 qwen2.5 系列 → 官方 GGUF 仓库的 q4_k_m 量化文件。
    """
    mapping = {
        "qwen2.5:14b": ("Qwen/Qwen2.5-14B-Instruct-GGUF", "qwen2.5-14b-instruct-q4_k_m.gguf", 9),
        "qwen2.5:7b": ("Qwen/Qwen2.5-7B-Instruct-GGUF", "qwen2.5-7b-instruct-q4_k_m.gguf", 4.7),
        "qwen2.5:3b": ("Qwen/Qwen2.5-3B-Instruct-GGUF", "qwen2.5-3b-instruct-q4_k_m.gguf", 1.9),
        "qwen2.5:1.5b": ("Qwen/Qwen2.5-1.5B-Instruct-GGUF", "qwen2.5-1.5b-instruct-q4_k_m.gguf", 1.0),
    }
    key = model
    if key not in mapping:
        # 匹配前缀（如 qwen2.5:7b-instruct）
        for m, v in mapping.items():
            if model.startswith(m):
                key = m
                break
    if key not in mapping:
        return ""
    repo, file, size_gb = mapping[key]
    # ModelScope 下载直链：/resolve/master/<file>
    return (f"https://modelscope.cn/models/{repo}/resolve/master/{file}", file, size_gb)


def _pull_model_from_modelscope(model: str) -> bool:
    """
    从 ModelScope 魔搭国内镜像下载 GGUF 并用 ollama create 导入。
    彻底绕开 huggingface 慢速源，国内用户秒装。
    """
    info = _modelscope_gguf_url(model)
    if not info:
        return False
    url, filename, size_gb = info
    tmp = Path(tempfile.gettempdir()) / filename
    say(f"  [CN] 使用国内镜像（ModelScope 魔搭）下载 {model}（约 {size_gb} GB，阿里云 CDN 加速）…")
    if not _download(url, tmp, filename):
        return False
    # 用 ollama create 从本地 GGUF 导入（离线，无需 registry）
    modelfile = tmp.with_suffix(".Modelfile")
    modelfile.write_text(f"FROM {tmp}\n", encoding="utf-8")
    say("  正在导入模型到 Ollama…")
    rc = run(["ollama", "create", model, "-f", str(modelfile)])[0]
    try:
        tmp.unlink(missing_ok=True)
        modelfile.unlink(missing_ok=True)
    except Exception:
        pass
    if rc == 0:
        ok(f"模型 {model} 已通过国内镜像安装完成")
        return True
    fail("模型导入失败")
    return False


def step_model(force_yes=False):
    """拉取本地模型（按电脑配置自动推荐版本；国内走魔搭镜像加速）。"""
    model = get_recommended_model()
    say(f"{C_CYAN}[3/4] 拉取本地模型 {model}{C_END}")
    if not which("ollama"):
        warn("Ollama 不可用，跳过模型拉取")
        return False
    rc, out, _ = run(["ollama", "list"], capture=True)
    if rc == 0 and any(
        line.split() and (
            line.split()[0] == model
            or line.split()[0].startswith(model + ":")
        )
        for line in (out or "").splitlines()[1:]
    ):
        ok(f"模型 {model} 已就绪")
        return True
    if not confirm(
        f"  将下载模型 {model}（约 {MODEL_TIERS[[t[0] for t in MODEL_TIERS].index(model)][3]} GB，"
        f"下载后可完全离线使用），继续？",
        default=True,
        force_yes=force_yes,
    ):
        warn("跳过模型拉取（可在设置中随时拉取）")
        return False

    # 优先官方源（已配置代理/网络通畅时快）
    say("  正在从官方源拉取模型（若慢将自动切换国内镜像）…")
    rc = run(["ollama", "pull", model])[0]
    if rc == 0:
        ok(f"模型 {model} 拉取完成")
        return True
    warn("官方源较慢或失败，自动切换国内镜像（ModelScope 魔搭）…")
    if _pull_model_from_modelscope(model):
        return True
    fail("模型下载失败，请检查网络后重试（可稍后在设置中重试）")
    return False


def step_playwright(force_yes=False):
    """安装 Playwright Chromium。"""
    say(f"{C_CYAN}[4/4] 浏览器内核 Playwright Chromium（开源项目 microsoft/playwright）{C_END}")
    if _playwright_browser_installed():
        ok("浏览器内核已就绪")
        return True
    if not confirm(
        "  将下载 Chromium 浏览器内核（约 160 MB，用于网页自动化），继续？",
        default=True,
        force_yes=force_yes,
    ):
        warn("跳过浏览器内核（网页自动化功能不可用）")
        return False
    rc = run([sys.executable, "-m", "playwright", "install", PLAYWRIGHT_BROWSERS])[0]
    if rc == 0:
        ok("Chromium 内核安装完成")
        return True
    fail("浏览器内核安装失败，请检查网络后重试")
    return False


def _verify_sha256(downloaded: Path, checksum_url: str, label: str) -> bool:
    """下载 .sha256 文件校验完整性，防传输损坏/篡改。"""
    import hashlib

    tmp_sha = Path(tempfile.gettempdir()) / (downloaded.name + ".sha256")
    try:
        req = urllib.request.Request(
            checksum_url, headers={"User-Agent": "智办-Setup/1.0"}
        )
        with urllib.request.urlopen(req, timeout=60) as resp:
            content = resp.read().decode("utf-8", errors="replace")
        # .sha256 文件格式可能是 "<hash>  <filename>" 或仅 "<hash>"
        expected = ""
        for line in content.splitlines():
            parts = line.strip().split()
            if parts:
                expected = parts[0].lower()
                break
        if not expected or len(expected) != 64:
            warn(f"{label} 校验文件异常，跳过校验（文件仍可用）")
            return True
        h = hashlib.sha256()
        with open(downloaded, "rb") as f:
            for chunk in iter(lambda: f.read(1 << 20), b""):
                h.update(chunk)
        actual = h.hexdigest()
        if actual == expected:
            ok(f"{label} SHA256 校验通过")
            return True
        fail(f"{label} SHA256 不匹配（损坏或被篡改），已放弃安装")
        downloaded.unlink(missing_ok=True)
        return False
    except Exception as e:  # noqa: BLE001
        warn(f"{label} 校验过程出错（{e}），跳过校验")
        return True


def step_capcut(force_yes=False):
    """安装剪映草稿能力：下载官方 capcut-cli Windows 便携包并解压到 tools/。"""
    say(f"{C_CYAN}[能力 1/5] 剪映草稿引擎 capcut-cli（MIT，免装 Node）{C_END}")
    if _capcut_cli_path():
        ok("capcut-cli 已就绪")
        return True
    if not is_windows():
        warn("非 Windows 平台，便携包安装跳过；可用 npm install -g capcut-cli 或 pip install capcut")
        return False
    if not confirm(
        "  将下载 capcut-cli 官方便携包（约 33 MB，MIT 开源，含 Node 运行时），解压即用，继续？",
        default=True,
        force_yes=force_yes,
    ):
        warn("跳过剪映草稿能力（可在能力面板随时安装）")
        return False

    TOOLS_DIR.mkdir(parents=True, exist_ok=True)
    tmp_zip = Path(tempfile.gettempdir()) / CAPCUT_WIN_ZIP
    if not _download(CAPCUT_URL, tmp_zip, "capcut-cli 便携包"):
        return False
    if not _verify_sha256(tmp_zip, CAPCUT_SHA_URL, "capcut-cli 便携包"):
        return False
    say("  正在解压到 tools/capcut-cli …")
    try:
        import zipfile

        dest = TOOLS_DIR / "capcut-cli"
        with zipfile.ZipFile(tmp_zip) as zf:
            # 防目录穿越：拒绝 .. 与绝对路径成员
            for member in zf.namelist():
                if member.startswith("/") or ".." in Path(member).parts:
                    fail(f"压缩包含非法路径: {member}")
                    return False
            zf.extractall(dest)
        # 便携包解压后可能是 capcut-cli-v0.38.0-win-x64/ 子目录，规整到 tools/capcut-cli/
        subdirs = [p for p in dest.iterdir() if p.is_dir() and p.name.startswith("capcut-cli-v")]
        if subdirs and not (dest / "capcut.cmd").exists():
            inner = subdirs[0]
            for item in inner.iterdir():
                target = dest / item.name
                if not target.exists():
                    shutil.move(str(item), str(target))
            try:
                inner.rmdir()
            except OSError:
                pass
        try:
            tmp_zip.unlink(missing_ok=True)
        except OSError:
            pass
    except Exception as e:  # noqa: BLE001
        fail(f"解压失败: {e}")
        return False

    if _capcut_cli_path():
        ok("剪映草稿能力安装完成（capcut-cli 便携包）")
        return True
    warn("解压完成但未找到 capcut.cmd，请检查 tools/capcut-cli 目录")
    return False


def step_tts(force_yes=False):
    """安装声音克隆能力：下载 MOSS-TTS-Nano ONNX 权重到 models/。"""
    say(f"{C_CYAN}[能力 2/5] 声音克隆引擎 MOSS-TTS-Nano（Apache-2.0，CPU 可跑）{C_END}")
    model_dir = ROOT / "models" / "MOSS-TTS-Nano-100M-ONNX"
    tokenizer_dir = ROOT / "models" / "MOSS-Audio-Tokenizer-Nano-ONNX"
    if model_dir.exists() and tokenizer_dir.exists() and _tts_cli_path():
        ok("声音克隆能力已就绪")
        return True
    if not confirm(
        "  声音克隆需下载 ONNX 模型（约 300-400 MB，代码与权重均 Apache-2.0，4 核 CPU 可跑）。\n"
        "  首次使用需联网下载模型，之后完全离线。是否现在引导安装？",
        default=True,
        force_yes=force_yes,
    ):
        warn("跳过声音克隆能力（可在能力面板随时安装）")
        return False

    # 有 pip 环境时自动装上游包；打包环境则给出明确的一键安装命令（不静默失败）
    rc = run([sys.executable, "-m", "pip", "install", "-e", "https://github.com/OpenMOSS/MOSS-TTS-Nano.git"])
    if rc != 0:
        warn(
            "  自动安装上游包失败（可能是打包环境无 pip）。请手动执行：\n"
            "    git clone https://github.com/OpenMOSS/MOSS-TTS-Nano.git\n"
            "    cd MOSS-TTS-Nano && pip install -r requirements.txt && pip install -e .\n"
            "  ONNX 权重会在首次运行时自动下载到 models/。"
        )
        return False
    ok("MOSS-TTS-Nano 上游包安装完成；首次运行将自动下载 ONNX 权重")
    return True


def step_webview2(force_yes=False):
    """提示安装 WebView2 Runtime；绝不自动下载/安装，不伪造就绪。"""
    ok_flag, version, reason = _webview2_runtime_info()
    if ok_flag:
        ok(f"WebView2 Runtime {version} 已就绪（视频站内嵌播放可用）")
        return True
    warn("未检测到 WebView2 Runtime：视频站（抖音/快手/B站）框内播放不可用，"
         "软件会退回缺 H.264 的内置内核，视频可能停在占位画面。")
    say(f"  请到官方页面自行安装 Evergreen Runtime：{WEBVIEW2_INSTALL_URL}")
    say("  安装后重新运行本检测或重启软件即可；本程序不下载、不静默安装。")
    if reason:
        say(f"  检测说明：{reason}")
    return False


def step_git(force_yes=False):
    """git 检测（可选，仅提示）。"""
    if which("git"):
        return
    say(f"{C_CYAN}[可选] 版本管理工具 Git{C_END}")
    warn("未检测到 Git（用于市场插件/技能仓库管理，可选项）")


# ---------------------------------------------------------------------------
# 主流程
# ---------------------------------------------------------------------------
def step_asr(force_yes=False):
    """安装字幕能力：pip install faster-whisper + 预置 CTranslate2 模型。

    注意：上游 README 明确 PyAV 已捆绑 FFmpeg，无需系统装 ffmpeg；
    真正需要下载的是模型（默认按名称加载会联网），随包内置才能离线用。
    """
    say(f"{C_CYAN}[能力 3/5] 字幕生成引擎 faster-whisper（MIT，CPU 可跑，无需 ffmpeg）{C_END}")
    if _asr_ready():
        ok("字幕生成能力已就绪")
        return True
    if not confirm(
        "  将安装 faster-whisper 并预置 small 模型（约 480MB，MIT），解压即用，继续？",
        default=True,
        force_yes=force_yes,
    ):
        warn("跳过字幕生成能力（可在能力面板随时安装）")
        return False

    try:
        say("  正在安装 faster-whisper（PyAV 自带 FFmpeg，无需另外安装）…")
        subprocess.check_call(
            [sys.executable, "-m", "pip", "install", "faster-whisper"])
    except Exception as e:  # noqa: BLE001
        warn(f"faster-whisper 安装失败: {e}")
        return False

    try:
        sys.path.insert(0, str(ROOT / "installer"))
        from fetch_optional_tools import fetch_whisper_model  # noqa: WPS433
        fetch_whisper_model()
    except Exception as e:  # noqa: BLE001
        warn(f"模型预置失败: {e}")

    if _asr_ready():
        ok("字幕生成能力安装完成（模型已内置，可离线转写）")
        return True
    warn("库已装但模型未就绪：首次转写会联网下载；离线环境请手动预置模型到 tools/faster-whisper/models/")
    return False


def step_doc(force_yes=False):
    """安装文档转换能力：只装内置转换器所需切片，绝不装 [all]（避免云能力依赖）。"""
    say(f"{C_CYAN}[能力 4/5] 文档转换引擎 markitdown（MIT，纯本地）{C_END}")
    if _doc_ready():
        ok("文档转换能力已就绪")
        return True
    if not confirm(
        "  将安装 markitdown 的 PDF/Word/PPT/Excel 切片（纯本地内置转换器，零外部 API），继续？",
        default=True,
        force_yes=force_yes,
    ):
        warn("跳过文档转换能力（可在能力面板随时安装）")
        return False
    try:
        subprocess.check_call([
            sys.executable, "-m", "pip", "install",
            "markitdown[pdf,docx,pptx,xlsx]",
        ])
    except Exception as e:  # noqa: BLE001
        warn(f"markitdown 安装失败: {e}")
        return False
    if _doc_ready():
        ok("文档转换能力安装完成（仅内置转换器，零外部 API）")
        return True
    warn("安装后仍无法导入 markitdown，请检查 pip 输出")
    return False


def step_ocr(force_yes=False):
    """安装图片 OCR：模型随 pip 包内置，国内镜像源，零外部 API、零常驻服务。"""
    say(f"{C_CYAN}[能力 5/5] 图片 OCR 引擎 RapidOCR（Apache-2.0，模型随包）{C_END}")
    if _ocr_ready():
        ok("图片 OCR 能力已就绪")
        return True
    if not confirm(
        "  将安装 rapidocr + onnxruntime（模型约 27MB 随 whl 内置，走清华源），继续？",
        default=True,
        force_yes=force_yes,
    ):
        warn("跳过图片 OCR 能力（可在能力面板随时安装）")
        return False
    try:
        subprocess.check_call([
            sys.executable, "-m", "pip", "install",
            "rapidocr", "onnxruntime",
            "-i", "https://pypi.tuna.tsinghua.edu.cn/simple/",
        ])
    except Exception as e:  # noqa: BLE001
        warn(f"RapidOCR 安装失败: {e}")
        return False
    if _ocr_ready():
        ok("图片 OCR 能力安装完成（模型随包，纯本地零外部 API）")
        return True
    warn("安装后仍无法导入 rapidocr / onnxruntime，请检查 pip 输出")
    return False


def step_enhance_pack(force_yes=False):
    """下载本地 AI 增强包（小安装包 + 二次下载策略）。

    下载源分层：GitHub Release → ModelScope 魔搭 → 我们服务器兜底
    （大文件外包给免费 CDN，减少自有服务器压力，见 fetch_enhance_pack.py）。
    """
    say(f"{C_CYAN}[增强] 本地 AI 增强包（本地OCR/本地大模型插件依赖，二次下载）{C_END}")
    try:
        import fetch_enhance_pack
    except Exception as e:  # noqa: BLE001
        warn(f"增强包安装模块缺失（{e}），跳过")
        return False
    if fetch_enhance_pack.enhance_ready(ROOT):
        ok("本地 AI 增强包已就绪")
        return True
    if not confirm(
        "  将下载增强包（约 700 MB，含本地 OCR/本地大模型插件依赖，装完完全离线），继续？",
        default=True,
        force_yes=force_yes,
    ):
        warn("跳过增强包（可在能力面板随时安装）")
        return False
    return fetch_enhance_pack.install_enhance_pack(ROOT, force_yes=True)


def main():
    parser = argparse.ArgumentParser(description="智办 一键环境搭建器")
    parser.add_argument("--yes", action="store_true", help="全自动模式，所有步骤默认确认")
    parser.add_argument("--check", action="store_true", help="只检测环境，不安装任何东西")
    parser.add_argument("--capcut", action="store_true", help="只安装剪映草稿能力（供 GUI 一键安装调用）")
    parser.add_argument("--tts", action="store_true", help="只引导安装声音克隆能力（供 GUI 调用）")
    parser.add_argument("--asr", action="store_true", help="只安装字幕生成能力（供 GUI 一键安装调用）")
    parser.add_argument("--doc", action="store_true", help="只安装文档转换能力（供 GUI 一键安装调用）")
    parser.add_argument("--ocr", action="store_true", help="只安装图片 OCR 能力（供 GUI 一键安装调用）")
    parser.add_argument("--enhance-pack", action="store_true", help="只下载本地 AI 增强包（供 GUI 一键安装调用）")
    parser.add_argument("--workflow", action="store_true", help="只安装可选工作流依赖（langgraph，供 GUI 一键安装调用）")
    args = parser.parse_args()

    say(f"{C_BOLD}欢迎使用 智办 一键环境搭建器{C_END}", C_CYAN)
    say(f"  项目目录: {ROOT}")
    say("  全程只需确认，不需要手动输入命令。\n")

    env = EnvReport()
    detect(env)
    env.print()

    if args.check:
        say("检测完成（--check 模式，未修改任何内容）")
        sys.exit(0 if env.all_ok else 1)

    # GUI 一键安装：精准执行单个能力，不触碰核心环境
    if args.capcut:
        ok_flag = step_capcut(True)
        say("剪映草稿能力安装" + ("完成" if ok_flag else "未完成"))
        sys.exit(0 if ok_flag else 1)
    if args.tts:
        ok_flag = step_tts(True)
        say("声音克隆能力引导" + ("完成" if ok_flag else "未完成"))
        sys.exit(0 if ok_flag else 1)
    if args.asr:
        ok_flag = step_asr(True)
        say("字幕生成能力安装" + ("完成" if ok_flag else "未完成"))
        sys.exit(0 if ok_flag else 1)
    if args.doc:
        ok_flag = step_doc(True)
        say("文档转换能力安装" + ("完成" if ok_flag else "未完成"))
        sys.exit(0 if ok_flag else 1)
    if args.ocr:
        ok_flag = step_ocr(True)
        say("图片 OCR 能力安装" + ("完成" if ok_flag else "未完成"))
        sys.exit(0 if ok_flag else 1)
    if args.enhance_pack:
        ok_flag = step_enhance_pack(True)
        say("本地 AI 增强包安装" + ("完成" if ok_flag else "未完成"))
        sys.exit(0 if ok_flag else 1)
    if args.workflow:
        ok_flag = step_workflow(True)
        say("可选工作流依赖安装" + ("完成" if ok_flag else "未完成"))
        sys.exit(0 if ok_flag else 1)

    if not env.python_ok:
        fail("Python 环境异常，无法继续")
        sys.exit(1)

    if env.all_ok:
        say(f"{C_GREEN}环境已全部就绪，直接运行 python main.py 即可开始！{C_END}")
        sys.exit(0)

    say(f"{C_BOLD}开始自动安装缺失组件…{C_END}", C_CYAN)
    results = []
    results.append(("依赖包", step_deps(args.yes)))
    results.append(("Ollama", step_ollama(args.yes)))
    results.append(("模型", step_model(args.yes)))
    results.append(("浏览器内核", step_playwright(args.yes)))
    results.append(("WebView2 Runtime", step_webview2(args.yes)))
    step_git(args.yes)

    print()
    say(f"{C_BOLD}===== 安装结果 ====={C_END}")
    for name, r in results:
        say(f"  {name:<10}: {'成功' if r else '跳过/失败'}", C_GREEN if r else C_YELLOW)
    ok("全部完成！")
    say("启动方式：在项目目录运行  python main.py")
    say("（如需打包成免安装 exe，运行  python -m PyInstaller installer/ooa.spec）")


if __name__ == "__main__":
    main()
