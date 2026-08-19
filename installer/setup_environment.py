# -*- coding: utf-8 -*-
"""
Open Office Agent 一键环境搭建器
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
        say(f"  💡 检测到电脑配置（内存/磁盘），推荐本地模型: {RECOMMENDED_MODEL}", C_CYAN)
    return RECOMMENDED_MODEL

# Ollama 官方 Windows 安装器（开源项目 ollama/ollama 发布页产物）
OLLAMA_INSTALLER_URL = "https://github.com/ollama/ollama/releases/latest/download/OllamaSetup.exe"
OLLAMA_INSTALLER = "OllamaSetup.exe"

# Playwright 浏览器（开源项目 microsoft/playwright）
PLAYWRIGHT_BROWSERS = "chromium"

C_GREEN = "\033[92m"
C_YELLOW = "\033[93m"
C_RED = "\033[91m"
C_CYAN = "\033[96m"
C_BOLD = "\033[1m"
C_END = "\033[0m"


def say(msg, color=""):
    print(f"{color}{msg}{C_END}" if color else msg, flush=True)


def ok(msg):
    say(f"  ✔ {msg}", C_GREEN)


def warn(msg):
    say(f"  ! {msg}", C_YELLOW)


def fail(msg):
    say(f"  ✘ {msg}", C_RED)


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

    @property
    def all_ok(self):
        return (
            self.deps_ok
            and self.ollama_ok
            and self.model_installed
            and self.playwright_ok
        )

    def print(self):
        print()
        say(f"{C_BOLD}===== Open Office Agent 环境检测报告 ====={C_END}")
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

    # 5) git
    env.git = which("git")
    return env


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


def _download(url: str, dest: Path, label: str) -> bool:
    """带进度条下载。"""
    say(f"  下载 {label} …")
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "OpenOfficeAgent-Setup/1.0"})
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
    say(f"  🇨🇳 使用国内镜像（ModelScope 魔搭）下载 {model}（约 {size_gb} GB，阿里云 CDN 加速）…")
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


def step_git(force_yes=False):
    """git 检测（可选，仅提示）。"""
    if which("git"):
        return
    say(f"{C_CYAN}[可选] 版本管理工具 Git{C_END}")
    warn("未检测到 Git（用于市场插件/技能仓库管理，可选项）")


# ---------------------------------------------------------------------------
# 主流程
# ---------------------------------------------------------------------------
def main():
    parser = argparse.ArgumentParser(description="Open Office Agent 一键环境搭建器")
    parser.add_argument("--yes", action="store_true", help="全自动模式，所有步骤默认确认")
    parser.add_argument("--check", action="store_true", help="只检测环境，不安装任何东西")
    args = parser.parse_args()

    say(f"{C_BOLD}欢迎使用 Open Office Agent 一键环境搭建器{C_END}", C_CYAN)
    say(f"  项目目录: {ROOT}")
    say("  全程只需确认，不需要手动输入命令。\n")

    env = EnvReport()
    detect(env)
    env.print()

    if args.check:
        say("检测完成（--check 模式，未修改任何内容）")
        sys.exit(0 if env.all_ok else 1)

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
