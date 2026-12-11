# -*- coding: utf-8 -*-
"""逐文件 SHA256 manifest 生成器（升级器构建侧，2026-12-11）。

用法（必须用项目 .venv）：
    .venv\\Scripts\\python.exe installer/make_version_manifest.py <版本> --src dist/智办

输出：installer/version_manifests/v<版本>.manifest.json
（不放 installer/version_history/：那里是 ooa-increment/1 条目目录，v*.json 会被
version_guard.check_increments 当成增量条目校验，manifest 的 schema 不同会误判 FAIL。）
格式：{schema, version, source_root, generated_at, files:{相对路径:{sha256,size,mtime_utc}}}

🔴 边界：
  - 只读扫描 --src，绝不修改被扫描目录；
  - 排除升级器自身的暂存/日志（这些是运行时产物，不属于发布内容）；
  - manifest 是增量补丁的唯一基线，每个已发布版本必须归档一份；
  - 不读私钥、不签名——签名由 make_delta_patch.py 统一处理。
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCHEMA = "ooa-version-manifest/1"
OUT_DIR = ROOT / "installer" / "version_manifests"

# 这些是运行时/临时产物，不进发布 manifest（与 installer/packaging_rules.py 的排除意图一致）
_EXCLUDE_DIR_NAMES = {"__pycache__", "logs", "updates", ".cache_updates"}
_EXCLUDE_SUFFIXES = {".bak", ".tmp", ".part", ".pyc"}
_EXCLUDE_FILE_NAMES = {"app.log", "startup.log", "debug.log"}
# 升级器在用户侧写的状态文件绝不进包
_EXCLUDE_REL_PARTS = ("updates/", "logs/")

# 🔴 2026-12-11 发包前修复：private-core 是 pyc-only 外置（stage_private_core.py
# 只产 .pyc），旧规则把 .pyc 全排除 → manifest/delta 永远漏掉桌面孪生改动。
# 只对 private-core 放行 .pyc；其它目录的 __pycache__ 仍排除（避免包里 900+ 缓存）。
_PRIVATE_CORE_PYC_PREFIX = "private-core/"


def _excluded(rel: str) -> bool:
    parts = rel.split("/")
    if any(p in _EXCLUDE_DIR_NAMES for p in parts[:-1]):
        return True
    name = parts[-1]
    if name in _EXCLUDE_FILE_NAMES:
        return True
    suffix = Path(name).suffix.lower()
    if suffix in _EXCLUDE_SUFFIXES:
        # private-core 没有 .py 源，只有 .pyc；它们是发布内容，不是缓存。
        if suffix == ".pyc" and rel.startswith(_PRIVATE_CORE_PYC_PREFIX):
            return False
        return True
    return any(rel.startswith(x) for x in _EXCLUDE_REL_PARTS)


def build_manifest(src: Path, version: str) -> dict:
    if not src.is_dir():
        raise FileNotFoundError(f"源目录不存在: {src}")
    if not re_version(version):
        raise ValueError(f"版本号非法（需 x.y.z）: {version!r}")

    files = {}
    count = 0
    total = 0
    for p in sorted(src.rglob("*")):
        if not p.is_file():
            continue
        rel = p.relative_to(src).as_posix()
        if _excluded(rel):
            continue
        h = hashlib.sha256()
        size = 0
        with p.open("rb") as fh:
            while True:
                chunk = fh.read(1024 * 1024)
                if not chunk:
                    break
                h.update(chunk)
                size += len(chunk)
        files[rel] = {
            "sha256": h.hexdigest(),
            "size": size,
            "mtime_utc": datetime.fromtimestamp(p.stat().st_mtime, timezone.utc).isoformat(),
        }
        count += 1
        total += size

    return {
        "schema": SCHEMA,
        "version": version,
        "source_root": src.name,
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "file_count": count,
        "total_bytes": total,
        "files": files,
    }


def re_version(v: str) -> bool:
    import re
    return bool(re.fullmatch(r"\d+\.\d+\.\d+", v or ""))


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="生成版本逐文件 SHA256 manifest")
    ap.add_argument("version", help="版本号 x.y.z")
    ap.add_argument("--src", default="dist/智办", help="发布产物目录（相对项目根或绝对路径）")
    ap.add_argument("--out", default="", help="输出路径（默认 installer/version_manifests/v<版本>.manifest.json）")
    a = ap.parse_args(argv)

    src = Path(a.src)
    if not src.is_absolute():
        src = ROOT / src
    out = Path(a.out) if a.out else OUT_DIR / f"v{a.version}.manifest.json"
    if not out.is_absolute():
        out = ROOT / out

    try:
        manifest = build_manifest(src, a.version)
    except Exception as e:
        print(f"[FAIL] manifest 生成失败: {type(e).__name__}: {e}")
        return 1

    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"[OK] manifest: {out}")
    print(f"     版本={a.version} 文件数={manifest['file_count']} 总字节={manifest['total_bytes']:,}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
