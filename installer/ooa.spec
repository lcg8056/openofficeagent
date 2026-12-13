# -*- mode: python ; coding: utf-8 -*-
"""
智办 PyInstaller 打包配置
==================================
把整个应用（Python 解释器 + 全部依赖）打包成单个可执行文件，
用户无需安装 Python 即可运行。

构建命令（在项目根目录，使用项目 venv）：
    python -m PyInstaller installer/ooa.spec --noconfirm

产物：
    dist/智办/智办.exe        # 主程序（含全部依赖，智办 / 智办）
    dist/智办/data/                   # 配置/文档/插件/市场等运行时文件
    dist/智办/installer/setup_environment.exe  # 一键环境搭建器
安装包：installer/Output/智办-Setup-x.x.x.exe（Inno Setup 编译）

提示：
  * PyQt6-WebEngine 体积较大，打包后目录约 300~500 MB 属正常。
  * 若要"单个 exe"，把 spec 中 COLLECT 换成 EXE(..., onefile 模式)，
    但 WebEngine 插件目录打包进单文件易出问题，推荐目录模式 + Inno Setup 封装。
"""
from pathlib import Path
import importlib.util
import sys
from PyInstaller.utils.hooks import collect_data_files, collect_submodules

# OCR 路线统一：实装的是 easyocr（requirements 已声明），rapidocr-onnxruntime
# 当前环境未安装。此前无条件 collect_data_files("rapidocr") 会在打包时因缺包失败，
# 改为"装了才收集"，避免声明与实装两张皮。
_HAS_RAPIDOCR = importlib.util.find_spec("rapidocr") is not None

# PPT 内置能力：python-pptx 的默认模板是包内数据文件，插件目录又是 datas 黑盒收录，
# PyInstaller 静态分析扫不到它的 import 与 default.pptx。装了才收集，避免构建缺包失败。
_HAS_PPTX = importlib.util.find_spec("pptx") is not None
if not _HAS_PPTX:
    raise RuntimeError(
        "python-pptx 未安装：PPT 是内置能力，必须在构建环境按 requirements.txt 装齐后再出包，"
        "不允许打出启动后才提示缺依赖的安装包")

# 项目根目录（SPECPATH 是 PyInstaller 注入的 spec 所在目录）
ROOT = Path(SPECPATH).resolve().parent
sys.path.insert(0, str(ROOT / "installer"))
from packaging_rules import (  # noqa: E402
    packaged_config_datas, packaged_installer_datas, iter_packaged_tools,
    packaged_user_docs,
)

# 需要随包携带的运行时数据目录
datas = [
    # 🔴 只收公开用户文档白名单，内部评审/备份/容量/变更集不出包。
    *packaged_user_docs(ROOT / "docs"),
    (str(ROOT / "plugins"), "plugins"),
    (str(ROOT / "market"), "market"),
    # admin 目录在部分源码形态下不存在；存在才收录，避免打包报缺失路径。
    *([(str(ROOT / "admin"), "admin")] if (ROOT / "admin").is_dir() else []),
    (str(ROOT / "community"), "community"),
    (str(ROOT / "ui"), "ui"),
    (str(ROOT / "core"), "core"),
    (str(ROOT / "sdk"), "sdk"),
    # 🔴 只收录白名单文件：整目录收录会把 installer/Output 里的 700MB+ 历史
    # 安装包递归打进新包（2026-12-05 实测包体翻倍），由 packaging_rules 集中管控。
    *packaged_installer_datas(ROOT / "installer"),
    (str(ROOT / "gateway"), "gateway"),       # 统一 LLM 网关 + 发布技能（商业化核心）
    (str(ROOT / "integrations"), "integrations"),  # 开源项目集成层 + 轻量能力适配器
    # 🔴 不收录项目根 config.json：里面是运营方真实 Key。由 packaging_rules 生成脱敏副本。
    (str(ROOT / "requirements.txt"), "."),
    (str(ROOT / "requirements-all.txt"), "."),
    (str(ROOT / "README.md"), "."),
    (str(ROOT / "ARCHITECTURE.md"), "."),
    (str(ROOT / "RELEASE_NOTES.md"), "."),   # 便携版 zip 也要带发布说明
]
# 脱敏配置：不把运营方真实 Key 带进用户安装包
datas.extend(packaged_config_datas(ROOT))

