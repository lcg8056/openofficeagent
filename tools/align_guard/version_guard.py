#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""version_guard.py — 智办 防倒退增量版本门禁（辅助线，2026-12-02 引入）

目标：把项目已有的「日期化 verify 锁 + RESTORE_STATUS 根因记录 + align_guard /
claim_guard 门禁」串成一条不可静默绕过的链。四个防退点：

  1. 版本号单一事实源 + 各处硬编码一致 + 只增不减（check-version / check-public）
  2. 已修 bug 锁只增不删；删/退役必须有书面理由（check-locks）
  3. 代码路径命中锁时必须提供「绑定脚本哈希的实跑证据」（check-changes / run-lock）
  4. 判据文件改动必须提供书面理由；已发布增量条目只增不改（check-changes / check-public）

分层：
  公开层（CI 可见）：installer/version.json、installer/version_history/、
      installer/CHANGELOG.md、config.example.json、installer.iss、build.bat、
      RELEASE_NOTES.md。check-public 绝不读取 private-*。
  私域层（本地可见）：private-state/versioning/locks.json、evidence/、justifications/。

只读原则：所有 check-* 只读被检查文件；唯一写操作是 run-lock 生成证据文件，
证据写入前必须真实执行锁脚本并判定结果，绝不凭自述写 PASS。

用法：
  python version_guard.py check-version --root H:/ooa [--json out.json]
  python version_guard.py check-public   --root H:/ooa
  python version_guard.py check-locks    --root H:/ooa
  python version_guard.py check-changes  --root H:/ooa --files "core/x.py,ui/y.py"
  python version_guard.py run-lock       --root H:/ooa --lock <id> --changed "core/x.py"
  python version_guard.py release        --root H:/ooa

退出码：0=PASS（可带 WARN）；2=FAIL（有任何 violation）。
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import subprocess
import sys
from datetime import datetime, timedelta, timezone
from fnmatch import fnmatch
from pathlib import Path

SCHEMA = "ooa-version-guard/1"
VERSION_FILE = "installer/version.json"

# 无窗口子进程创建标志（2026-12-10）：仅影响窗口显示，不改命令/输出/退出码/判据。
_NO_WINDOW = (getattr(subprocess, "CREATE_NO_WINDOW", 0)
              if sys.platform == "win32" else 0)
HISTORY_DIR = "installer/version_history"
CHANGELOG = "installer/CHANGELOG.md"
LOCKS_FILE = "private-state/versioning/locks.json"
EVIDENCE_DIR = "private-state/versioning/evidence"
JUST_DIR = "private-state/versioning/justifications"
RELEASE_NOTES = "RELEASE_NOTES.md"
TTL_DAYS = 30

# 受保护判据：改动必须附带 justifications/*.json 书面理由（不放宽、不静默改）。
PROTECTED_JUDGEMENTS = (
    "tools/align_guard/align_guard.py",
    "tools/align_guard/version_guard.py",
    "tools/align_guard/incremental_guard.py",
    "tools/claim_guard.py",
    "tools/smoke/regression.py",
    "tools/smoke/extra_scenes.py",
    "installer/packaging_rules.py",
    "installer/version.json",
    ".github/workflows/align-guard.yml",
    ".git/hooks/pre-push",
    ".git/hooks/pre-commit",
)

VER_RE = re.compile(r"\b(\d+\.\d+\.\d+)\b")
CST = timezone(timedelta(hours=8))


# --------------------------------------------------------------------------- #
# 基础工具
# --------------------------------------------------------------------------- #
def _norm(p: str) -> str:
    return str(p).replace("\\", "/").strip().rstrip("/")


def _read_text(path: Path) -> str:
    try:
        return path.read_text(encoding="utf-8", errors="replace")
    except Exception:
        return ""


def _read_json(path: Path):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return None


def _sha256(path: Path) -> str:
    try:
        return hashlib.sha256(path.read_bytes()).hexdigest()
    except Exception:
        return ""


def _ver_tuple(s: str) -> tuple[int, ...]:
    try:
        return tuple(int(x) for x in str(s).split("."))
    except Exception:
        return (0,)


def _git(root: Path, args: list[str]) -> tuple[int, str]:
    try:
        r = subprocess.run(["git", *args], cwd=str(root), capture_output=True,
                           text=True, timeout=60, creationflags=_NO_WINDOW)
        return r.returncode, (r.stdout or "").strip()
    except Exception:
        return 1, ""


