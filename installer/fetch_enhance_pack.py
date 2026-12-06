# -*- coding: utf-8 -*-
"""
本地 AI 增强包：运行端下载 / 校验 / 安装
====================================
小安装包 + 二次下载策略（2026-12-06 用户拍板）：
主安装包只含核心功能（rapidocr OCR + PyQt + playwright），torch/easyocr/
transformers/whisper 等重依赖被瘦身为可选"增强包"，安装时或事后按需下载。

下载源四级分层（减少自有服务器压力）：
  L1 主程序/升级包        → 我们的服务器
  L2 自制大包（本增强包）  → GitHub Release 为主 + ModelScope 魔搭镜像 + 服务器兜底
  L3 稳定第三方            → 各自官方渠道（Ollama/Playwright/capcut，见 setup_environment.py）
  L4 开源插件              → 各上游公开 GitHub 仓库

安全设计：
  - 每个下载源都带 SHA256 校验（.sha256 旁挂文件或 OOA_ENHANCE_PACK_SHA256 强制指定）；
  - 解压白名单：拒绝绝对路径 / .. 穿越 / 盘符，防恶意压缩包；
  - 安装前核对 pack.json 的 python_tag 与当前解释器大版本（二进制 .pyd 不兼容即拒装）；
  - 磁盘剩余空间预检（解压后体积约为压缩包 2.5 倍）。

产物布局（安装后）：
  <app>/extensions/site-packages/     # 增强包模块（主程序启动时 sys.path.append）
  <app>/extensions/site-packages/manifest.json   # 安装元数据（版本/来源/时间/SHA256）

零依赖：仅 Python 标准库；setup_environment.exe 经 PyInstaller pathex 一并打包本模块。
"""
import argparse
import hashlib
import json
import os
import shutil
import sys
import tempfile
import time
import urllib.request
import zipfile
from pathlib import Path

# ---------------------------------------------------------------------------
# 常量（发布渠道）
# ---------------------------------------------------------------------------
ENHANCE_PACK_VERSION = "1.0.0"
PACK_FILENAME = f"ooa-enhance-pack-v{ENHANCE_PACK_VERSION}.zip"

# L2 主源：GitHub Release（与 capcut 同款 URL 模式，免费带宽、不限流量）
GITHUB_RELEASE_URL = (
    "https://github.com/lcg8056/openofficeagent/releases/download/"
    f"enhance-pack-v{ENHANCE_PACK_VERSION}/{PACK_FILENAME}"
)
# L2 国内镜像：ModelScope 魔搭（阿里云 CDN，国内速度快）
MODELSCOPE_URL = (
    "https://modelscope.cn/models/lcg8056/ooa-enhance-pack/resolve/master/"
    f"{PACK_FILENAME}"
)
# L2 最后兜底：我们自己的服务器（只挂小文件与大包兜底，主力流量走 GitHub/魔搭）。
# 🔴 域名为占位：运维确认正式下载域名后改这里即可（或用环境变量覆盖，无需改代码）。
SERVER_FALLBACK_URL = (
    f"https://download.openofficeagent.com/ooa/packs/{PACK_FILENAME}"
)


def _log(msg, end="\n"):
    print(msg, end=end, flush=True)


def _ok(msg):
    _log(f"  ✔ {msg}")


def _warn(msg):
    _log(f"  ! {msg}")


def _fail(msg):
    _log(f"  ✘ {msg}")


# ---------------------------------------------------------------------------
# 路径与就绪探测
# ---------------------------------------------------------------------------
def pack_dir(root) -> Path:
    """增强包模块目录：<root>/extensions/site-packages。"""
    return Path(root) / "extensions" / "site-packages"


def enhance_ready(root) -> bool:
    """增强包已安装：manifest 存在且核心模块 easyocr 已就位。"""
    d = pack_dir(root)
    return (d / "manifest.json").is_file() and (d / "easyocr" / "__init__.py").is_file()


