# -*- coding: utf-8 -*-
"""
本地 AI 增强包：构建机打包器
============================
把主安装包瘦身掉的可选 AI 依赖（torch/easyocr/transformers/whisper 等）
打成 ooa-enhance-pack-vX.zip，供安装器/能力面板二次下载（小安装包策略）。

流程：
  1. pip download easyocr/transformers/sentence-transformers
     （Windows PyPI 的 torch 即 CPU 版 ~200MB，依赖自动解析；--only-binary 全轮子免编译）
  2. pip wheel openai-whisper --no-deps（PyPI 只有 sdist，需本机构建轮子）
  3. 解压全部 wheels 合并到 staging（处理 *.data/purelib|platlib 归位）
  4. 写 pack.json（包版本 / Python 大版本 tag / 包清单）
  5. zip（压缩等级 9）+ SHA256 → installer/dist_enhance/

产物发布（分层策略 L2）：
  - GitHub Release：lcg8056/openofficeagent，tag = enhance-pack-vX，
    附件 = zip + zip.sha256
  - ModelScope 魔搭镜像：lcg8056/ooa-enhance-pack 仓库 master 分支
  - 我们的服务器只做兜底（大文件不占自家带宽）

🔴 构建机的 Python 大版本必须与主程序打包所用 Python 一致
   （wheel 里的 .pyd 按大版本编译，运行端会核对 python_tag，不一致拒装）。
   项目约定用 .venv：h:/ooa/.venv/Scripts/python.exe installer/build_enhance_pack.py

仅构建机使用，绝不进用户安装包（不入 INSTALLER_FILE_WHITELIST）。
"""
import argparse
import hashlib
import json
import shutil
import subprocess
import sys
import time
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT_DIR = ROOT / "installer" / "dist_enhance"
WORK_DIR = ROOT / "build" / "enhance_pack"
WHEELS_DIR = WORK_DIR / "wheels"
PAYLOAD_DIR = WORK_DIR / "payload"

PACK_VERSION = "1.0.0"

# 直接声明的顶层包；torch/torchvision 等由依赖解析自动带上（Windows PyPI = CPU 版）
PIP_PACKAGES = ["easyocr", "transformers", "sentence-transformers"]
# PyPI 只有 sdist 的包：用 pip wheel 本机构建（纯 Python，无编译负担）
SDIST_PACKAGES = ["openai-whisper"]


def _run(cmd) -> int:
    print(f"[cmd] {' '.join(str(c) for c in cmd)}", flush=True)
    return subprocess.run([str(c) for c in cmd]).returncode


def _py_tag() -> str:
    return f"{sys.version_info.major}.{sys.version_info.minor}"


# ---------------------------------------------------------------------------
# 1) 收集 wheels
# ---------------------------------------------------------------------------
def step_download_wheels() -> bool:
    """pip download 二进制轮子 + pip wheel 构建 sdist 包。已缓存则跳过。"""
    have_cached = WHEELS_DIR.exists() and any(WHEELS_DIR.glob("*.whl"))
    if have_cached and not FORCE_REBUILD:
        print(f"[skip] wheels 已缓存于 {WHEELS_DIR}（--force 重新下载）")
        return True

    WHEELS_DIR.mkdir(parents=True, exist_ok=True)
    rc = _run([
        sys.executable, "-m", "pip", "download", *PIP_PACKAGES,
        "-d", WHEELS_DIR, "--only-binary=:all:",
    ])
    if rc != 0:
        print("[FAIL] pip download 失败，检查网络后重试")
        return False

    for pkg in SDIST_PACKAGES:
        rc = _run([
            sys.executable, "-m", "pip", "wheel", pkg,
            "-w", WHEELS_DIR, "--no-deps",
        ])
        if rc != 0:
            # 非致命：增强包缺 whisper 只影响语音插件，OCR/本地大模型插件不受影响
            print(f"[WARN] {pkg} wheel 构建失败，增强包将不含它（对应插件保持未安装提示）")
    return True


# ---------------------------------------------------------------------------
# 2) wheels → payload（模块根）
# ---------------------------------------------------------------------------
def _merge_data_dirs(sp_dir: Path):
    """wheel 内 {name}.data/purelib|platlib|data 归位到模块根，scripts 丢弃。"""
    for data_root in list(sp_dir.glob("*.data")):
        for sub in ("purelib", "platlib", "data"):
            src = data_root / sub
            if not src.is_dir():
                continue
            for item in src.iterdir():
                target = sp_dir / item.name
                if item.is_dir():
                    if target.exists():
                        shutil.rmtree(target, ignore_errors=True)
                    shutil.move(str(item), str(target))
                else:
                    shutil.copy2(item, target)
        shutil.rmtree(data_root, ignore_errors=True)


def step_build_payload() -> list:
    """解压全部 wheels 到 PAYLOAD_DIR，写 pack.json，返回包清单。"""
    if PAYLOAD_DIR.exists():
        shutil.rmtree(PAYLOAD_DIR, ignore_errors=True)
    PAYLOAD_DIR.mkdir(parents=True, exist_ok=True)

    packages = []
    wheels = sorted(WHEELS_DIR.glob("*.whl"))
    if not wheels:
        print("[FAIL] 无可用 wheel")
        sys.exit(1)
    for whl in wheels:
        name_ver = whl.name.split("-")[:2]
        print(f"  解压 {whl.name}")
        with zipfile.ZipFile(whl) as zf:
            zf.extractall(PAYLOAD_DIR)
        packages.append({
            "name": name_ver[0].replace("_", "-"),
            "version": name_ver[1] if len(name_ver) > 1 else "",
            "file": whl.name,
        })
    _merge_data_dirs(PAYLOAD_DIR)

    pack_json = {
        "pack_version": PACK_VERSION,
        "python_tag": _py_tag(),
        "created_at": time.strftime("%Y-%m-%d %H:%M:%S"),
        "app_compat": ">=1.0.1",
        "packages": packages,
    }
    (PAYLOAD_DIR / "pack.json").write_text(
        json.dumps(pack_json, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print(f"[OK] payload 就绪：{len(packages)} 个包，python_tag={_py_tag()}")
    return packages


# ---------------------------------------------------------------------------
# 3) payload → zip + SHA256
# ---------------------------------------------------------------------------
def step_zip() -> Path:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    out = OUT_DIR / f"ooa-enhance-pack-v{PACK_VERSION}.zip"
    if out.exists():
        out.unlink()
    print(f"[zip] {out}")
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as zf:
        for path in sorted(PAYLOAD_DIR.rglob("*")):
            if path.is_file():
                zf.write(path, path.relative_to(PAYLOAD_DIR).as_posix())

    h = hashlib.sha256()
    with open(out, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    sha = h.hexdigest()
    (OUT_DIR / (out.name + ".sha256")).write_text(f"{sha}  {out.name}\n", encoding="utf-8")

    size_mb = out.stat().st_size >> 20
    print(f"[DONE] {out.name}  {size_mb} MB  sha256={sha}")
    print("  发布：GitHub Release tag=enhance-pack-v"
          f"{PACK_VERSION}（zip + .sha256 一起传）+ ModelScope 镜像 + 服务器兜底")
    return out


def main():
    global FORCE_REBUILD
    parser = argparse.ArgumentParser(description="构建本地 AI 增强包")
    parser.add_argument("--force", action="store_true", help="清缓存重新 pip download")
    args = parser.parse_args()
    FORCE_REBUILD = args.force

    if not step_download_wheels():
        sys.exit(1)
    step_build_payload()
    step_zip()


if __name__ == "__main__":
    main()
