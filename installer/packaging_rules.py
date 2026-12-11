"""
打包边界规则（构建期唯一出处）
================================
🔴 两类东西绝不能进用户安装包：
1. 内部运维/测试脚本（tools/align_guard、four_end_sync、smoke 等）；
2. 用户端运行时下载的第三方安装包（OllamaSetup.exe、*.part …）。
另外：项目根 config.json 含运营方真实 API Key，绝不能原样打包，
必须在构建期用 config.example.json 生成脱敏副本。

ooa.spec 与验收脚本共用这里的实现，避免规则和实际打包行为漂移。
"""
from __future__ import annotations

import json
import os
import tempfile
from pathlib import Path
from typing import Iterator, List, Tuple

# 只有这三个目录是"装了就能用"需要的运行时资产。
TOOL_WHITELIST = {"capcut-cli", "faster-whisper", "moss-tts-nano"}

# installer 目录只收录这些"用户端运行时需要"的文件。
# 🔴 绝不整目录收录：installer/Output/ 里的历史 zip（每个 700MB+）会被
# 递归打进新包，导致包体翻倍、且旧版本包随新版本分发（2026-12-05 实测踩坑）。
# 同理排除 __pycache__ / 交付清单 / spec / Output。
INSTALLER_FILE_WHITELIST = {
    "README.md",
    "setup_environment.py",
    "fetch_optional_tools.py",
    "fetch_enhance_pack.py",    # 本地AI增强包下载器（小安装包+二次下载），随包便于排查
    "sign_release.py",          # 验签工具本身可随包，便于用户自查；不含私钥
    "update_public_key.pem",    # 升级验签公钥，必须随包
    # 🔴 升级器 exe 不放在 installer/ 目录，而是随 PyInstaller 主产物进 dist/智办/,
    #    再由 installer.iss 的 ..\dist\智办\* recursesubdirs 收进安装包。
    #    构建脚本（make_delta_patch/updater_main/*.spec）是内部工具，绝不随包。
    "version.json",
    "CHANGELOG.md",
}
EXCLUDED_DIRS = {"__pycache__", ".git", ".idea", ".vscode", "downloads", "temp"}
EXCLUDED_NAMES = {"OllamaSetup.exe", "Thumbs.db", ".DS_Store", "desktop.ini"}
EXCLUDED_SUFFIXES = {".part", ".tmp", ".pyc", ".log", ".db", ".db-wal", ".db-shm"}

# 🔴 2026-12-10 用户数据/内部资料不出包：安装包只带用户真正需要的公开文档。
# 之前 installer.iss 用 `..\docs\*` 整目录收录，会把 ARCH-REVIEW（含部署 IP）、
# BACKUP-ARCHITECTURE（含服务器地址）、CAPACITY-*、CHANGESET、COMPLIANCE-REDLINES
# 等内部评审/运维文档一起装给用户。按白名单收窄，新增文档需显式登记。
USER_DOC_WHITELIST = {
    "quickstart.md",
    "features.md",
    "faq.md",
    "index.md",
    "architecture.md",
    "plugin-development.md",
    "market.md",
    "community.md",
    "WHITEPAPER.md",
    "browser-automation-kit.md",
    "task-blueprint.md",
}


def packaged_user_docs(docs_dir: Path) -> List[Tuple[str, str]]:
    """只收录白名单用户文档；内部评审/备份/变更集一律不进安装包。"""
    root = Path(docs_dir)
    if not root.is_dir():
        return []
    out: List[Tuple[str, str]] = []
    for name in sorted(USER_DOC_WHITELIST):
        src = root / name
        if src.is_file():
            out.append((str(src), "docs"))
    # 便携版数据目录说明（避免 C 盘空间不足）
    if (root / "quickstart" / "data-location.md").is_file():
        out.append((str(root / "quickstart" / "data-location.md"), "docs/quickstart"))
    # quickstart/ 是用户上手目录（非内部资料），按白名单子目录逐个文件收录。
    quick = root / "quickstart"
    if quick.is_dir():
        for dirpath, dirnames, filenames in os.walk(quick, topdown=True):
            dirnames[:] = sorted(
                d for d in dirnames
                if d not in EXCLUDED_DIRS and not d.startswith(".")
            )
            for fname in sorted(filenames):
                if Path(fname).suffix.lower() in EXCLUDED_SUFFIXES:
                    continue
                # 备份/临时文件绝不出包（如 first-run.md.bak_ooh_misaka_1900）
                if ".bak" in fname.lower() or fname.startswith(("~", ".")):
                    continue
                # 已显式单独登记，避免重复条目
                if fname == "data-location.md":
                    continue
                src = Path(dirpath) / fname
                rel = src.relative_to(root).as_posix()
                out.append((str(src), "docs/" + str(Path(rel).parent).replace("\\", "/")))
    return out


def packaged_installer_datas(installer_dir: Path) -> List[Tuple[str, str]]:
    """只收录 installer 白名单文件，杜绝 Output/历史 zip/__pycache__ 混入。"""
    root = Path(installer_dir)
    return [
        (str(root / name), "installer")
        for name in sorted(INSTALLER_FILE_WHITELIST)
        if (root / name).is_file()
    ]


def iter_packaged_tools(tools_dir: Path) -> Iterator[Tuple[Path, str]]:
    """产出 PyInstaller datas 元组：(源文件, 目标目录)。

    只递归白名单目录；排除缓存、临时下载物、内部运维目录。
    """
    root = Path(tools_dir)
    if not root.is_dir():
        return
    for child in sorted(root.iterdir(), key=lambda p: p.name):
        if not child.is_dir() or child.name not in TOOL_WHITELIST:
            continue
        for dirpath, dirnames, filenames in os.walk(child, topdown=True):
            dirnames[:] = sorted(
                d for d in dirnames
                if d not in EXCLUDED_DIRS and not d.startswith(".")
            )
            for name in sorted(filenames):
                if name in EXCLUDED_NAMES or name.startswith(("~", ".")):
                    continue
                if Path(name).suffix.lower() in EXCLUDED_SUFFIXES:
                    continue
                src = Path(dirpath) / name
                rel_parent = src.relative_to(root).parent.as_posix()
                dest = "tools" if rel_parent == "." else "tools/" + rel_parent
                yield src, dest


def packaged_config_datas(project_root: Path) -> List[Tuple[str, str]]:
    """构建期生成脱敏 config.json，返回 datas 条目。

    绝不把项目根 config.json（含真实 Key）交给 PyInstaller。
    """
    root = Path(project_root)
    example = root / "config.example.json"
    if not example.is_file():
        raise FileNotFoundError("缺少 config.example.json，拒绝把带密钥的 config.json 打包")

    cfg = json.loads(example.read_text(encoding="utf-8"))
    llm = cfg.setdefault("llm", {})
    providers = llm.setdefault("providers", {})
    for name, pcfg in providers.items():
        if not isinstance(pcfg, dict):
            continue
        key = pcfg.get("api_key")
        # 允许 ${ENV} 占位，清掉任何看起来像真 key 的字面值。
        if key and not str(key).startswith("${"):
            pcfg["api_key"] = ""
    # 网关只保留必要的默认值，不携带运营侧租户数据。
    cfg.setdefault("gateway", {"enabled": True, "default_tenant": ""})

    stage = Path(tempfile.mkdtemp(prefix="ooa_pack_cfg_")) / "config.json"
    stage.write_text(json.dumps(cfg, ensure_ascii=False, indent=2), encoding="utf-8")
    return [(str(stage), ".")]