# ---------------------------------------------------------------------------
# 下载源候选链
# ---------------------------------------------------------------------------
def _candidate_urls():
    """按分层策略返回候选下载源（顺序尝试，第一个可用者胜出）。

    环境变量 OOA_ENHANCE_PACK_URL 优先（运维可临时切换源，无需改代码）。
    """
    urls = []
    env_url = os.environ.get("OOA_ENHANCE_PACK_URL", "").strip()
    if env_url:
        urls.append(("env", env_url))
    urls.append(("github", GITHUB_RELEASE_URL))
    urls.append(("modelscope", MODELSCOPE_URL))
    urls.append(("server", SERVER_FALLBACK_URL))
    return urls


def _fetch_expected_sha256() -> str:
    """取增强包 SHA256：环境变量强制指定 > 各源 .sha256 旁挂文件。"""
    env_sha = os.environ.get("OOA_ENHANCE_PACK_SHA256", "").strip().lower()
    if len(env_sha) == 64:
        return env_sha
    for _, url in _candidate_urls():
        try:
            req = urllib.request.Request(
                url + ".sha256", headers={"User-Agent": "OpenOfficeAgent-Setup/1.0"}
            )
            with urllib.request.urlopen(req, timeout=60) as resp:
                text = resp.read().decode("utf-8", errors="replace")
            for line in text.splitlines():
                parts = line.strip().split()
                if parts and len(parts[0]) == 64:
                    return parts[0].lower()
        except Exception:  # noqa: BLE001 - 该源无旁挂校验文件则试下一个
            continue
    return ""


def _download(url: str, dest: Path, label: str) -> bool:
    """带进度条下载（1MB 分块）。"""
    req = urllib.request.Request(
        url, headers={"User-Agent": "OpenOfficeAgent-Setup/1.0"}
    )
    with urllib.request.urlopen(req, timeout=120) as resp, open(dest, "wb") as f:
        total = int(resp.headers.get("Content-Length", 0) or 0)
        got = 0
        while True:
            chunk = resp.read(1 << 20)
            if not chunk:
                break
            f.write(chunk)
            got += len(chunk)
            if total:
                _log(
                    f"\r  {label}: {got * 100 // total}% "
                    f"({got >> 20} MB / {total >> 20} MB)",
                    end="",
                )
    _log("")
    return True


def _disk_free_gb(path: Path) -> float:
    try:
        return shutil.disk_usage(str(path)).free / (1024 ** 3)
    except Exception:  # noqa: BLE001
        return 0.0