# RapidOCR 为可选增强，装了才收集其 ONNX 模型数据
if _HAS_RAPIDOCR:
    datas.extend(collect_data_files("rapidocr"))
if _HAS_PPTX:
    datas.extend(collect_data_files("pptx"))  # pptx/templates/default.pptx
datas.extend(collect_data_files("onnxruntime"))

# 🔴 2026-12-10 装机兜底：随产品分发的合规 WebView2Loader.dll。
# 纯净用户机器通常没有 Chrome/EdgeWebView/向日葵的 loader；webview2_runtime
# 的外部候选全部落空时回落到这里。落点必须是 _internal/.cache/webview2/，
# 与 core/webview2_embed._find_loader / webview2_runtime 的兜底探测一致。
# 缺这个文件就拒绝出包——否则会打出"装完视频站默认页打不开"的包。
_WEBVIEW2_LOADER = ROOT / "installer" / "vendor" / "WebView2Loader.dll"
if not _WEBVIEW2_LOADER.is_file():
    raise RuntimeError(
        "缺少随包 WebView2Loader.dll（installer/vendor/WebView2Loader.dll）："
        "纯净机器无外部 loader 时视频站内嵌页将打不开，拒绝出包")
datas.append((str(_WEBVIEW2_LOADER), ".cache/webview2"))

# 单文件模块（被 capability_panel / publish_skill 动态 import，PyInstaller 静态分析不到）
for _f in ("run_headless.py",):
    if (ROOT / _f).exists():
        datas.append((str(ROOT / _f), "."))

# 可选能力工具只按白名单逐个文件收录：
# 绝不把 align_guard / four_end_sync / smoke 等内部运维脚本，
# 或用户端下载的 OllamaSetup.exe / *.part 一起打进安装包。
TOOLS = ROOT / "tools"
for _src, _dest in iter_packaged_tools(TOOLS):
    datas.append((str(_src), _dest))