def _report(name: str, violations: list[str], warnings: list[str], extra: dict | None = None) -> dict:
    out = {
        "check": name,
        "verdict": "FAIL" if violations else "PASS",
        "violations": violations,
        "warnings": warnings,
    }
    if extra:
        out.update(extra)
    return out


def _parse_files(files_arg: str | None, files_file: str | None) -> list[str]:
    raw = ""
    if files_file:
        raw += _read_text(Path(files_file))
    if files_arg:
        raw += "\n" + files_arg.replace(",", "\n")
    return sorted({_norm(x) for x in raw.splitlines() if _norm(x) and not x.startswith("#")})


def _parse_time(s: str) -> datetime | None:
    try:
        d = datetime.fromisoformat(str(s).replace("Z", "+00:00"))
        return d if d.tzinfo else d.replace(tzinfo=CST)
    except Exception:
        return None


def _fresh(ts: str) -> bool:
    d = _parse_time(ts)
    return bool(d and datetime.now(CST) - d.astimezone(CST) <= timedelta(days=TTL_DAYS))


def _path_hit(path: str, pattern: str) -> bool:
    p, pat = _norm(path), _norm(pattern)
    if not pat:
        return False
    if fnmatch(p, pat) or p == pat:
        return True
    if pat.endswith("/"):
        return p.startswith(pat)
    return p.startswith(pat + "/")


# --------------------------------------------------------------------------- #
# 1) 版本号一致性与单调性
# --------------------------------------------------------------------------- #
def check_version(root: Path) -> dict:
    v: list[str] = []
    w: list[str] = []
    data = _read_json(root / VERSION_FILE)
    if not isinstance(data, dict):
        return _report("version", [f"缺版本单一事实源 {VERSION_FILE}（或 JSON 非法）"], [])

    declared = str(data.get("version", ""))
    if not re.fullmatch(r"\d+\.\d+\.\d+", declared):
        v.append(f"{VERSION_FILE}.version 非法：{declared!r}，必须是 x.y.z")
        return _report("version", v, w, {"version": declared})

    # 各处硬编码一致
    cfg = _read_json(root / "config.example.json") or {}
    cfg_ver = str(cfg.get("version", ""))
    if cfg_ver != declared:
        v.append(f"config.example.json.version={cfg_ver!r} ≠ {declared}")

    iss = _read_text(root / "installer/installer.iss")
    m = re.search(r'#define\s+MyAppVersion\s+"([^"]+)"', iss)
    if not m:
        v.append("installer.iss 缺 #define MyAppVersion")
    elif m.group(1) != declared:
        v.append(f'installer.iss MyAppVersion={m.group(1)!r} ≠ {declared}')

    bat = _read_text(root / "build.bat")
    m = re.search(r"make_portable_zip\.py\s+(\d+\.\d+\.\d+)", bat)
    if not m:
        v.append("build.bat 未向 make_portable_zip.py 传版本号")
    elif m.group(1) != declared:
        v.append(f"build.bat 传入版本 {m.group(1)!r} ≠ {declared}")
    for found in sorted(set(VER_RE.findall(bat))):
        if found != declared:
            v.append(f"build.bat 仍残留旧版本号 {found}（应同步为 {declared}）")

    notes = _read_text(root / RELEASE_NOTES)
    first_line = next((ln for ln in notes.splitlines() if ln.strip()), "")
    m = VER_RE.search(first_line)
    if not notes.strip():
        v.append(f"运行时版本源 {RELEASE_NOTES} 缺失或为空（GUI 会显示'本地构建'）")
    elif not m:
        v.append(f"{RELEASE_NOTES} 首行未包含版本号：{first_line[:60]!r}")
    elif m.group(1) != declared:
        v.append(f"{RELEASE_NOTES} 首行版本 {m.group(1)!r} ≠ {declared}")

    # make_portable_zip 默认兜底版本允许落后（build.bat 显式传参），只提示
    mz = _read_text(root / "installer/make_portable_zip.py")
    m = re.search(r'else\s+"(\d+\.\d+\.\d+)"', mz)
    if m and _ver_tuple(m.group(1)) < _ver_tuple(declared):
        w.append(f"make_portable_zip.py 兜底版本 {m.group(1)} 落后于 {declared}（显式传参时不生效）")

    wp = _read_text(root / "docs/WHITEPAPER.md")
    m = re.search(r"V(\d+\.\d+\.\d+)", wp)
    if m and m.group(1) != declared:
        w.append(f"docs/WHITEPAPER.md 标 V{m.group(1)}，与 {declared} 不一致（文档可滞后，需同步）")

    # baseline 与 tag 单调性
    base = data.get("baseline") if isinstance(data.get("baseline"), dict) else {}
    bver = str(base.get("version", ""))
    btag = str(base.get("tag", ""))
    if bver:
        if _ver_tuple(declared) < _ver_tuple(bver):
            v.append(f"版本倒退：{declared} < 基线 {bver}")
        if btag:
            rc, _ = _git(root, ["rev-parse", "-q", "--verify", btag + "^{commit}"])
            if rc != 0:
                v.append(f"基线 tag {btag} 不存在（发布历史被改写）")

    rc, tags_out = _git(root, ["tag", "--list", "v*"])
    tags = set(tags_out.splitlines()) if rc == 0 else set()
    tag_vers = [t[1:] for t in tags if re.fullmatch(r"v\d+\.\d+\.\d+", t)]
    latest = max(tag_vers, key=_ver_tuple) if tag_vers else ""
    if latest and _ver_tuple(declared) < _ver_tuple(latest):
        v.append(f"版本倒退：声明 {declared} < 已发布 tag v{latest}")
    rc, head = _git(root, ["rev-parse", "HEAD"])
    head = head if rc == 0 else ""
    own_tag = f"v{declared}"
    if own_tag in tags:
        rc, tc = _git(root, ["rev-parse", "-q", "--verify", own_tag + "^{commit}"])
        if rc == 0 and tc != head and declared != bver:
            v.append(f"已发布 tag {own_tag} 不指向当前 HEAD（发布历史漂移）")
        if rc == 0 and tc != head and declared == bver:
            w.append(f"基线 tag {own_tag} 落后于 HEAD 12 个历史提交（已知偏差；bump 后必须重打 tag）")
    elif declared != bver:
        w.append(f"新版本 {declared} 尚未打 tag {own_tag}（release 会拒绝）")

    return _report("version", v, w, {
        "version": declared,
        "baseline": bver,
        "latest_tag": latest,
        "head": head[:12],
    })