# ---------------------------------------------------------------------------
# 安装主流程
# ---------------------------------------------------------------------------
def install_enhance_pack(root, force_yes: bool = False) -> bool:
    """下载并安装增强包到 <root>/extensions/site-packages。成功返回 True。"""
    root = Path(root)
    dest_dir = pack_dir(root)
    tmp_zip = Path(tempfile.gettempdir()) / PACK_FILENAME
    try:
        tmp_zip.unlink(missing_ok=True)
    except OSError:
        pass

    # 1) 逐源尝试下载（分层候选链）
    downloaded_from = ""
    for source, url in _candidate_urls():
        _log(f"  下载源[{source}]：{url}")
        try:
            _download(url, tmp_zip, PACK_FILENAME)
            downloaded_from = source
            break
        except Exception as e:  # noqa: BLE001
            _fail(f"源[{source}]不可用：{e}")
    if not downloaded_from:
        _fail("所有下载源均不可用，请检查网络后重试")
        return False

    # 2) SHA256 校验（防损坏/篡改）
    expected = _fetch_expected_sha256()
    if expected:
        h = hashlib.sha256()
        with open(tmp_zip, "rb") as f:
            for chunk in iter(lambda: f.read(1 << 20), b""):
                h.update(chunk)
        if h.hexdigest().lower() != expected:
            _fail("增强包 SHA256 校验失败（损坏或被篡改），已放弃安装")
            try:
                tmp_zip.unlink(missing_ok=True)
            except OSError:
                pass
            return False
        _ok("SHA256 校验通过")
    else:
        _warn("未获取到校验文件，跳过 SHA256 校验（建议配置 .sha256 旁挂文件）")

    # 3) 读取 pack.json：Python 版本兼容性检查（.pyd 二进制按大版本编译）
    py_tag = ""
    try:
        with zipfile.ZipFile(tmp_zip) as zf:
            pj = json.loads(zf.read("pack.json").decode("utf-8"))
            py_tag = str(pj.get("python_tag") or "")
    except KeyError:
        pj = {}
        _warn("压缩包缺少 pack.json（旧格式），跳过版本核对")
    except Exception as e:  # noqa: BLE001
        _fail(f"压缩包损坏，无法读取：{e}")
        return False
    cur_tag = f"{sys.version_info.major}.{sys.version_info.minor}"
    if py_tag and py_tag != cur_tag:
        _fail(f"增强包 Python 版本不匹配（包={py_tag}，当前={cur_tag}），拒绝安装")
        return False

    # 4) 白名单校验成员路径（防穿越/绝对路径/盘符）
    with zipfile.ZipFile(tmp_zip) as zf:
        for member in zf.namelist():
            p = Path(member)
            bad = (
                member.startswith("/")
                or "\\" in member
                or ".." in p.parts
                or (len(member) > 1 and member[1] == ":")
            )
            if bad:
                _fail(f"压缩包含非法路径：{member}，已放弃安装")
                return False

        # 5) 磁盘剩余预检（解压后约为压缩包 2.5 倍，另留 512MB 余量）
        zip_mb = tmp_zip.stat().st_size >> 20
        need_gb = zip_mb * 2.5 / 1024 + 0.5
        free_gb = _disk_free_gb(dest_dir if dest_dir.drive else Path(tempfile.gettempdir()))
        if free_gb and free_gb < need_gb:
            _fail(f"磁盘剩余 {free_gb:.1f}GB，安装增强包约需 {need_gb:.1f}GB，空间不足")
            return False

        # 6) 解压安装
        _log(f"  正在解压到 {dest_dir} …")
        dest_dir.mkdir(parents=True, exist_ok=True)
        zf.extractall(dest_dir)

    # 7) 写 manifest.json（主程序启动引导据此挂载 sys.path）
    manifest = dict(pj)
    manifest.setdefault("pack_version", ENHANCE_PACK_VERSION)
    manifest["python_tag"] = py_tag or cur_tag
    manifest["installed_at"] = time.strftime("%Y-%m-%d %H:%M:%S")
    manifest["installed_from"] = downloaded_from
    manifest["sha256"] = expected
    (dest_dir / "manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8"
    )

    try:
        tmp_zip.unlink(missing_ok=True)
    except OSError:
        pass
    _ok("本地 AI 增强包安装完成（重启主程序后生效）")
    return True


# ---------------------------------------------------------------------------
# CLI（独立运行：python installer/fetch_enhance_pack.py [--check|--yes]）
# ---------------------------------------------------------------------------
def main():
    parser = argparse.ArgumentParser(description="本地 AI 增强包下载安装器")
    parser.add_argument("--check", action="store_true", help="只检测是否已安装")
    parser.add_argument("--yes", action="store_true", help="免确认直接安装")
    args = parser.parse_args()

    if getattr(sys, "frozen", False):
        root = Path(sys.executable).resolve().parent
    else:
        root = Path(__file__).resolve().parent.parent

    if enhance_ready(root):
        _log("本地 AI 增强包已就绪")
        sys.exit(0)
    if args.check:
        _log("本地 AI 增强包未安装")
        sys.exit(1)
    _log(f"{C_BOLD}开始安装本地 AI 增强包（小安装包 + 二次下载）{C_END}")
    sys.exit(0 if install_enhance_pack(root, force_yes=args.yes) else 1)


C_BOLD = "\033[1m"
C_END = "\033[0m"


if __name__ == "__main__":
    main()