# 动态 import 的隐藏模块（插件按名字加载，PyInstaller 静态分析不到）
hiddenimports = [
    "pkg_resources",
    # plyer/webview 源码零引用（历史遗留，移除以免打包告警）
    # Flask 生态
    "flask_sqlalchemy",
    "flask_admin",
    "flask_login",
    "flask_wtf",
    "jinja2.ext.autoescape",
    # 浏览器自动化
    # 🔴 2026-12-06：显式声明 WebEngine 模块的真正作用是触发官方 hook 收集
    # helper/translations/resources 等非 Python 资源（AST 遍历得到函数内 import，
    # 扫不到的是这些二进制资源）；同时覆盖以 datas 黑盒收录的 ui/jkgj_h5_page.py。
    # 保证管家 H5 页与内置浏览器台面在新机器上都能用（不要求用户另装）。
    "PyQt6.QtWebEngineCore",
    "PyQt6.QtWebEngineWidgets",
    "playwright.sync_api",
    "playwright.async_api",  # 插件以 datas 黑盒收录，AST 不进模块图
    # patchright 是可选后端（默认 playwright）；依赖未装，动态 import 已有回退，不打进包
    "browser_use",
    # 总指挥实时上下文装配：统一入口内函数级 import，显式声明防止打包裁剪后
    # 用户对话时拿不到桌面态势/分身回执；缺了该模块会降级为"未采集"，但不能让
    # 安装包功能静默缺失。
    "core.commander_live_context",
    # 🔴 2026-12-13 架构对齐（1.0.17）：这些模块多为函数内 import 或被 datas 黑盒
    # 插件引用（PyInstaller 扫不到），显式声明防止装出来静默缺能力：
    # 统一台账 / 视觉+UIA 观察桥 / 跨天唤醒 / 外层多轮重排 / 四态回执契约 /
    # 回执反馈 / 云端大脑客户端 / 官方 COM 通道 / 架构自检 / 回执压缩。
    "core.task_ledger",
    "core.perception_bridge",
    "core.crossday_driver",
    "core.multiround_replan",
    "core.receipt_contract",
    "core.receipt_feedback",
    "core.cloud_brain_client",
    "core.office_com_channel",
    "core.architecture_alignment",
    "core.tool_receipt_brief",
    # 能力适配器依赖（requests 被 HTTP 适配器使用）
    "requests",
    "openai",  # LLM 网关按 provider 动态选 adapter，显式声明免依赖模块图顺序
    # 图片 OCR（运行时函数内 import + onnx 模型数据文件）
    *([ "rapidocr" ] if _HAS_RAPIDOCR else []),
    "onnxruntime",
    # 桌面替身依赖均为函数内 import，静态分析扫不到；私域模块不随公开包分发，
    # 但这里声明可避免"用户自行启用私域能力时打包缺模块"。
    "mss",
    "pyautogui",
    "keyboard",
    "numpy",
    # 🔴 2026-12-05 检修：三级抓屏链第 2 级（Windows.Graphics.Capture）依赖，
    # graphics_capture.py 为软导入（缺了只降级不崩），但打包必须带上才能在
    # 微信 4.x 硬件加速窗口上抓到非空帧。windows-capture 依赖 opencv-python。
    "windows_capture",
    "cv2",
    # 数据库
    "chromadb",
    "duckdb",
    "sqlalchemy.dialects.sqlite",
    # OCR / 语音
    # 🔴 2026-12-06 瘦身（用户拍板"激进瘦身"）：核心 OCR 路线是 rapidocr+onnxruntime
    # （perception.py），不碰 torch。easyocr/torch/transformers/whisper 只有三个可选
    # 插件懒加载用（local_ai_tool/ocr_tool/browser_kit/speech_tool），不再随包——
    # 运行时缺包会走插件自身的 try/except 提示"未安装"，核心功能零影响。
    # 由此省掉 torch(373MB)+llvmlite/numba(116MB)+transformers 全家(~57MB)+scipy/sklearn。
    "edge_tts",
    # 文档处理
    "docx",
    "fpdf",
    "openpyxl",
    # PPT 内置插件（plugins/tools/ppt_tool 以 datas 黑盒收录，AST 扫不到 import）
    *(collect_submodules("pptx") if _HAS_PPTX else []),
    "xlsxwriter",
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
        # 🔴 2026-12-06 激进瘦身：torch 全家 + easyocr 链。核心 OCR 用 rapidocr
        # （onnxruntime），这些只服务可选插件（懒加载，缺包有 try/except 兜底提示）。
        # 显式 excludes 防止 PyInstaller 依赖钩子把它们重新收集进来（省 ~600MB）。
        "torch", "torchvision", "torchaudio",
        "transformers", "sentence_transformers", "tokenizers", "safetensors",
        "hf_xet", "huggingface_hub.kernels",
        "easyocr", "numba", "llvmlite",
        "scipy", "sklearn", "skimage", "pandas",
        "whisper", "babel",
    ],
    noarchive=False,
)

pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="智办",
    # 🔴 2026-12-08：桌面快捷方式/任务栏/Alt-Tab 显示的产品图标。
    # 不指定 icon 时 PyInstaller 用默认图标，安装包 SetupIconFile 再精致也没用。
    icon=str(ROOT / "ui" / "icons" / "oab.ico"),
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
    name="智办",
)

# 🔴 一键环境搭建器已拆到 installer/setup_environment.spec 单独构建。
# 原实现把两个 Analysis 放同一 spec：PyInstaller 的模块图缓存是进程级的，
# 第二个 Analysis（轻量工具，只用标准库）会复用主程序已加载的 torch/transformers
# 模块图，导致它也要全量分析一遍重型依赖——实测多耗 1 小时以上。
# 拆成独立 spec + 独立进程后，轻量工具秒级完成。见 build.bat。

