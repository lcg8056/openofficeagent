# -*- coding: utf-8 -*-
"""出包后取证（2026-12-11）：manifest / 增量包 / 签名 / 发布清单。

用法（出包完成后）：
    .venv\\Scripts\\python.exe installer/finalize_release_artifacts.py 1.0.15

只做本地产物处理，不上传、不碰生产、不打 tag。
"""
from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "installer" / "Output"


def _load(name: str, rel: str):
    spec = importlib.util.spec_from_file_location(name, ROOT / rel)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def _sha(p: Path) -> str:
    h = hashlib.sha256()
    with p.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="出包后取证")
    ap.add_argument("version", help="版本号 x.y.z")
    ap.add_argument("--prev", default="", help="上一版本（生成增量包用）")
    a = ap.parse_args(argv)
    ver = a.version

    report: dict = {"version": ver, "generated_at": datetime.now(timezone.utc).isoformat(),
                    "artifacts": [], "signatures": [], "errors": []}

    # 1) 出包产物 SHA256 + 验签
    products = [p for p in OUT.iterdir() if p.is_file() and (
        p.name.endswith(".zip") or p.name.endswith(".exe")) and ver in p.name]
    sign = _load("ooa_sign_release", "installer/sign_release.py")
    for p in sorted(products):
        item = {"file": p.name, "bytes": p.stat().st_size, "sha256": _sha(p)}
        sig = Path(str(p) + ".sig")
        if sig.is_file():
            item["sig"] = sig.name
            try:
                # 复用 sign_release 的 verify 子命令语义
                import subprocess
                py = ROOT / ".venv" / "Scripts" / "python.exe"
                exe = str(py) if py.exists() else sys.executable
                r = subprocess.run([exe, str(ROOT / "installer/sign_release.py"),
                                    "verify", str(p)], cwd=str(ROOT),
                                   capture_output=True, text=True, timeout=60)
                item["verify"] = "PASS" if r.returncode == 0 and "PASS" in (r.stdout or "") else "FAIL"
            except Exception as e:
                item["verify"] = f"ERR:{type(e).__name__}"
        report["artifacts"].append(item)

    # 2) 1.0.15 manifest（从 dist/智办 归档）
    dist = ROOT / "dist" / "智办"
    if dist.is_dir():
        try:
            mm = _load("ooa_make_manifest", "installer/make_version_manifest.py")
            data = mm.build_manifest(dist, ver)
            # manifest 放 version_manifests/（不进 version_history/ 避免 check_increments 误判）
            out = ROOT / "installer" / "version_manifests" / f"v{ver}.manifest.json"
            out.parent.mkdir(parents=True, exist_ok=True)
            out.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
            report["manifest"] = str(out.relative_to(ROOT))
            report["manifest_files"] = data.get("file_count")
        except Exception as e:
            report["errors"].append(f"manifest: {type(e).__name__}: {e}")

    # 3) 增量包
    if a.prev:
        try:
            dp = _load("ooa_make_delta", "installer/make_delta_patch.py")
            rep = dp.build_patch(a.prev, ver, dist, OUT / "delta", sign=True)
            report["delta"] = rep
        except Exception as e:
            report["errors"].append(f"delta: {type(e).__name__}: {e}")

    out = OUT / f"release_artifacts_{ver}.json"
    out.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"[OK] 取证报告: {out.relative_to(ROOT)}")
    for item in report["artifacts"]:
        print(f"  {item['file']}  {item['bytes']:,} B  sha256={item['sha256'][:16]}…  "
              f"验签={item.get('verify', '无签名')}")
    if report["errors"]:
        print(f"  [WARN] {len(report['errors'])} 项错误:")
        for e in report["errors"]:
            print("   -", e)
    return 1 if report["errors"] else 0


if __name__ == "__main__":
    sys.exit(main())