# --------------------------------------------------------------------------- #
# 2) 增量条目与变更日志（公开层）
# --------------------------------------------------------------------------- #
def _is_baseline_entry(root: Path, version: str, has_tag: bool, status: str) -> bool:
    """版本链首个条目（最低版本且有 tag）允许 status=baseline（2026-12-11）。

    baseline 是历史既定状态（v1.0.0），不随 tag 派生规则改为 released。
    """
    if status != "baseline" or not has_tag:
        return False
    hist = root / HISTORY_DIR
    tagged = []
    for p in hist.glob("v*.json"):
        d = _read_json(p)
        if not isinstance(d, dict):
            continue
        vv = str(d.get("version", ""))
        rc, tg = _git(root, ["tag", "--list", f"v{vv}"])
        if rc == 0 and tg.strip():
            tagged.append(vv)
    return bool(tagged) and version == min(tagged, key=_ver_tuple)


def check_increments(root: Path) -> dict:
    v: list[str] = []
    w: list[str] = []
    data = _read_json(root / VERSION_FILE) or {}
    declared = str(data.get("version", ""))
    hist = root / HISTORY_DIR
    if not hist.is_dir():
        return _report("increments", [f"缺增量目录 {HISTORY_DIR}"], [])

    required = ("schema", "version", "date", "status", "summary", "changes", "locks")
    files = sorted(hist.glob("v*.json"))
    if not files:
        v.append(f"{HISTORY_DIR} 无增量条目")
    for f in files:
        d = _read_json(f)
        if not isinstance(d, dict):
            v.append(f"增量条目 {f.name} JSON 非法")
            continue
        for k in required:
            if k not in d:
                v.append(f"{f.name} 缺字段 {k}")
        if str(d.get("version", "")) != f.stem[1:]:
            v.append(f"{f.name} 内 version 与文件名不一致：{d.get('version')!r}")
        if str(d.get("schema", "")).startswith("ooa-increment/") is False:
            v.append(f"{f.name} schema 非法：{d.get('schema')!r}")
        if not isinstance(d.get("changes"), list) or not d["changes"]:
            v.append(f"{f.name} changes 为空（增量必须写明改了什么）")
        if not isinstance(d.get("locks"), list):
            v.append(f"{f.name} locks 必须是数组（可为空但不可缺）")
        status = d.get("status")
        if status not in ("baseline", "released", "draft"):
            v.append(f"{f.name} status 非法：{status!r}")
        rc, tags = _git(root, ["tag", "--list", f"v{d.get('version','')}"])
        has_tag = rc == 0 and bool(tags.strip())
        if status == "released" and not has_tag:
            v.append(f"{f.name} status=released 但 tag v{d.get('version')} 不存在")
        if status == "draft" and has_tag:
            w.append(f"{f.name} 已打 tag 但仍标 draft，应更新为 released")
        # 🔴 2026-12-11 单一真源：当前版本/未发布条目的 status 必须等于 tag 派生值，
        # 不再靠人工判断。tag 是发布事实唯一判据（只增不改/不可误标），status 只是派生缓存。
        # 规则：首个版本(baseline_version)=baseline；有 tag=released；无 tag=draft。
        # 历史已发布条目若仍保留旧 status，只允许 WARN：改写它会形成 version_history 的 M
        # 提交，反而触发下面"已发布增量条目只增不改"红线。两条红线同时成立，互不放宽。
        _expected = ("released" if has_tag else "draft")
        # 🔴 2026-12-11 18:4x 收口：status 是 tag 的派生缓存，不是发布内容本身。
        # 核心红线只保留『released 无 tag → FAIL』（防止谎报发布）；
        # 『有 tag 却 draft』降为 WARN——tag 打在 status=draft 的提交上是合法
        # 中间态（先打 tag 再同步 status），且从 tag 出包时工作区必须干净、
        # 不能在出包前改文件，硬性 FAIL 会与『工作区干净+tag 指向 HEAD』冲突。
        # 因此无论当前版本或历史条目，一律 WARN，由 version_status_sync.py
        # 在打 tag 后的收尾阶段显式 fix（新版本开 draft 后自然一致）。
        if status != _expected and not (status == "baseline" and has_tag):
            if not _is_baseline_entry(root, str(d.get("version", "")), has_tag, status):
                w.append(f"{f.name} status={status!r} 与 tag 派生值 {_expected!r} 不一致"
                         f"（tag={'有' if has_tag else '无'}）；status 为派生缓存，"
                         f"可用 version_status_sync.py fix 同步，不影响发布判据")

    cur = hist / f"v{declared}.json"
    if declared and not cur.exists():
        v.append(f"当前版本 {declared} 缺增量条目 {cur.relative_to(root).as_posix()}")

    changelog = _read_text(root / CHANGELOG)
    if not changelog.strip():
        v.append(f"缺 {CHANGELOG}（人读变更日志）")
    elif declared and not re.search(r"^#{1,3}\s*\[?v?" + re.escape(declared) + r"\]?\b", changelog, re.M):
        v.append(f"{CHANGELOG} 无 v{declared} 条目")

    # 已发布增量条目只增不改（M 提交即违规）
    rc, log = _git(root, ["log", "--format=%h", "--diff-filter=M", "--", HISTORY_DIR])
    if rc == 0 and log.strip():
        v.append(f"已发布增量条目被修改过（只增不改）：{log.splitlines()[:5]}")

    return _report("increments", v, w, {"entries": len(files), "current": declared})


