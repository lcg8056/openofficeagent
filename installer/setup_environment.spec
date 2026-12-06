# -*- mode: python ; coding: utf-8 -*-
"""
一键环境搭建器（轻量独立 spec）
================================
从 installer/ooa.spec 拆出，原因：两个 Analysis 放同一 spec 时，PyInstaller 进程级
模块图缓存会让轻量工具（仅用标准库）也全量分析主程序的 torch/transformers，
实测多耗 1 小时以上。独立 spec + 独立进程后秒级完成。

setup_environment.py 只 import 标准库（argparse/ctypes/os/shutil/subprocess/
sys/tempfile/time/urllib/pathlib），无任何第三方依赖。

构建：python -m PyInstaller installer/setup_environment.spec --noconfirm
产物：dist/setup_environment.exe
"""
from pathlib import Path

ROOT = Path(SPECPATH).resolve().parent

a = Analysis(
    [str(ROOT / "installer" / "setup_environment.py")],
    pathex=[str(ROOT / "installer")],   # 只给脚本所在目录，不给项目根，避免扫描主程序依赖
    binaries=[],
    datas=[],
    hiddenimports=[],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=["torch", "transformers", "scipy", "chromadb", "PyQt6"],
    noarchive=False,
)
pyz = PYZ(a.pure)
exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.datas,
    name="setup_environment",
    debug=False,
    strip=False,
    upx=True,
    console=True,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
)
