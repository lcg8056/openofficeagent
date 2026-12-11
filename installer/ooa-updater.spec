# -*- mode: python ; coding: utf-8 -*-
"""独立升级器打包配置（2026-12-11）。

与主程序 ooa.spec 分离：本 exe 只带标准库 + cryptography + 验签公钥，
体积目标 < 20 MB，退出后 detached 运行，不依赖 PyQt/WebEngine。

🔴 2026-12-11 发包前修复：改为 onefile（自包含）。
    旧 onedir 产物被 build.bat 只复制 exe 到安装目录，helper 自复制到 %TEMP%
    时又没有 _internal/python312.dll → 弹 "Failed to load Python DLL" 永久阻塞。
    onefile 后单 exe 即可在任意目录启动，_self_relocate 才真正成立。
"""
from pathlib import Path

root = Path(SPECPATH).resolve().parent
pub = root / "installer" / "update_public_key.pem"
if not pub.is_file():
    raise RuntimeError("缺 installer/update_public_key.pem，拒绝打包升级器")

a = Analysis(
    [str(root / "installer" / "updater_main.py")],
    pathex=[str(root)],
    binaries=[],
    datas=[(str(pub), "installer")],
    hiddenimports=["cryptography.hazmat.bindings._rust"],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=["PyQt6", "PySide6", "numpy", "cv2", "onnxruntime", "playwright", "scrapy"],
    noarchive=False,
)
pyz = PYZ(a.pure)
exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.datas,
    [],
    name="ooa-updater",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=False,
    icon=str(root / "ui" / "icons" / "oab.ico"),
)