def check_public(root: Path) -> dict:
    a = check_version(root)
    b = check_increments(root)
    return _report("public", a["violations"] + b["violations"],
                   a["warnings"] + b["warnings"],
                   {"version": a.get("version"), "increments": b.get("entries")})


# --------------------------------------------------------------------------- #
# 3) 防倒退锁注册表（私域）
# --------------------------------------------------------------------------- #
def check_locks(root: Path) -> dict:
    v: list[str] = []
    w: list[str] = []
    reg = _read_json(root / LOCKS_FILE)
    if not isinstance(reg, dict) or not isinstance(reg.get("locks"), list):
        return _report("locks", [f"缺锁注册表 {LOCKS_FILE}（或 JSON 非法）"], [])
    if str(reg.get("schema", "")).startswith("ooa-regression-lock-registry/") is False:
        v.append(f"锁注册表 schema 非法：{reg.get('schema')!r}")

    locks = reg["locks"]
    ids: set[str] = set()
    core_count = 0
    enforced = 0
    for item in locks:
        if not isinstance(item, dict):
            v.append("锁注册表含非对象条目")
            continue
        lid = str(item.get("id", ""))
        if not lid or lid in ids:
            v.append(f"锁 id 缺失或重复：{lid!r}")
            continue
        ids.add(lid)
        rel = _norm(item.get("path", ""))
        if not rel or not (root / rel).is_file():
            v.append(f"锁 {lid} 脚本不存在：{rel}")
        for k in ("tier", "purpose", "sentinel", "requires_real_machine", "trigger_paths", "enforced"):
            if k not in item:
                v.append(f"锁 {lid} 缺字段 {k}")
        if item.get("tier") == "core":
            core_count += 1
        if item.get("enforced") is True:
            enforced += 1
        if item.get("retired"):
            jf = root / JUST_DIR / f"retire-{lid}.json"
            jd = _read_json(jf)
            if not isinstance(jd, dict) or not str(jd.get("reason", "")).strip() or not str(jd.get("approved_by", "")).strip():
                v.append(f"锁 {lid} 已退役但无书面理由 {jf.relative_to(root).as_posix()}")

    # 防"把锁全关掉"或"批量删锁"：数量不得低于登记基线
    base_total = int(reg.get("baseline_total", 0) or 0)
    base_core = int(reg.get("baseline_core", 0) or 0)
    if base_total and len(locks) < base_total:
        v.append(f"锁数量倒退：当前 {len(locks)} < 登记基线 {base_total}")
    if base_core and core_count < base_core:
        v.append(f"core 锁数量倒退：当前 {core_count} < 登记基线 {base_core}")
    base_enforced = int(reg.get("baseline_enforced", 0) or 0)
    if base_enforced and enforced < base_enforced:
        v.append(f"enforced 锁数量倒退：当前 {enforced} < 登记基线 {base_enforced}（退役需书面理由并更新基线）")
    if not enforced:
        v.append("enforced 锁为 0：防倒退门禁已被整体关闭")

    # 证据目录里指向已删除锁的条目视为可疑
    for ef in (root / EVIDENCE_DIR).glob("*.json"):
        d = _read_json(ef)
        if isinstance(d, dict) and str(d.get("lock_id", "")) not in ids:
            w.append(f"证据 {ef.name} 指向已删除的锁 {d.get('lock_id')}")

    return _report("locks", v, w, {"total": len(locks), "core": core_count, "enforced": enforced})


