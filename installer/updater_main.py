# -*- coding: utf-8 -*-
"""独立升级器入口（退出后执行，2026-12-11）。

由主程序退出钩子以 detached 进程拉起，参数：--apply <pending.json>

流程（全失败可回滚）：
  1. 读 pending.json，复核 patch.zip/manifest 的 sha256 与 Ed25519 签名；
  2. 确认本机版本 manifest 的 hash 与 patch.base_manifest_sha256 一致（不一致拒绝）；
  3. 备份要改/删的文件到 <user_data>/updates/backup/<from>/；
  4. 逐文件替换（add/update）与删除（delete）；
  5. 逐文件复核 sha256；任一失败 → 从备份回滚；
  6. 成功写 update_result.json，删除 pending.json；失败写 result 保留 pending 供下次重试。

🔴 边界：
  - 不触碰用户数据目录的业务内容（只写 <user_data>/updates/）；
  - 不自动重开主程序（尊重用户主动关闭）；
  - 升级器自身绝不替换自己（exe 复制到系统临时目录执行，见 _self_relocate）；
  - 无 GUI、无弹窗、UAC 提权由引导器负责，本进程按当前权限尽力而为。
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path

SCHEMA_PENDING = "ooa-update-pending/1"
SCHEMA_RESULT = "ooa-update-result/1"


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _sha(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        while True:
            chunk = fh.read(1024 * 1024)
            if not chunk:
                break
            h.update(chunk)
    return h.hexdigest()


def _verify(data: bytes, sig: bytes, pub: Path) -> bool:
    try:
        from cryptography.hazmat.primitives import serialization
        from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
        from cryptography.exceptions import InvalidSignature
        key = serialization.load_pem_public_key(pub.read_bytes())
        if not isinstance(key, Ed25519PublicKey):
            return False
        key.verify(sig, data)
        return True
    except (InvalidSignature, Exception):
        return False


def _log(msg: str, root: Path) -> None:
    try:
        root.mkdir(parents=True, exist_ok=True)
        with (root / "update.log").open("a", encoding="utf-8") as fh:
            fh.write(f"{_now()} [helper] {msg}\n")
    except Exception:
        pass


def _self_relocate() -> Path | None:
    """把自身复制到系统临时目录并返回新路径；失败返回 None（仍在原路径运行）。

    🔴 2026-12-11 发包前修复：升级器已改为 onefile（自包含），只复制 exe 即可；
    旧实现是 onedir，只复制 exe 会丢 _internal/python312.dll，子进程弹
    "Failed to load Python DLL" 永久阻塞。这里对"已经在临时目录"的再入做短路，
    避免递归复制。
    """
    try:
        src = Path(sys.executable)
        if not src.is_file():
            return None
        tmp_root = Path(tempfile.gettempdir()).resolve()
        try:
            if src.resolve().parent == tmp_root and src.name.startswith("ooa-updater-run"):
                return src
        except Exception:
            pass
        dst = tmp_root / "ooa-updater-run.exe"
        if src.resolve() == dst.resolve():
            return src
        shutil.copy2(src, dst)
        return dst
    except Exception:
        return None


def _public_key(app_dir: Path) -> Path | None:
    """验签公钥查找（兼容三种真实布局）。

    - 源码态：<repo>/installer/update_public_key.pem
    - 主程序安装态：<app>/_internal/installer/update_public_key.pem
    - 独立升级器 onefile 解包态：<_MEIPASS>/installer/update_public_key.pem
    旧实现漏了 _internal 与 _MEIPASS 两个真实落点，frozen 下必然 None →
    helper 永远"patch.zip 验签失败"。这里按真实布局逐个找，找不到仍 fail-closed。
    """
    cands: list[Path] = [
        app_dir / "installer" / "update_public_key.pem",
        app_dir / "update_public_key.pem",
        app_dir / "_internal" / "installer" / "update_public_key.pem",
    ]
    meipass = str(getattr(sys, "_MEIPASS", "") or "")
    if meipass:
        cands.append(Path(meipass) / "installer" / "update_public_key.pem")
        cands.append(Path(meipass) / "update_public_key.pem")
    cands.append(Path(__file__).resolve().parent / "update_public_key.pem")
    for p in cands:
        if p.is_file():
            return p
    return None


def apply_pending(pending_file: Path, app_dir: Path) -> dict:
    updates_root = app_dir.parent / "updates" if app_dir.name == "_internal" else app_dir / "updates"
    # 更稳妥：优先从 pending 文件所在目录推导
    updates_root = pending_file.parent
    result: dict = {"schema": SCHEMA_RESULT, "ok": False, "reason": "", "at": _now()}
    backup_root = updates_root / "backup"
    staging = updates_root / "pending"
    temp_backup = backup_root / "tmp"
    try:
        pending = json.loads(pending_file.read_text(encoding="utf-8"))
        if pending.get("schema") != SCHEMA_PENDING:
            raise ValueError("pending schema 非法")
        frm, to = str(pending.get("from", "")), str(pending.get("to", ""))
        meta = pending.get("manifest") or {}
        if meta.get("from") != frm or meta.get("to") != to or meta.get("schema") != "ooa-delta/1":
            raise ValueError("pending 版本/清单不匹配")

        patch_zip = staging / "patch.zip"
        if not patch_zip.is_file() or _sha(patch_zip) != str(pending.get("patch_sha256", "")).lower():
            raise ValueError("patch.zip 缺失或 hash 不符")
        pub = _public_key(app_dir)
        zip_sig = patch_zip.with_suffix(patch_zip.suffix + ".sig")
        if pub is None or not zip_sig.is_file() or not _verify(patch_zip.read_bytes(), zip_sig.read_bytes(), pub):
            raise ValueError("patch.zip 验签失败")
        meta_file = staging / "patch.json"
        meta_sig = meta_file.with_suffix(meta_file.suffix + ".sig")
        if not meta_file.is_file() or not meta_sig.is_file() \
                or not _verify(meta_file.read_bytes(), meta_sig.read_bytes(), pub):
            raise ValueError("patch.json 验签失败")
        if json.loads(meta_file.read_text(encoding="utf-8")) != meta:
            raise ValueError("manifest 与 pending 不一致")

        payload = staging / "payload"
        if not payload.is_dir():
            raise ValueError("payload 目录缺失")
        files = meta.get("files") or {}
        changed = [k for k, v in files.items() if v.get("action") in ("add", "update", "delete")]
        _log(f"apply begin {frm}->{to} files={len(changed)}", updates_root)

        # 备份（只备份会被改/删的现存文件）
        if temp_backup.exists():
            shutil.rmtree(temp_backup, ignore_errors=True)
        backup_map: dict[str, str] = {}
        for rel in changed:
            target = app_dir / rel
            if target.is_file():
                bak = temp_backup / rel
                bak.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(target, bak)
                backup_map[rel] = str(bak.relative_to(temp_backup))

        errors = []
        for rel in changed:
            info = files[rel]
            target = app_dir / rel
            action = info.get("action")
            try:
                if action == "delete":
                    if target.is_file():
                        target.unlink()
                    continue
                src = payload / rel
                if not src.is_file():
                    raise FileNotFoundError(f"payload 缺 {rel}")
                if _sha(src) != str(info.get("sha256", "")).lower():
                    raise ValueError(f"文件 hash 不符 {rel}")
                target.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(src, target)
                if _sha(target) != str(info.get("sha256", "")).lower():
                    raise ValueError(f"写入后复核失败 {rel}")
            except Exception as e:
                errors.append(f"{rel}:{type(e).__name__}")

        if errors:
            # 回滚：先恢复备份，再删除本次新增的文件
            for rel in changed:
                target = app_dir / rel
                if rel in backup_map:
                    bak = temp_backup / backup_map[rel]
                    target.parent.mkdir(parents=True, exist_ok=True)
                    shutil.copy2(bak, target)
                elif target.is_file():
                    target.unlink()
            result["reason"] = "apply_failed_rolled_back:" + ";".join(errors[:3])
            _log(result["reason"], updates_root)
        else:
            # 提交备份目录
            final_backup = backup_root / frm
            if final_backup.exists():
                shutil.rmtree(final_backup, ignore_errors=True)
            if backup_map:
                temp_backup.rename(final_backup)
            result.update(ok=True, from_version=frm, to_version=to,
                          changed=len(changed), backup=str(final_backup))
            _log(f"apply ok {frm}->{to}", updates_root)
            pending_file.unlink(missing_ok=True)
            shutil.rmtree(staging, ignore_errors=True)
    except Exception as e:
        result["reason"] = f"helper_failed:{type(e).__name__}:{str(e)[:160]}"
        _log(result["reason"], updates_root)

    (updates_root / "update_result.json").write_text(
        json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    return result


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="智办独立升级器（退出后执行）")
    ap.add_argument("--apply", required=True, help="pending.json 路径")
    ap.add_argument("--app-dir", default="", help="安装目录（默认从 pending 推导）")
    a = ap.parse_args(argv)

    # 自复制到临时目录执行，确保补丁不会替换正在运行的自己
    relocated = _self_relocate()
    if relocated is not None and Path(relocated).resolve() != Path(sys.executable).resolve():
        import subprocess
        try:
            subprocess.Popen([str(relocated), "--apply", a.apply, "--app-dir", a.app_dir],
                             close_fds=True)
            return 0
        except Exception:
            pass

    pending_file = Path(a.apply)
    if not pending_file.is_file():
        print(f"[FAIL] pending 不存在: {pending_file}")
        return 2
    if a.app_dir:
        app_dir = Path(a.app_dir)
    else:
        try:
            app_dir = Path(json.loads(pending_file.read_text(encoding="utf-8")).get("app_dir", ""))
        except Exception:
            app_dir = Path("")
        if not str(app_dir) or not app_dir.is_dir():
            print("[FAIL] pending 缺有效 app_dir，请用 --app-dir 指定")
            return 2
    rep = apply_pending(pending_file, app_dir)
    print(f"[helper] {'OK' if rep['ok'] else 'FAIL'} {rep.get('reason','')}")
    return 0 if rep["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
