# -*- coding: utf-8 -*-
"""
发布校验和生成器
用法：python installer/make_checksums.py [dist_dir]
对发布产物（安装包/便携包）生成 SHA256 校验和并写入 SHA256SUMS.txt
"""
import hashlib
import os
import sys
from pathlib import Path


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def main():
    # 发布产物目录：installer/Output（安装包）与 dist（便携/工具）
    dirs = [Path(p) for p in sys.argv[1:]] or [Path("installer/Output"), Path("dist")]
    artifacts = []
    for d in dirs:
        if not d.exists():
            print(f"目录不存在: {d}")
            continue
        for p in sorted(d.iterdir()):
            if p.is_file() and p.suffix.lower() in (".exe", ".zip"):
                artifacts.append(p)

    if not artifacts:
        print("未找到发布产物（.exe / .zip）")
        sys.exit(1)

    lines = []
    for p in artifacts:
        digest = sha256(p)
        size = p.stat().st_size
        print(f"  {digest}  {p.name}  ({size:,} bytes)")
        lines.append(f"{digest}  {p.name}")

    out = Path("SHA256SUMS.txt") if len(sys.argv) == 1 else dirs[0] / "SHA256SUMS.txt"
    out.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"\n已写入: {out}（{len(lines)} 个文件）")


if __name__ == "__main__":
    main()