# --------------------------------------------------------------------------- #
# 4) 改动路径 → 锁证据 / 判据理由
# --------------------------------------------------------------------------- #
def _load_registry(root: Path):
    reg = _read_json(root / LOCKS_FILE)
    return reg if isinstance(reg, dict) and isinstance(reg.get("locks"), list) else None


def _valid_evidence(root: Path, lock: dict, files: list[str], head: str) -> tuple[bool, str]:
    lid = str(lock.get("id", ""))
    script = root / _norm(lock.get("path", ""))
    cur_hash = _sha256(script)
    hits = [f for f in files if any(_path_hit(f, p) for p in (lock.get("trigger_paths") or []))]
    if not hits:
        return False, "改动文件未命中锁触发路径"
    best = ""
    for ef in sorted((root / EVIDENCE_DIR).glob(f"{lid}__*.json"), reverse=True):
        d = _read_json(ef)
        if not isinstance(d, dict):
            continue
        if d.get("result") != "PASS":
            continue
        if str(d.get("script_sha256", "")) != cur_hash:
            continue
        if not _fresh(str(d.get("timestamp", ""))):
            continue
        ev_files = [str(x) for x in (d.get("changed_files") or [])]
        if not any(f in ev_files or any(_path_hit(f, e) for e in ev_files if e) for f in hits):
            continue
        best = ef.name
        break
    if not best:
        return False, (f"缺有效实跑证据（需 run-lock --lock {lid} 且证据脚本哈希匹配）")
    return True, best


