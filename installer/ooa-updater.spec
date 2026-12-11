# -*- mode: python ; coding: utf-8 -*-
"""独立升级器打包配置（2026-12-11）。

与主程序 ooa.spec 分离：本 exe 只带标准库 + cryptography + 验签公钥，
体积目标 < 20 MB，退出后 detached 运行，不依赖 PyQt/WebEngine。

构建：
    .venv\\Scripts\\python.exe -m PyInstaller installer/ooa-updater.spec --noconfirm
产物：
    dist/ooa-updater/ooa-updater.exe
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
    pyz, a.scripts, [],
    exclude_binaries=True,
    name="ooa-updater",
    debug=False,
    console=False,
    strip=False,
    upx=False,
    icon=str(root / "ui" / "icons" / "oab.ico"),
)
coll = COLLECT(exe, a.binaries, a.datas, strip=False, upx=False,
               name="ooa-updater")
