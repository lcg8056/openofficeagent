#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""change_ledger.py — 增量版本「改动纳管台账」（2026-12-11 引入）。

用户诉求：所有在线改动自动纳入「下一个未发布版本」，发布时把前面所有改动
一起自动发布，不再靠人工追问「还有谁的改动没并进来」。

设计（单一真源 + 全程 fail-closed）：
  - 真源：当前 draft 版本 installer/version_history/vX.Y.Z.json 的
    `change_files[]`（项目相对路径）。与人读 `changes[]` 并列，机器读前者。
  - 四个子命令：
      record  改动即登记：扫描 4 个 git 仓库在线改动，把未登记的路径补进
              draft 版本的 change_files[]（只增不删），并留痕登记时间/来源。
      guard   发布前强制核对：扫描实际改动 vs change_files[]，漏登记 FAIL，
              拒绝发布。带书面理由的显式豁免（release_exempt）才可放行。
      brief   发布前提炼：把 draft 版本 changes[] + change_files[] 汇总成人
              可读摘要，供用户逐条核对（发布前必须给用户看）。
      status  只读查看：当前 draft 版本、已登记数、未登记改动、豁免数。

  - 扫描边界：root + private-ui-tools / private-core / private-state 四个仓库；
    每仓库取 git status --porcelain（staged/unstaged/untracked）与
    `git diff --name-only <latest_tag>..HEAD`（已提交未打 tag）的并集。
  - 排除：.workbuddy/、临时产物、构建产物、venv、以及 vX.Y.Z.json 里
    release_exempt[] 明示豁免（必须带 reason）。

🔴 红线（不可放宽）：
  - record 只写 draft 版本，绝不改已 released 条目（只增不改）；
  - guard 有任何未登记改动即 FAIL，退出码 2，绝不静默放行；
  - 豁免必须有 reason，无理由的豁免视为违规；
  - 本工具不执行发布动作（不打 tag、不出包、不上传），只做登记与核对。

用法：
  python change_ledger.py status  --root H:/ooa
  python change_ledger.py record  --root H:/ooa
  python change_ledger.py guard   --root H:/ooa
  python change_ledger.py brief   --root H:/ooa [--json out.json]