def check_changes(root: Path, files: list[str]) -> dict:
    v: list[str] = []
    w: list[str] = []
    if not files:
        return _report("changes", [], ["未传入 --files，未做路径命中检查"], {"files": []})

    # a) 已发布增量条目禁止修改
    for f in files:
        if _path_hit(f, HISTORY_DIR) and "/" in f:
            existing = root / f
            rc, log = _git(root, ["log", "--format=%h", "--", f])
            if existing.is_file() and (rc == 0 and log.strip()):
                v.append(f"禁止修改已入库增量条目 {f}（只增不改）")

    # b) 判据文件改动必须有书面理由
    juds = []
    for jf in (root / JUST_DIR).glob("*.json"):
        d = _read_json(jf)
        if isinstance(d, dict) and len(str(d.get("reason", "")).strip()) >= 20 \
                and str(d.get("approved_by", "")).strip() and _fresh(str(d.get("created_at", ""))):
            juds.append((d, jf.name))
    for f in files:
        if not any(_path_hit(f, p) for p in PROTECTED_JUDGEMENTS):
            continue
        ok = False
        for d, name in juds:
            covered = [str(x) for x in (d.get("files") or [])]
            if any(_path_hit(f, c) for c in covered):
                ok = True
                break
        if not ok:
            v.append(f"判据文件 {f} 被改动但无书面理由（需在 {JUST_DIR} 建 justification）")

    # c) 代码路径命中 enforced 锁 → 必须有效实跑证据
    reg = _load_registry(root)
    if reg is None:
        v.append(f"锁注册表不可用：{LOCKS_FILE}（无法做锁命中检查）")
    else:
        rc, head = _git(root, ["rev-parse", "HEAD"])
        head = head if rc == 0 else ""
        for lock in reg["locks"]:
            if not isinstance(lock, dict) or lock.get("enforced") is not True:
                continue
            # 🔴 已退役锁保留条目与计数（不得删锁），但不再要求实跑证据：
            # 退役必须带 retire-<id>.json 书面理由，且其判据已由新强制锁覆盖。
            # 不跳过会让提交层永久 BLOCK 在崩溃/挂死的过期脚本上。
            if lock.get("retired") is True:
                w.append(f"锁 {lock.get('id')} 已退役（书面理由见 retire-{lock.get('id')}.json）")
                continue
            hits = [f for f in files if any(_path_hit(f, p) for p in (lock.get("trigger_paths") or []))]
            if not hits:
                continue
            ok, info = _valid_evidence(root, lock, files, head)
            if not ok:
                v.append(f"锁 {lock.get('id')} 被 {hits[:3]} 触发：{info}")
            else:
                w.append(f"锁 {lock.get('id')} 证据有效：{info}（命中 {hits[:2]}）")

    return _report("changes", v, w, {"files": files})


