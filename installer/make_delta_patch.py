# -*- coding: utf-8 -*-
"""增量补丁生成 + 签名（升级器构建侧，2026-12-11）。

用法（必须用项目 .venv）：
    .venv\\Scripts\\python.exe installer/make_delta_patch.py <from> <to> \\
        --new-src dist/智办 --out installer/Output/delta

输入：
    installer/version_manifests/v<from>.manifest.json  （旧版基线，必须已归档）
    installer/version_manifests/v<to>.manifest.json    （新版 manifest，可由 make_version_manifest.py 生成）
    （manifest 单独放 version_manifests/，避免污染 version_history 的 ooa-increment/1 条目目录）
    --new-src                                        （新版产物目录，取变更文件的真实字节）

输出：
    <out>/<from>-to-<to>.zip       增量包（只含 add/update 文件）
    <out>/<from>-to-<to>.patch.json  补丁清单（含 delete 列表与逐文件 sha256）
    <out>/*.sig                      Ed25519 签名（私钥不出私域）

🔴 边界：
  - 旧 manifest 缺失 → 拒绝生成（fail-closed，禁止"假设旧包一致"）；
  - 版本号必须 to > from，拒绝降级/同版本；
  - 私钥只在 private-state/signing/，公钥 installer/update_public_key.pem；
  - delete 动作只写清单，不携带文件；客户端升级器按清单删除。
"""
from __future__ import annotations

import argparse
import io
import json
import sys
import zipfile
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MANIFESTS = ROOT / "installer" / "version_manifests"
SCHEMA = "ooa-delta/1"


def _ver(v: str) -> tuple[int, ...]:
    import re
    if not re.fullmatch(r"\d+\.\d+\.\d+", v or ""):
        raise ValueError(f"版本号非法: {v!r}")
    return tuple(int(x) for x in v.split("."))


def _load_manifest(version: str) -> dict:
    p = MANIFESTS / f"v{version}.manifest.json"
    if not p.is_file():
        raise FileNotFoundError(f"缺旧版 manifest {p.name}（须先用 make_version_manifest.py 归档）")
    d = json.loads(p.read_text(encoding="utf-8"))
    if str(d.get("version")) != version or not isinstance(d.get("files"), dict):
        raise ValueError(f"manifest 内容非法或版本不符: {p.name}")
    return d


def compute_delta(old: dict, new: dict) -> tuple[dict, list[str]]:
    """返回 (patch_meta, 需要打包的相对路径列表)。"""
    of, nf = old["files"], new["files"]
    files = {}
    payload = []
    for rel, meta in nf.items():
        prev = of.get(rel)
        if prev is None:
            files[rel] = {"action": "add", "sha256": meta["sha256"], "size": meta["size"]}
            payload.append(rel)
        elif prev.get("sha256") != meta["sha256"]:
            files[rel] = {"action": "update", "sha256": meta["sha256"], "size": meta["size"]}
            payload.append(rel)
    for rel in of:
        if rel not in nf:
            files[rel] = {"action": "delete", "sha256": "", "size": 0}
    meta = {
        "schema": SCHEMA,
        "from": old["version"],
        "to": new["version"],
        "base_manifest_sha256": "",  # 调用方填：旧 manifest 文件字节的 sha256
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "file_count": len(files),
        "add_count": sum(1 for x in files.values() if x["action"] == "add"),
        "update_count": sum(1 for x in files.values() if x["action"] == "update"),
        "delete_count": sum(1 for x in files.values() if x["action"] == "delete"),
        "files": files,
    }
    return meta, sorted(payload)


def build_patch(frm: str, to: str, new_src: Path, out_dir: Path, sign: bool = True) -> dict:
    if _ver(to) <= _ver(frm):
        raise ValueError(f"拒绝降级或同版本补丁: {frm} -> {to}")
    old = _load_manifest(frm)
    new = _load_manifest(to)
    if not new_src.is_dir():
        raise FileNotFoundError(f"新版产物目录不存在: {new_src}")

    import hashlib
    old_bytes = (MANIFESTS / f"v{frm}.manifest.json").read_bytes()
    meta, payload = compute_delta(old, new)
    meta["base_manifest_sha256"] = hashlib.sha256(old_bytes).hexdigest()

    out_dir.mkdir(parents=True, exist_ok=True)
    zip_path = out_dir / f"{frm}-to-{to}.zip"
    json_path = out_dir / f"{frm}-to-{to}.patch.json"

    buf = io.BytesIO()
    missing = []
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED, compresslevel=6) as zf:
        for rel in payload:
            src = new_src / Path(rel)
            if not src.is_file():
                missing.append(rel)
                continue
            zf.write(src, rel)
    if missing:
        raise FileNotFoundError(f"新版产物缺文件（前 5）: {missing[:5]}（共 {len(missing)}）")
    zip_bytes = buf.getvalue()
    zip_path.write_bytes(zip_bytes)

    json_path.write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")

    sigs = []
    if sign:
        # 直接脚本运行时 ROOT 未必在 sys.path；按文件路径加载现有 Ed25519 工具
        import importlib.util
        _spec = importlib.util.spec_from_file_location(
            "ooa_sign_release", ROOT / "installer" / "sign_release.py")
        sign_release = importlib.util.module_from_spec(_spec)
        _spec.loader.exec_module(sign_release)
        for target, sig_name in ((zip_path, zip_path.name + ".sig"),
                                 (json_path, json_path.name + ".sig")):
            sig_path = out_dir / sig_name
            rc = sign_release.sign(target, sig_path)
            if rc != 0:
                raise RuntimeError(f"签名失败: {target.name}")
            sigs.append(sig_path.name)

    return {
        "zip": zip_path.name,
        "patch_json": json_path.name,
        "signatures": sigs,
        "zip_sha256": hashlib.sha256(zip_bytes).hexdigest(),
        "zip_size": len(zip_bytes),
        "summary": {k: meta[k] for k in ("from", "to", "add_count", "update_count", "delete_count")},
    }


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="生成签名增量补丁")
    ap.add_argument("frm", help="旧版本 x.y.z")
    ap.add_argument("to", help="新版本 x.y.z")
    ap.add_argument("--new-src", default="dist/智办", help="新版产物目录")
    ap.add_argument("--out", default="installer/Output/delta", help="输出目录")
    ap.add_argument("--no-sign", action="store_true", help="仅测试用：不签名（生产禁用）")
    a = ap.parse_args(argv)

    src = Path(a.new_src)
    if not src.is_absolute():
        src = ROOT / src
    out = Path(a.out)
    if not out.is_absolute():
        out = ROOT / out

    try:
        rep = build_patch(a.frm, a.to, src, out, sign=not a.no_sign)
    except Exception as e:
        print(f"[FAIL] 增量包生成失败: {type(e).__name__}: {e}")
        return 1
    print(f"[OK] 增量包: {out / rep['zip']}")
    print(f"     清单: {out / rep['patch_json']}")
    print(f"     签名: {', '.join(rep['signatures']) or '(未签名/测试)'}")
    print(f"     sha256={rep['zip_sha256']} size={rep['zip_size']:,}")
    print(f"     摘要: {rep['summary']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
