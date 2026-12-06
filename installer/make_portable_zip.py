# -*- coding: utf-8 -*-
"""把 PyInstaller 目录产物打成免安装便携版 zip。

用法：python installer/make_portable_zip.py [version]
输出：installer/Output/OpenOfficeAgent-Win64-<version>.zip

背景：README/quickstart 承诺了「免安装便携版 zip」，但原 build.bat 只产出
Inno Setup 的 exe，zip 从不生成——用户照文档找 zip 永远找不到。本脚本补上这一环，
且不依赖 Inno Setup，任何有 PyInstaller 产物的环境都能产出可下载包。
"""
from __future__ import annotations

import sys
import time
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "dist" / "OpenOfficeAgent"
OUT_DIR = ROOT / "installer" / "Output"
VERSION = sys.argv[1] if len(sys.argv) > 1 else "1.0.1"


def main() -> int:
    if not (SRC / "OpenOfficeAgent.exe").is_file():
        print(f"[FAIL] 缺少 PyInstaller 产物: {SRC / 'OpenOfficeAgent.exe'}")
        print("       请先运行: .venv\\Scripts\\python.exe -m PyInstaller installer/ooa.spec --noconfirm")
        return 1
    # 🔴 防"假包"：PyInstaller COLLECT 失败时旧 dist 仍在，若机械打包会产出
    # 名为新版本、实为旧代码的包（2026-12-05 实测踩坑）。三重校验缺一不可。
    exe_age_h = (time.time() - (SRC / "OpenOfficeAgent.exe").stat().st_mtime) / 3600
    if exe_age_h > 2:
        print(f"[FAIL] dist 产物已过期 {exe_age_h:.1f} 小时，拒绝打包（可能是上次构建残留）")
        print("       请重新运行 PyInstaller 并确认 exit=0 后再打包")
        return 1
    notes = list(SRC.rglob("RELEASE_NOTES.md"))
    if not notes or VERSION not in notes[0].read_text(
            encoding="utf-8", errors="replace").splitlines()[0]:
        print(f"[FAIL] 包内 RELEASE_NOTES.md 版本不是 {VERSION}，拒绝打包旧代码")
        return 1
    if not list(SRC.rglob("update_public_key.pem")):
        print("[FAIL] 包内缺少升级验签公钥 update_public_key.pem，拒绝打包")
        return 1
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    zip_path = OUT_DIR / f"OpenOfficeAgent-Win64-{VERSION}.zip"
    count = 0
    with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED, compresslevel=6) as zf:
        for p in sorted(SRC.rglob("*")):
            if p.is_file():
                zf.write(p, p.relative_to(SRC.parent))
                count += 1
    size = zip_path.stat().st_size
    print(f"[OK] 便携版已生成: {zip_path}")
    print(f"     文件数={count}  大小={size:,} bytes ({size/1024/1024:.1f} MB)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