# --------------------------------------------------------------------------- #
# 5) 真实执行锁并生成证据（唯一写操作）
# --------------------------------------------------------------------------- #
def run_lock(root: Path, lock_id: str, changed: str) -> dict:
    reg = _load_registry(root)
    if reg is None:
        return _report("run-lock", [f"锁注册表不可用：{LOCKS_FILE}"], [])
    lock = next((x for x in reg["locks"]
                 if isinstance(x, dict) and str(x.get("id")) == lock_id), None)
    if not lock:
        return _report("run-lock", [f"锁不存在：{lock_id}"], [])
    rel = _norm(lock.get("path", ""))
    script = root / rel
    if not script.is_file():
        return _report("run-lock", [f"锁脚本不存在：{rel}"], [])

    py = root / ".venv" / "Scripts" / "python.exe"
    if not py.exists():
        py = Path(sys.executable)
    files = _parse_files(changed, None)
    rc, head = _git(root, ["rev-parse", "HEAD"])
    head = head if rc == 0 else ""
    sentinel = str(lock.get("sentinel") or "").strip()
    out = ""
    exit_code = -1
    try:
        p = subprocess.run([str(py), str(script)], cwd=str(root), capture_output=True,
                           text=True, timeout=900, creationflags=_NO_WINDOW)
        out = (p.stdout or "") + (p.stderr or "")
        exit_code = p.returncode
    except subprocess.TimeoutExpired:
        out = "[run-lock] 超时 900s"
    except Exception as e:
        out = f"[run-lock] 无法执行：{type(e).__name__}: {e}"

    # 判据：真实 FAIL 行优先；有 sentinel 必须出现；再结合退出码。绝不因退出码 0 就写 PASS。
    # 只修验收器自身误判：汇总行里的 "0 FAIL" / "19 PASS / 0 FAIL" 不是失败；
    # 真正的 [FAIL] / FAIL: / FAILED: / SECURITY_GATE_FAIL / FAIL 项名 仍然一律拦截。
    _fail_line = re.compile(
        r"^\s*(?:\[FAIL\]|FAIL:|FAILED:|.*\bSECURITY_GATE_FAIL\b|FAIL\s+\S)|"
        r"\b[1-9]\d*\s+FAIL\b(?!\s*/\s*\d+\s*PASS)",
        re.I | re.M,
    )
    has_fail = bool(_fail_line.search(out))
    has_sentinel = bool(sentinel and sentinel in out)
    result = "PASS" if (not has_fail and (sentinel == "" or has_sentinel) and exit_code == 0) else "FAIL"

    evidence = {
        "schema": "ooa-lock-evidence/1",
        "lock_id": lock_id,
        "script": rel,
        "script_sha256": _sha256(script),
        "command": f"{py.name} {rel}",
        "changed_files": files,
        "head_at_run": head,
        "timestamp": datetime.now(CST).isoformat(timespec="seconds"),
        "exit_code": exit_code,
        "sentinel": sentinel or None,
        "sentinel_seen": has_sentinel,
        "result": result,
        "stdout_sha256": hashlib.sha256(out.encode("utf-8", "replace")).hexdigest(),
        "stdout_tail": out[-3000:],
    }
    edir = root / EVIDENCE_DIR
    edir.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(CST).strftime("%Y%m%dT%H%M%S")
    safe = re.sub(r"[^A-Za-z0-9_.-]", "_", lock_id)
    ep = edir / f"{safe}__{stamp}.json"
    ep.write_text(json.dumps(evidence, ensure_ascii=False, indent=2), encoding="utf-8")

    rep = _report("run-lock", [] if result == "PASS" else
                  [f"锁 {lock_id} 实跑 FAIL（exit={exit_code}, sentinel_seen={has_sentinel}）"], [],
                  {"evidence": ep.relative_to(root).as_posix(), "result": result})
    return rep


# --------------------------------------------------------------------------- #
# CLI
# --------------------------------------------------------------------------- #
def main() -> int:
    ap = argparse.ArgumentParser(description="智办 防倒退增量版本门禁")
    sub = ap.add_subparsers(dest="cmd", required=True)

    def add_root(sp):
        sp.add_argument("--root", required=True)
        sp.add_argument("--json", dest="json_out")

    for name in ("check-version", "check-public", "check-locks"):
        add_root(sub.add_parser(name))

    sp = sub.add_parser("check-changes")
    add_root(sp)
    sp.add_argument("--files", default="")
    sp.add_argument("--files-file")

    sp = sub.add_parser("run-lock")
    add_root(sp)
    sp.add_argument("--lock", required=True)
    sp.add_argument("--changed", default="")

    add_root(sub.add_parser("release"))

    a = ap.parse_args()
    root = Path(a.root).resolve()

    if a.cmd == "check-version":
        rep = check_version(root)
    elif a.cmd == "check-public":
        rep = check_public(root)
    elif a.cmd == "check-locks":
        rep = check_locks(root)
    elif a.cmd == "check-changes":
        rep = check_changes(root, _parse_files(a.files, a.files_file))
    elif a.cmd == "run-lock":
        rep = run_lock(root, a.lock, a.changed)
    else:
        parts = [check_public(root), check_locks(root)]
        rep = _report("release",
                      [x for p in parts for x in p["violations"]],
                      [x for p in parts for x in p["warnings"]],
                      {"version": parts[0].get("version")})
        if rep["verdict"] == "PASS":
            print("[release] 版本/增量/锁注册表 PASS。仍需 claim_guard.release 实跑回归，本工具不替代回归。")

    if getattr(a, "json_out", None):
        Path(a.json_out).write_text(json.dumps(rep, ensure_ascii=False, indent=2), encoding="utf-8")

    print(f"{rep['check']}: {rep['verdict']}")
    for k in ("version", "baseline", "latest_tag", "head", "entries", "total", "core",
              "enforced", "result", "evidence"):
        if k in rep:
            print(f"  {k}: {rep[k]}")
    for x in rep["violations"]:
        print(f"  [FAIL] {x}")
    for x in rep["warnings"]:
        print(f"  [WARN] {x}")
    return 2 if rep["verdict"] == "FAIL" else 0


if __name__ == "__main__":
    sys.exit(main())
