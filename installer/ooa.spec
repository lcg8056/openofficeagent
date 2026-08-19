# -*- mode: python ; coding: utf-8 -*-
"""
Open Office Agent PyInstaller 打包配置
==================================
把整个应用（Python 解释器 + 全部依赖）打包成单个可执行文件，
用户无需安装 Python 即可运行。

构建命令（在项目根目录，使用项目 venv）：
    python -m PyInstaller installer/ooa.spec --noconfirm

产物：
    dist/OpenOfficeAgent/OpenOfficeAgent.exe        # 主程序（含全部依赖，Open Office Agent / OOA）
    dist/OpenOfficeAgent/data/                   # 配置/文档/插件/市场等运行时文件
    dist/OpenOfficeAgent/installer/setup_environment.exe  # 一键环境搭建器
安装包：installer/Output/OOA-Setup-x.x.x.exe（Inno Setup 编译）

提示：
  * PyQt6-WebEngine 体积较大，打包后目录约 300~500 MB 属正常。
  * 若要"单个 exe"，把 spec 中 COLLECT 换成 EXE(..., onefile 模式)，
    但 WebEngine 插件目录打包进单文件易出问题，推荐目录模式 + Inno Setup 封装。
"""
from pathlib import Path
from PyInstaller.utils.hooks import collect_data_files, collect_submodules

# 项目根目录（SPECPATH 是 PyInstaller 注入的 spec 所在目录）
ROOT = Path(SPECPATH).resolve().parent

# 需要随包携带的运行时数据目录
datas = [
    (str(ROOT / "docs"), "docs"),
    (str(ROOT / "plugins"), "plugins"),
    (str(ROOT / "market"), "market"),
    (str(ROOT / "admin"), "admin"),
    (str(ROOT / "community"), "community"),
    (str(ROOT / "ui"), "ui"),
    (str(ROOT / "core"), "core"),
    (str(ROOT / "sdk"), "sdk"),
    (str(ROOT / "installer"), "installer"),   # 一键环境搭建脚本（首次启动向导调用）
    (str(ROOT / "config.json"), "."),
    (str(ROOT / "requirements.txt"), "."),
    (str(ROOT / "README.md"), "."),
]

# 动态 import 的隐藏模块（插件按名字加载，PyInstaller 静态分析不到）
hiddenimports = [
    "pkg_resources",
    "plyer",
    "webview",
    # Flask 生态
    "flask_sqlalchemy",
    "flask_admin",
    "flask_login",
    "flask_wtf",
    "jinja2.ext.autoescape",
    # 浏览器自动化
    "playwright.sync_api",
    "browser_use",
    # 数据库
    "chromadb",
    "duckdb",
    "sqlalchemy.dialects.sqlite",
    # OCR / 语音
    "easyocr",
    "torch",
    "whisper",
    "edge_tts",
    # 文档处理
    "docx",
    "fpdf",
    "openpyxl",
    "pdfplumber",
    "pypdf",
    # 网络 / 爬虫
    "scrapy",
    "trafilatura",
    "readability",
    "markdownify",
    "feedparser",
    "imap_tools",
    "paramiko",
    "smbprotocol",
    # 图表 / 图像
    "matplotlib",
    "PIL",
    "qrcode",
    "pyzbar",
    # 系统
    "keyring",
    "cryptography",
    "pyperclip",
    "yaml",
    "git",
    "schedule",
    "apscheduler",
    "googleapiclient",
    "notion_client",
    "transformers",
    "sentence_transformers",
    "stripe",
] + collect_submodules("flaskbb")

a = Analysis(
    [str(ROOT / "main.py")],
    pathex=[str(ROOT)],
    binaries=[],
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[
        "tkinter",
        "unittest",
        "pydoc",
        "test",
    ],
    noarchive=False,
)

pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="OpenOfficeAgent",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    console=False,          # GUI 应用，不显示控制台
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
)

coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=True,
    upx_exclude=[],
    name="OpenOfficeAgent",
)

# 附带的一键环境搭建器（独立小工具，带控制台）
setup_a = Analysis(
    [str(ROOT / "installer" / "setup_environment.py")],
    pathex=[str(ROOT)],
    binaries=[],
    datas=[],
    hiddenimports=[],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[],
    noarchive=False,
)
setup_pyz = PYZ(setup_a.pure)
setup_exe = EXE(
    setup_pyz,
    setup_a.scripts,
    setup_a.binaries,
    setup_a.datas,
    name="setup_environment",
    debug=False,
    strip=False,
    upx=True,
    console=True,           # 命令行工具，显示控制台输出
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
)