退出码：0=PASS/成功，2=FAIL（guard 发现漏登记等）。
"""
from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

SCHEMA_LEDGER = "ooa-change-ledger/1"
VERSION_FILE = "installer/version.json"
HISTORY_DIR = "installer/version_history"
CST = timezone(timedelta(hours=8))
_NO_WINDOW = (getattr(subprocess, "CREATE_NO_WINDOW", 0)
              if sys.platform == "win32" else 0)

# 四个仓库（相对 root）；root 用 "."
REPOS = (".", "private-ui-tools", "private-core", "private-state")

# 归一化后不算业务改动的路径前缀/模式（临时产物、内部状态、构建产物）
IGNORE_PREFIXES = (
    ".workbuddy/", ".git/", ".venv/", "venv/", "build/", "dist/",
    "installer/output/", "_", "public_repo/", "site_test/", "_test",
    ".cache/", ".screenshots/", "logs/", "data/", "downloads/",
    "profiles/", "__pycache__/",
)
# 纳管工具自身/版本账本（由登记动作写入，不算业务改动，避免自我触发循环）
SELF_PATHS = (
    "tools/align_guard/change_ledger.py",
    "installer/version.json",
    "installer/CHANGELOG.md",
    "RELEASE_NOTES.md",
)

# private-state 仓库的门禁基线/同步状态是内部元数据，不是产品代码改动；
# 它们随门禁流程自动变动，纳入 change_files 会造成永久噪音。
STATE_METADATA_PREFIXES = (
    "versioning/", "cos_sync_state.json", "manifest.json",
)


def _now() -> str:
    return datetime.now(CST).isoformat(timespec="seconds")


def _read_json(path: Path):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return None


def _git(root: Path, repo: str, *args: str) -> str:
    cwd = root if repo == "." else root / repo
    try:
        p = subprocess.run(["git", "-c", "core.quotepath=false", *args],
                           cwd=str(cwd), capture_output=True,
                           text=True, timeout=60, creationflags=_NO_WINDOW)
        return (p.stdout or "") if p.returncode == 0 else ""
    except Exception:
        return ""


def _latest_tag(root: Path) -> str:
    out = _git(root, ".", "tag", "--list", "v*", "--sort=-v:refname")
    tags = [x.strip() for x in out.splitlines() if x.strip()]
    return tags[0] if tags else ""


def _declared_version(root: Path) -> str:
    d = _read_json(root / VERSION_FILE) or {}
    return str(d.get("version", ""))


def _draft_path(root: Path) -> tuple[Path, dict] | tuple[None, None]:
    """纳管目标 = 最新一个「尚未打 tag」的版本条目。

    🔴 用 tag 判断发布状态，不依赖 status 字段——并线会话曾把 v1.0.15 误标
    released 但 tag 不存在；tag 不能被误标，是"真正发布"的可靠判据。
    """
    tagged = set()
    for line in _git(root, ".", "tag", "--list", "v*").splitlines():
        tagged.add(line.strip())
    hist = root / HISTORY_DIR
    candidates = []
    for p in hist.glob("v*.json"):
        if not re.fullmatch(r"v\d+\.\d+\.\d+\.json", p.name):
            continue
        if p.name[:-5] in tagged:
            continue
        d = _read_json(p)
        if isinstance(d, dict):
            candidates.append((p, d))
    if not candidates:
        return None, None
    # 版本号最大者即为当前纳管目标
    def _key(item):
        v = str(item[1].get("version", ""))
        return tuple(int(x) for x in v.split(".")) if re.fullmatch(r"\d+\.\d+\.\d+", v) else (0,)
    candidates.sort(key=_key, reverse=True)
    return candidates[0]


def _norm_repo_path(repo: str, rel: str) -> str:
    """把仓库内相对路径归一化到项目相对路径。"""
    rel = rel.strip().replace("\\", "/")
    if not rel:
        return ""
    # private-* 仓库内的路径本身就是相对项目根（如 core/x.py、main.py）
    return rel


def _is_ignored(rel: str) -> bool:
    r = rel.lower()
    if any(r.startswith(p) for p in IGNORE_PREFIXES):
        return True
    # 构建/备份/临时目录（build_1014_final、dist_stale_1014、_archive 等）
    # 🔴 不用 test 前缀：tests/ 与 test_*.py 是正常业务代码，误排会造成 guard 漏检。
    top = r.split("/", 1)[0]
    if re.match(r"^(build|dist|backup|site|tmp|temp)[_-]", top) or top in ("site",):
        return True
    if r in {p.lower() for p in SELF_PATHS} or r.endswith("/change_ledger.py"):
        return True
    # 版本账本/发布产物自身是"登记动作"的产物，不算业务改动（避免自触发循环）
    if r.startswith("installer/version_history/"):
        return True
    if r.startswith("installer/version_manifests/"):
        return True
    if r.startswith("installer/output/"):
        return True
    # 临时/备份文件
    name = r.rsplit("/", 1)[-1]
    if name.startswith(("~", ".")) or ".bak" in name or name.endswith((".pyc", ".tmp", ".log")):
        return True
    return False


def scan_online_changes(root: Path, include_committed: bool = False) -> dict:
    """扫描四个仓库的在线改动，返回 {项目相对路径: set(来源)}。

    🔴 默认只扫工作区在途改动（staged/unstaged/untracked）——这才是"发布时
    容易被漏掉"的改动。已 committed 的改动由提交层 incremental_guard 管；
    私域仓库与 root 的 tag 体系不对齐，扫 committed 会把已发布历史误报为在途。
    include_committed=True 时附带扫 root 自最新 tag 以来的提交（仅供排查）。
    """
    tag = _latest_tag(root)
    changes: dict[str, set[str]] = {}

    def add(repo: str, rel: str, source: str):
        rel = _norm_repo_path(repo, rel)
        if not rel or _is_ignored(rel):
            return
        # private-state 的门禁元数据随流程自动变动，不算产品业务改动
        if repo == "private-state" and any(
            rel == p or rel.startswith(p) for p in STATE_METADATA_PREFIXES
        ):
            return
        changes.setdefault(rel, set()).add(f"{repo}:{source}")

    for repo in REPOS:
        # 未跟踪文件用 ls-files 展开到单文件（git status 对 ?? 只报目录）
        untracked = set()
        for line in _git(root, repo, "ls-files", "--others", "--exclude-standard").splitlines():
            if line.strip():
                untracked.add(line.strip())

        out = _git(root, repo, "status", "--porcelain")
        for line in out.splitlines():
            if len(line) < 4:
                continue
            status = line[:2]
            path = line[3:]
            if " -> " in path:
                path = path.split(" -> ", 1)[1]
            path = path.strip().strip('"')
            if status == "??":
                # 目录：展开为其中的具体文件；文件：直接用
                if path.endswith("/"):
                    for u in untracked:
                        if u.startswith(path):
                            add(repo, u, "untracked")
                    continue
                add(repo, path, "untracked")
            elif status[0] != " ":
                add(repo, path, "staged")
            else:
                add(repo, path, "unstaged")

        if include_committed and repo == "." and tag:
            logged = _git(root, repo, "diff", "--name-only", f"{tag}..HEAD")
            for path in logged.splitlines():
                add(repo, path, "committed")

    return {k: sorted(v) for k, v in sorted(changes.items())}


def _exempt_map(entry: dict) -> dict[str, str]:
    out = {}
    for x in (entry.get("release_exempt") or []):
        if isinstance(x, dict) and x.get("path"):
            out[str(x["path"])] = str(x.get("reason", ""))
    return out


def compare(root: Path, include_committed: bool = False) -> dict:
    """核心比对：实际在线改动 vs 未发布版本 change_files[]。"""
    p, entry = _draft_path(root)
    if p is None or entry is None:
        return {"ok": False, "reason": "no_draft", "version": _declared_version(root),
                "changes": {}, "registered": [], "missing": [], "exempt": {}}
    actual = scan_online_changes(root, include_committed=include_committed)
    registered = set(str(x) for x in (entry.get("change_files") or []))
    exempt = _exempt_map(entry)

    missing = []
    for rel, sources in actual.items():
        if rel in registered:
            continue
        if rel in exempt:
            continue
        missing.append({"path": rel, "sources": sources})

    return {
        "ok": not missing,
        "version": str(entry.get("version", "")),
        "status": str(entry.get("status", "")),
        "draft_file": p.relative_to(root).as_posix(),
        "changes": actual,
        "registered": sorted(registered),
        "missing": missing,
        "exempt": exempt,
        "tag": _latest_tag(root),
    }


def cmd_status(root: Path) -> int:
    rep = compare(root)
    if rep.get("reason") == "no_draft":
        print(f"[change-ledger] FAIL 当前版本 {rep['version']} 无 draft 条目")
        return 2
    print(f"[change-ledger] 版本={rep['version']} status={rep['status']} tag={rep['tag']}")
    print(f"  在线改动 {len(rep['changes'])} 项，已登记 {len(rep['registered'])} 项，"
          f"豁免 {len(rep['exempt'])} 项，未登记 {len(rep['missing'])} 项")
    for m in rep["missing"]:
        print(f"  [未登记] {m['path']}  ({', '.join(m['sources'])})")
    return 0 if rep["ok"] else 2


def cmd_record(root: Path) -> int:
    """改动即登记：把未登记路径补进 draft 版本 change_files[]（只增不删）。"""
    p, entry = _draft_path(root)
    if p is None or entry is None:
        print(f"[change-ledger][FAIL] 当前版本 {_declared_version(root)} 无 draft 条目，拒绝登记")
        return 2
    # 纳管目标以 tag 为准（_draft_path 已排除打过 tag 的版本）；status 字段
    # 被并线误标 released 不阻断登记，但显式提示，避免掩盖真实发布状态。
    if str(entry.get("status", "")) == "released":
        print(f"[change-ledger][WARN] 版本 {entry.get('version')} status=released 但无 tag；"
              "按 tag 判据仍视为未发布，继续登记。请修复 status 字段。")

    rep = compare(root)
    registered = set(str(x) for x in (entry.get("change_files") or []))
    to_add = [m["path"] for m in rep["missing"]]
    if not to_add:
        print(f"[change-ledger] 无新增改动，change_files 保持 {len(registered)} 项")
        return 0

    # 只增不删；排序稳定写入
    merged = sorted(registered | set(to_add))
    entry["change_files"] = merged
    entry["ledger_updated_at"] = _now()
    p.write_text(json.dumps(entry, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"[change-ledger] 已登记 {len(to_add)} 项 → {p.relative_to(root).as_posix()}")
    for x in to_add:
        print(f"  + {x}")
    return 0


def record_exact(root: Path, files: list[str]) -> list[str]:
    """只登记指定文件列表（供提交钩子调用，登记本次暂存文件）。

    幂等：已登记的不重复追加；只写未打 tag 的版本；返回本次新增的路径。
    失败抛异常由调用方决定如何处理（钩子内 WARN 不阻断）。
    """
    p, entry = _draft_path(root)
    if p is None or entry is None:
        raise RuntimeError("当前版本无未发布条目，无法登记")
    registered = set(str(x) for x in (entry.get("change_files") or []))
    exempt = set(_exempt_map(entry))
    to_add = []
    for f in files:
        rel = _norm_repo_path(".", str(f))
        if not rel or _is_ignored(rel) or rel in registered or rel in exempt:
            continue
        to_add.append(rel)
    if not to_add:
        return []
    merged = sorted(registered | set(to_add))
    entry["change_files"] = merged
    entry["ledger_updated_at"] = _now()
    p.write_text(json.dumps(entry, ensure_ascii=False, indent=2), encoding="utf-8")
    return sorted(to_add)


def cmd_guard(root: Path) -> int:
    """发布前强制核对：漏登记 FAIL。"""
    rep = compare(root)
    if rep.get("reason") == "no_draft":
        print("[CHANGE_LEDGER_GUARD_FAIL] 当前版本无 draft 条目")
        return 2
    if rep.get("status") == "released":
        print(f"[change-ledger][WARN] 纳管目标 status=released 但 tag 不存在，按未发布处理并核对")
    if not rep["ok"]:
        print(f"[CHANGE_LEDGER_GUARD_FAIL] 发现 {len(rep['missing'])} 项在线改动未登记到 {rep['version']}：")
        for m in rep["missing"]:
            print(f"  - {m['path']} ({', '.join(m['sources'])})")
        print("  处理：运行 change_ledger.py record 补登记，或在 vX.Y.Z.json 的 release_exempt 中带 reason 显式豁免。")
        return 2
    # 豁免必须有理由
    for path, reason in rep["exempt"].items():
        if not reason.strip():
            print(f"[CHANGE_LEDGER_GUARD_FAIL] 豁免 {path} 缺 reason")
            return 2
    print(f"[change-ledger] 在线改动 {len(rep['changes'])} 项全部已登记/豁免 → CHANGE_LEDGER_GUARD_PASS")
    return 0


def cmd_brief(root: Path, json_out: str = "") -> int:
    """发布前提炼更新内容给人核对。"""
    p, entry = _draft_path(root)
    if p is None or entry is None:
        print("[change-ledger][FAIL] 无 draft 条目，无法提炼发布摘要")
        return 2
    lines = [f"# 发布核对摘要 · v{entry.get('version', '')}"]
    lines.append(f"状态：{entry.get('status', '')}　生成时间：{_now()}")
    lines.append("")
    lines.append("## 一、更新内容（人读 changes[]）")
    for i, c in enumerate(entry.get("changes") or [], 1):
        lines.append(f"{i}. {c}")
    lines.append("")
    files = entry.get("change_files") or []
    lines.append(f"## 二、收录文件（change_files[]，共 {len(files)} 项）")
    for f in files:
        flag = " [豁免]" if f in _exempt_map(entry) else ""
        lines.append(f"- {f}{flag}")
    lines.append("")
    unverified = entry.get("unverified") or []
    if unverified:
        lines.append("## 三、未验证/风险（发布前请逐条确认）")
        for u in unverified:
            lines.append(f"- {u}")
    summary = "\n".join(lines)
    print(summary)
    if json_out:
        Path(json_out).write_text(json.dumps({
            "version": entry.get("version", ""),
            "changes": entry.get("changes") or [],
            "change_files": files,
            "unverified": unverified,
            "generated_at": _now(),
        }, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"\n[JSON] {json_out}")
    return 0


def build_board(root: Path) -> tuple[str, Path]:
    """生成人读暂存看板内容 + 目标路径。"""
    rep = compare(root)
    version = rep.get("version") or _declared_version(root)
    board_path = root / HISTORY_DIR / f"STAGING_v{version}.md"

    # 版本 status / tag 一致性（单一真源：status 由 tag 派生）
    status_note = "一致 ✅（status 由 tag 派生，无需人工维护）"
    try:
        import importlib.util as _ilu
        _sp = _ilu.spec_from_file_location(
            "ooa_vss", root / "tools" / "align_guard" / "version_status_sync.py")
        _vss = _ilu.module_from_spec(_sp)
        _sp.loader.exec_module(_vss)
        items, _, _ = _vss.scan(root)
        bad = [f"v{x['version']}({x['actual']}→{x['expected']})" for x in items if not x["ok"]]
        if bad:
            status_note = "⚠️ 不一致：" + "、".join(bad) + "（提交时自动校正，或跑 version_status_sync.py fix）"
    except Exception:
        status_note = "(status 检查不可用)"

    # 已暂存文件 → 来源（从在线扫描取；已提交/已移出工作区的显示"已登记"）
    sources = rep.get("changes") or {}
    registered = rep.get("registered") or []
    exempt = rep.get("exempt") or {}
    lines = [
        f"# 版本暂存看板 · v{version}",
        "",
        f"> 自动生成，请勿手改。更新时间：{_now()}",
        f"> 真相源：`installer/version_history/v{version}.json` 的 `change_files[]`。",
        f"> 所有并线共用：改完代码提交即自动登记（提交钩子），打开本文件即知哪些已处理。",
        f"> 版本 status/tag：{status_note}",
        "",
        f"## 一、已暂存（{len(registered)} 项，发布时将全部带出）",
        "",
    ]
    if registered:
        for f in registered:
            src = sources.get(f)
            tag = ", ".join(src) if src else "已登记"
            ex = " 【豁免】" if f in exempt else ""
            lines.append(f"- `{f}` — {tag}{ex}")
    else:
        lines.append("- （暂无）")

    missing = rep.get("missing") or []
    lines += ["", f"## 二、未暂存（{len(missing)} 项，发布前必须登记）", ""]
    if missing:
        for m in missing:
            lines.append(f"- `{m['path']}` — {', '.join(m['sources'])}")
        lines += ["", "> 处理：提交代码（钩子自动登记）或运行 `change_ledger.py record`。"]
    else:
        lines.append("- （无，全部已暂存 ✅）")

    if exempt:
        lines += ["", "## 三、显式豁免（带书面理由，不进发布包）", ""]
        for path, reason in exempt.items():
            lines.append(f"- `{path}` — 理由：{reason}")

    lines += [
        "",
        "## 四、发布前核对",
        "",
        f"- 强制核对：`python tools/align_guard/change_ledger.py guard --root {root.as_posix()}`",
        f"- 提炼摘要：`python tools/align_guard/release_with_ledger.py --root {root.as_posix()}`",
        "- 未暂存项非 0 时 guard 会 FAIL，禁止发布。",
    ]
    return "\n".join(lines) + "\n", board_path


def write_board(root: Path) -> Path:
    """写看板文件，返回路径。"""
    content, path = build_board(root)
    path.write_text(content, encoding="utf-8")
    return path


def cmd_board(root: Path) -> int:
    path = write_board(root)
    print(path.read_text(encoding="utf-8"))
    print(f"\n[看板已写入] {path.relative_to(root).as_posix()}")
    return 0 if compare(root)["ok"] else 2


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="增量版本改动纳管台账")
    sub = ap.add_subparsers(dest="cmd", required=True)
    for name in ("status", "record", "guard", "brief", "board"):
        s = sub.add_parser(name)
        s.add_argument("--root", default="H:/ooa")
        if name == "brief":
            s.add_argument("--json", default="", dest="json_out")
    a = ap.parse_args(argv)
    root = Path(a.root).resolve()
    if a.cmd == "status":
        return cmd_status(root)
    if a.cmd == "record":
        rc = cmd_record(root)
        try:
            write_board(root)
        except Exception:
            pass
        return rc
    if a.cmd == "guard":
        return cmd_guard(root)
    if a.cmd == "brief":
        return cmd_brief(root, getattr(a, "json_out", ""))
    if a.cmd == "board":
        return cmd_board(root)
    return 2


if __name__ == "__main__":
    sys.exit(main())
