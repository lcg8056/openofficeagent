# -*- coding: utf-8 -*-
"""
构建前预下载可选能力工具（capcut-cli 便携包）到 tools/。
目的是让安装包"装了就能用"——用户无需自己装 Node 或下载 CLI。

设计原则：
- 失败不阻断构建（网络不通时仍能出包，能力面板会显示"一键安装"引导）；
- SHA256 校验，防损坏/篡改；
- 仅标准库，任何 Python 3.10+ 可跑。

用法：python installer/fetch_optional_tools.py
退出码：0=工具已就绪或明确跳过；1=下载失败（但 build.bat 不因此中断）
"""
import hashlib
import shutil
import sys
import tempfile
import urllib.request
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TOOLS = ROOT / "tools"
CAPCUT_VERSION = "0.38.0"
CAPCUT_ZIP = f"capcut-cli-v{CAPCUT_VERSION}-win-x64.zip"
CAPCUT_URL = (
    f"https://github.com/renezander030/capcut-cli/releases/download/"
    f"v{CAPCUT_VERSION}/{CAPCUT_ZIP}"
)
CAPCUT_SHA_URL = CAPCUT_URL + ".sha256"

# 字幕能力：faster-whisper 的 CTranslate2 模型（MIT 代码 + MIT 权重）
# 🔴 上游 README 明确：PyAV 已捆绑 FFmpeg，无需系统安装 ffmpeg；
# 真正需要预置的是模型——按模型名加载会联网从 HuggingFace 下载。
WHISPER_MODEL = "small"
WHISPER_REPO = f"Systran/faster-whisper-{WHISPER_MODEL}"
WHISPER_BASE = f"https://huggingface.co/{WHISPER_REPO}/resolve/main"
WHISPER_REQUIRED = ("config.json", "model.bin", "tokenizer.json")
WHISPER_OPTIONAL = ("vocabulary.txt", "vocabulary.json", "preprocessor_config.json")


def _log(msg):
    print(msg, flush=True)


def _sha_ok(path: Path, expected_hex: str) -> bool:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest().lower() == expected_hex.lower()


def capcut_ready() -> bool:
    dest = TOOLS / "capcut-cli"
    for rel in ("capcut.cmd", "capcut", "capcut-cli/capcut.cmd"):
        if (dest / rel).is_file():
            return True
    return False


def fetch_capcut() -> bool:
    if capcut_ready():
        _log(f"  [OK] capcut-cli 便携包已在 tools/，跳过下载")
        return True
    _log(f"  下载 capcut-cli v{CAPCUT_VERSION} 官方便携包（约 33MB）…")
    tmp = Path(tempfile.gettempdir()) / CAPCUT_ZIP
    try:
        req = urllib.request.Request(CAPCUT_URL, headers={"User-Agent": "OOA-Build/1.0"})
        with urllib.request.urlopen(req, timeout=180) as resp, open(tmp, "wb") as f:
            total = int(resp.headers.get("Content-Length", 0))
            got = 0
            while True:
                chunk = resp.read(1 << 20)
                if not chunk:
                    break
                f.write(chunk)
                got += len(chunk)
                if total:
                    print(f"\r    {got * 100 // total}% ({got // (1 << 20)}MB)", end="", flush=True)
        print()

        # 校验
        try:
            sha_req = urllib.request.Request(CAPCUT_SHA_URL, headers={"User-Agent": "OOA-Build/1.0"})
            with urllib.request.urlopen(sha_req, timeout=60) as resp:
                line = resp.read().decode("utf-8", errors="replace").strip().splitlines()[0]
            expected = line.split()[0]
            if not _sha_ok(tmp, expected):
                _log("  [WARN] SHA256 不匹配，放弃内置（构建继续，用户可一键安装）")
                tmp.unlink(missing_ok=True)
                return False
        except Exception as e:  # noqa: BLE001
            _log(f"  [WARN] 无法校验 SHA256（{e}），仍解压使用")

        TOOLS.mkdir(parents=True, exist_ok=True)
        dest = TOOLS / "capcut-cli"
        with zipfile.ZipFile(tmp) as zf:
            for member in zf.namelist():
                if member.startswith("/") or ".." in Path(member).parts:
                    _log(f"  [WARN] 压缩包含非法路径 {member}，放弃内置")
                    return False
            zf.extractall(dest)
        # 规整子目录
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
        tmp.unlink(missing_ok=True)
        _log(f"  [OK] capcut-cli 已内置到 tools/capcut-cli/")
        return True
    except Exception as e:  # noqa: BLE001
        _log(f"  [WARN] 下载/解压失败（{e}），构建继续，用户可在能力面板一键安装")
        try:
            tmp.unlink(missing_ok=True)
        except OSError:
            pass
        return False


def whisper_model_ready() -> bool:
    dest = TOOLS / "faster-whisper" / "models" / WHISPER_MODEL
    return all((dest / n).is_file() and (dest / n).stat().st_size > 0
               for n in WHISPER_REQUIRED)


def fetch_whisper_model() -> bool:
    """预置 CTranslate2 模型到 tools/faster-whisper/models/small/，实现离线可用。"""
    if whisper_model_ready():
        _log("  [OK] faster-whisper small 模型已在 tools/，跳过下载")
        return True
    dest = TOOLS / "faster-whisper" / "models" / WHISPER_MODEL
    _log(f"  下载 faster-whisper small 模型（CTranslate2，约 480MB）…")
    try:
        dest.mkdir(parents=True, exist_ok=True)
        for name in WHISPER_REQUIRED + WHISPER_OPTIONAL:
            target = dest / name
            if target.is_file() and target.stat().st_size > 0:
                continue
            url = f"{WHISPER_BASE}/{name}"
            try:
                req = urllib.request.Request(url, headers={"User-Agent": "OOA-Build/1.0"})
                with urllib.request.urlopen(req, timeout=300) as resp, open(target, "wb") as f:
                    total = int(resp.headers.get("Content-Length", 0))
                    got = 0
                    while True:
                        chunk = resp.read(1 << 20)
                        if not chunk:
                            break
                        f.write(chunk)
                        got += len(chunk)
                        if total and name == "model.bin":
                            print(f"\r    model.bin {got * 100 // total}% ({got // (1 << 20)}MB)",
                                  end="", flush=True)
                    if name == "model.bin":
                        print()
                # 基本合理性校验：model.bin 至少 100MB，避免拿到 404 页面当模型
                if name == "model.bin" and target.stat().st_size < 100 * (1 << 20):
                    _log("  [WARN] model.bin 体积异常（<100MB），放弃内置")
                    target.unlink(missing_ok=True)
                    return False
            except Exception as e:  # noqa: BLE001
                target.unlink(missing_ok=True)
                if name in WHISPER_REQUIRED:
                    _log(f"  [WARN] 下载 {name} 失败（{e}），构建继续，用户可一键安装")
                    return False
                _log(f"  [WARN] 可选文件 {name} 下载失败，忽略")
        ok = whisper_model_ready()
        if ok:
            _log("  [OK] faster-whisper small 模型已内置到 tools/faster-whisper/models/")
        return ok
    except Exception as e:  # noqa: BLE001
        _log(f"  [WARN] 模型预置失败（{e}），构建继续，用户可在能力面板一键安装")
        return False


def main():
    _log("=== 预下载可选能力工具 ===")
    fetch_capcut()
    fetch_whisper_model()
    _log("=== 完成（失败不阻断构建） ===")
    sys.exit(0)  # 始终 0，绝不阻断构建


if __name__ == "__main__":
    main()
