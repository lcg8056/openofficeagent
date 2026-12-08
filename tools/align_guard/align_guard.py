#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""align_guard.py — 智办 四端分层对齐守卫（辅助线产出）

用途：给「GitHub 公开层只放白名单、核心代码与密钥永不进入」这条判据一个可执行、
可机器判定的检查器。主线在清理公开仓库、搭建四端同步时可直接拿来当门禁。

设计原则：
  - 只读：绝不修改被扫描文件；
  - 明确判据：违规项 = 核心层签名 / 明文密钥 / 未列入白名单的待发布文件；
  - 不放宽：任何 HIGH 项存在即 exit 2（CI 可据此 fail）。

用法：
  python align_guard.py scan --root H:/ooa                  # 全工作区审计
  python align_guard.py check-public --root H:/ooa           # 判公开层是否干净（주요门禁）
  python align_guard.py check-path --root H:/ooa --path docs/xxx.md
  python align_guard.py scan --root H:/ooa --json out.json   # 机器可读
"""
from __future__ import annotations

import argparse, hashlib, json, os, re, sys
from pathlib import Path

# ---- 判据 1：核心层源码签名（出现在公开层文件中即违规）----
CORE_SIGNATURES = [
    r"\bclass\s+AgentEngine\b",
    r"\bclass\s+BrowserEngine\b",
    r"\bclass\s+SessionManager\b",
    r"\bclass\s+CostGuard\b",
    r"\bclass\s+Workflow\b",
    r"def\s+(observe|think|act)\s*\(",   # 观察-思考-行动循环
    r"LANGCHAIN|observation.*thought.*action",
]

# ---- 判据 2：明文密钥模式 ----
SECRET_PATTERNS = [
    (r"sk-[A-Za-z0-9]{20,}", "deepseek/openai api key"),
    # 仅匹配引号内的字面量赋值；排除 password = get(...)/os.environ 等运行时代值
    (r"(?i)(api[_-]?key)\s*[:=]\s*['\"][A-Za-z0-9_\-]{16,}['\"]", "inline api key literal"),
    (r"(?i)(secret|token|password)\s*[:=]\s*['\"][^\s'\"#]{8,}['\"]", "inline secret literal"),
]

# ---- 判据 3：公开层白名单（GitHub 只允许这些路径前缀）----
PUBLIC_WHITELIST_PREFIXES = [
    "sdk/", "plugins/", "market/", "community/", "docs/", "installer/",
    "examples/", ".github/", "integrations/", "tools/align_guard/",
]
PUBLIC_WHITELIST_FILES = {
    "README.md", "LICENSE", "CONTRIBUTING.md", "requirements.txt",
    "mkdocs.yml", "build.bat", ".gitignore", "core/plugin_manager.py",
    "config.example.json", "ARCHITECTURE.md",
    # RELEASE_NOTES.md 是 GUI 运行时版本源 + 安装包随附说明，必须入库受版本门禁校验。
    # 判据改动理由见 private-state/versioning/justifications/2026-12-02-version-guard-intro.json
    "RELEASE_NOTES.md",
    # 🔴 2026-12-08 白名单与现实对齐（justification）：以下 4 个文件在 v1.0.1/v1.0.3
    # 发布时已作为公开 docs/installer 内容入库（HEAD 412edb5 实测含），属交付/路线图
    # 文档而非核心实现，补录白名单使判据与已发布现实一致，不引入任何新文件放行。
    "docs/Agent Browser - 完整项目开发文档.md",
    "docs/Open Office Agent 进化路线图：个人 Agent 操作系统.md",
    "installer/RELEASE_1.0.1_交付清单.md",
    "installer/RELEASE_1.0.1_出包操作清单_待用户执行.md",
}
# 白名单前缀内仍需排除（含核心源码的文档 / 生成脚本等）
PUBLIC_DENY = [
    re.compile(r"docs/.*技术架构.*\.md$"),
    re.compile(r"docs/.*个性化与记忆.*\.md$"),
]

# 隐私/核心文件：即便在白名单前缀内也禁止
# 只针对工作区根目录下的核心层文件；plugins/*/main.py 属开源白名单，不误伤
ROOT_CORE_FILES = {
    "main.py", "run_headless.py", "requirements-all.txt", "RESTORE_STATUS.md",
}
CORE_PATH_PATTERNS = [
    re.compile(r"^config\.json$"),
    re.compile(r"^config/"),
    re.compile(r"^deepseek key\.txt$", re.I),
    re.compile(r"(^|/)\.env$"),
    re.compile(r"^core/(agent_engine|browser_engine|session_manager|workflow|cost_guard|_extracted_).*"),
    re.compile(r"^ui/"),
]

SKIP_DIRS = {".git", "__pycache__", ".venv", "venv", "node_modules", "align_guard"}
TEXT_EXT = {".py", ".md", ".txt", ".json", ".yaml", ".yml", ".cfg", ".ini", ".conf", ".js", ".ts"}


def _rel(path: Path, root: Path) -> str:
    return path.relative_to(root).as_posix()


def _read_text(path: Path, limit: int = 2_000_000) -> str:
    try:
        if path.stat().st_size > limit:
            return ""
        return path.read_text(encoding="utf-8", errors="ignore")
    except Exception:
        return ""


def _redact(s: str) -> str:
    return s[:6] + "…" + s[-4:] if len(s) > 12 else "***"


def scan(root: Path) -> dict:
    findings = []
    scanned = 0
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = [d for d in dirnames if d not in SKIP_DIRS]
        for fn in filenames:
            p = Path(dirpath) / fn
            rel = _rel(p, root)
            scanned += 1
            text = _read_text(p) if p.suffix.lower() in TEXT_EXT or not p.suffix else ""

            # 判据 2：明文密钥（最高优先级）
            for pat, label in SECRET_PATTERNS:
                m = re.search(pat, text)
                if m:
                    findings.append({
                        "level": "HIGH", "kind": "SECRET", "path": rel,
                        "detail": f"疑似明文{label}: {_redact(m.group(0))}",
                    })
                    break

            # 判据 1：核心源码签名（多签名组合才判核心泄漏；单同名类不误伤开源插件）
            is_public_area = any(rel.startswith(x) for x in PUBLIC_WHITELIST_PREFIXES)
            if text and is_public_area:
                hits = [pat for pat in CORE_SIGNATURES if re.search(pat, text)]
                if len(hits) >= 2:
                    findings.append({
                        "level": "HIGH", "kind": "CORE_SOURCE", "path": rel,
                        "detail": f"公开层文件命中核心层签名 {len(hits)} 处: {', '.join(hits[:3])}",
                    })

            # 判据 3：核心层路径（根目录专属文件 + 核心目录）
            core_path_hit = rel in ROOT_CORE_FILES or any(pat.search(rel) for pat in CORE_PATH_PATTERNS)
            if core_path_hit:
                findings.append({
                    "level": "HIGH", "kind": "CORE_PATH", "path": rel,
                    "detail": "核心层/隐私文件，禁止进入公开仓库",
                })

            # 判据 4：文档内嵌源码（公开 deny）
            for pat in PUBLIC_DENY:
                if pat.search(rel):
                    findings.append({
                        "level": "HIGH", "kind": "PUBLIC_DENY", "path": rel,
                        "detail": "公开白名单排除项（内容含核心实现）",
                    })
                    break

    # 去重（同一 path+kind 只留一条）
    uniq, seen = [], set()
    for f in findings:
        key = (f["path"], f["kind"])
        if key not in seen:
            seen.add(key)
            uniq.append(f)
    level = "FAIL" if any(f["level"] == "HIGH" for f in uniq) else "PASS"
    return {"root": str(root), "scanned_files": scanned, "verdict": level, "findings": uniq}


def check_public(root: Path) -> dict:
    """判公开层集合是否干净：以 git ls-files 作为待发布集合。"""
    import subprocess
    try:
        # -z 关闭引号转义，保证中文文件名按 UTF-8 原样返回
        out = subprocess.check_output(
            ["git", "ls-files", "-z"], cwd=root, stderr=subprocess.DEVNULL
        ).decode("utf-8")
        tracked = [x for x in out.split("\0") if x]
    except Exception as e:
        return {"verdict": "ERROR", "error": str(e), "violations": []}
    violations = []
    for rel in tracked:
        p = root / rel
        allowed = (rel in PUBLIC_WHITELIST_FILES or any(rel.startswith(x) for x in PUBLIC_WHITELIST_PREFIXES))
        # 显式排除：路径命中 deny 规则（含核心实现的文档），无前缀豁免
        for pat in PUBLIC_DENY:
            if pat.search(rel):
                allowed = False
                break
        if not allowed:
            violations.append({"path": rel, "reason": "not in public whitelist"})
            continue
        text = _read_text(p) if p.exists() else ""
        hits = [pat for pat in CORE_SIGNATURES if re.search(pat, text)]
        if len(hits) >= 2:
            violations.append({"path": rel, "reason": f"core signatures x{len(hits)}: {', '.join(hits[:2])}"})
        for pat, label in SECRET_PATTERNS:
            if re.search(pat, text):
                violations.append({"path": rel, "reason": f"secret: {label}"})
                break
    return {
        "verdict": "FAIL" if violations else "PASS",
        "tracked_files": len(tracked),
        "violations": violations,
    }


def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)

    p1 = sub.add_parser("scan")
    p1.add_argument("--root", required=True)
    p1.add_argument("--json")

    p2 = sub.add_parser("check-public")
    p2.add_argument("--root", required=True)
    p2.add_argument("--json")

    p3 = sub.add_parser("check-path")
    p3.add_argument("--root", required=True)
    p3.add_argument("--path", required=True)

    a = ap.parse_args()
    root = Path(a.root).resolve()

    if a.cmd == "scan":
        rep = scan(root)
    elif a.cmd == "check-public":
        rep = check_public(root)
    else:
        p = root / a.path
        rep = scan(root)  # reuse; then filter
        rep["findings"] = [f for f in rep["findings"] if f["path"] == a.path]

    if getattr(a, "json", None):
        Path(a.json).write_text(json.dumps(rep, ensure_ascii=False, indent=2), encoding="utf-8")

    print(f"verdict: {rep.get('verdict')}")
    if "scanned_files" in rep:
        print(f"scanned_files: {rep['scanned_files']}")
    if "tracked_files" in rep:
        print(f"tracked_files: {rep['tracked_files']}")
    key = "findings" if "findings" in rep else "violations"
    for f in rep.get(key, []):
        print(f"  [{f.get('level','HIGH')}] {f['kind'] if 'kind' in f else 'PUBLIC'}  {f['path']}  :: {f['detail'] if 'detail' in f else f['reason']}")
    sys.exit(2 if rep.get("verdict") == "FAIL" else 0)


if __name__ == "__main__":
    main()
