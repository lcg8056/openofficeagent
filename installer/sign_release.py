# -*- coding: utf-8 -*-
"""Ed25519 发布包签名工具：生成密钥对 / 签名 / 验签。

🔴 边界（不可放宽）：
  - 私钥只在私域目录 private-state/signing/，绝不进安装包、绝不进任何 git；
  - 公钥随包分发到 installer/update_public_key.pem，是客户端 updater 的默认验签路径；
  - 密钥已存在时 keygen 一律拒绝覆盖，防止悄无声息换钥导致已发版本全部失效。

用法（必须用项目 .venv）：
    .venv\\Scripts\\python.exe installer/sign_release.py keygen
    .venv\\Scripts\\python.exe installer/sign_release.py sign installer/Output/OpenOfficeAgent-Win64-1.0.1.zip
    .venv\\Scripts\\python.exe installer/sign_release.py verify installer/Output/OpenOfficeAgent-Win64-1.0.1.zip
    .venv\\Scripts\\python.exe installer/sign_release.py verify <zip> --sig <sig> --key <pem>
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PRIVATE_KEY = ROOT / "private-state" / "signing" / "ooa-update-private.pem"
PUBLIC_KEY = ROOT / "installer" / "update_public_key.pem"


def _load_private():
    from cryptography.hazmat.primitives import serialization
    if not PRIVATE_KEY.is_file():
        raise FileNotFoundError(f"缺少私钥：{PRIVATE_KEY}")
    key = serialization.load_pem_private_key(PRIVATE_KEY.read_bytes(), password=None)
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
    if not isinstance(key, Ed25519PrivateKey):
        raise TypeError("私钥不是 Ed25519 格式")
    return key


def _load_public(path: Path):
    from cryptography.hazmat.primitives import serialization
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
    if not path.is_file():
        raise FileNotFoundError(f"缺少公钥：{path}")
    key = serialization.load_pem_public_key(path.read_bytes())
    if not isinstance(key, Ed25519PublicKey):
        raise TypeError("公钥不是 Ed25519 格式")
    return key


def keygen() -> int:
    from cryptography.hazmat.primitives import serialization
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
    if PRIVATE_KEY.exists() or PUBLIC_KEY.exists():
        print("[FAIL] 密钥已存在，拒绝覆盖。人工备份并删除后才能重新生成。")
        print(f"  私钥: {PRIVATE_KEY}")
        print(f"  公钥: {PUBLIC_KEY}")
        return 1
    PRIVATE_KEY.parent.mkdir(parents=True, exist_ok=True)
    priv = Ed25519PrivateKey.generate()
    PRIVATE_KEY.write_bytes(priv.private_bytes(
        encoding=serialization.Encoding.PEM,
        format=serialization.PrivateFormat.PKCS8,
        encryption_algorithm=serialization.NoEncryption(),
    ))
    PUBLIC_KEY.write_bytes(priv.public_key().public_bytes(
        encoding=serialization.Encoding.PEM,
        format=serialization.PublicFormat.SubjectPublicKeyInfo,
    ))
    print(f"[OK] 私钥（私域，绝不入包/入库）: {PRIVATE_KEY}")
    print(f"[OK] 公钥（随包分发）: {PUBLIC_KEY}")
    print("[提示] 请离线备份私钥；丢失后所有已发版本无法验签升级。")
    return 0


def sign(target: Path, sig: Path | None = None) -> int:
    if not target.is_file():
        print(f"[FAIL] 待签名文件不存在: {target}")
        return 1
    out = sig or Path(str(target) + ".sig")
    key = _load_private()
    out.write_bytes(key.sign(target.read_bytes()))
    print(f"[OK] 签名: {out}")
    return 0


def verify(target: Path, sig: Path | None = None, key_path: Path | None = None) -> int:
    if not target.is_file():
        print(f"[FAIL] 待验文件不存在: {target}")
        return 1
    sig = sig or Path(str(target) + ".sig")
    if not sig.is_file():
        print(f"[FAIL] 缺少签名: {sig}")
        return 1
    key = _load_public(key_path or PUBLIC_KEY)
    from cryptography.exceptions import InvalidSignature
    try:
        key.verify(sig.read_bytes(), target.read_bytes())
    except InvalidSignature:
        print("[FAIL] Ed25519 验签失败：包已被篡改或签名不匹配")
        return 1
    print("[PASS] Ed25519 验签通过")
    return 0


def main(argv: list[str]) -> int:
    if len(argv) < 2:
        print(__doc__)
        return 2
    cmd = argv[1]
    if cmd == "keygen":
        return keygen()
    if cmd in ("sign", "verify"):
        target = Path(argv[2]).resolve() if len(argv) > 2 else None
        if target is None:
            print(f"[FAIL] {cmd} 需要指定文件路径")
            return 2
        sig = None
        key_path = None
        for i, arg in enumerate(argv[3:], 3):
            if arg == "--sig" and i + 1 < len(argv):
                sig = Path(argv[i + 1]).resolve()
            if arg == "--key" and i + 1 < len(argv):
                key_path = Path(argv[i + 1]).resolve()
        return sign(target, sig) if cmd == "sign" else verify(target, sig, key_path)
    print(f"[FAIL] 未知命令: {cmd}")
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv))
