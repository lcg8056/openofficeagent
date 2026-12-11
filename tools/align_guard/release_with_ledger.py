#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""发布前纳管包装器（不执行发布动作，只做登记→核对→提炼）。

用户要求（2026-12-11）：
  1. 所有在线改动自动纳入未发布版本（record）；
  2. 发布前强制核对，漏登记 fail-closed（guard）；
  3. 发布前把更新内容提炼出来给用户查看核对（brief）。

本脚本把三步串成一条命令，并额外跑 version_guard.release 确认版本线自洽。
🔴 它不打 tag、不出包、不上传、不改生产——发布动作仍须用户看过 brief 后确认。

用法：
  python release_with_ledger.py --root H:/ooa [--json brief.json]
退出码：0=纳管核对通过（可继续发布流程）；2=FAIL（漏登记/版本线错误）。
"""
from __future__ import annotations

import argparse
import importlib.util
import subprocess
import sys
from pathlib import Path

ROOT_DEFAULT = "H:/ooa"
_NO_WINDOW = (getattr(subprocess, "CREATE_NO_WINDOW", 0)
              if sys.platform == "win32" else 0)


def _load(root: Path, name: str, path: str):
    spec = importlib.util.spec_from_file_location(name, root / path)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="发布前改动纳管：登记→核对→提炼")
    ap.add_argument("--root", default=ROOT_DEFAULT)
    ap.add_argument("--json", default="", dest="json_out", help="brief JSON 输出路径")
    a = ap.parse_args(argv)
    root = Path(a.root).resolve()
    py = root / ".venv" / "Scripts" / "python.exe"
    py = str(py) if py.exists() else sys.executable
    ledger_py = root / "tools" / "align_guard" / "change_ledger.py"

    def run(*args: str) -> int:
        p = subprocess.run([py, str(ledger_py), *args], cwd=str(root),
                           creationflags=_NO_WINDOW)
        return p.returncode

    print("=" * 60)
    print("发布前改动纳管 · 第 1/3 步：自动登记在途改动")
    print("=" * 60)
    if run("record", "--root", str(root)) != 0:
        print("[RELEASE_LEDGER_FAIL] 自动登记失败")
        return 2

    print("=" * 60)
    print("发布前改动纳管 · 第 2/3 步：强制核对（漏登记即拒绝）")
    print("=" * 60)
    if run("guard", "--root", str(root)) != 0:
        print("[RELEASE_LEDGER_FAIL] 核对未通过，禁止进入发布流程")
        return 2

    print("=" * 60)
    print("发布前改动纳管 · 第 3/3 步：提炼更新内容供用户核对")
    print("=" * 60)
    brief_args = ["brief", "--root", str(root)]
    if a.json_out:
        brief_args += ["--json", a.json_out]
    if run(*brief_args) != 0:
        print("[RELEASE_LEDGER_FAIL] 摘要提炼失败")
        return 2

    # 版本线自洽（不改，只读核对）
    vg = root / "tools" / "align_guard" / "version_guard.py"
    p = subprocess.run([py, str(vg), "release", "--root", str(root)],
                       cwd=str(root), capture_output=True, text=True,
                       creationflags=_NO_WINDOW)
    for line in (p.stdout or "").splitlines():
        if "release: PASS" in line or "release: FAIL" in line or "[FAIL]" in line:
            print(line)
    if p.returncode != 0 or "release: FAIL" in (p.stdout or ""):
        print("[RELEASE_LEDGER_FAIL] 版本线 release 校验未通过")
        return 2

    print("=" * 60)
    print("✅ 纳管核对完成：改动已全部登记、核对通过、摘要已产出。")
    print("🔴 请用户逐条核对上方摘要；确认后才可执行打 tag / 出包 / 上传。")
    print("   本工具未执行任何发布动作。")
    print("=" * 60)
    return 0


if __name__ == "__main__":
    sys.exit(main())
