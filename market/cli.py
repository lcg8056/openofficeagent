"""
插件市场命令行工具
用法：
    python -m market.cli serve [--port 8765] [--data market/data]
    python -m market.cli build <插件目录> [-o 输出目录]
    python -m market.cli publish <zip包> [--url http://localhost:8765]
    python -m market.cli list [--url ...]
    python -m market.cli delete <插件ID> [--url ...]
    python -m market.cli search <关键词> [--url ...]
    python -m market.cli top [--url ...]
    python -m market.cli list-staged                # 列出暂存区待审插件
    python -m market.cli install-staged <名称> --yes   # 人工审核后从暂存区安装
"""

import argparse
import json
import os
import re
import shutil
import sys
import uuid

import requests

from market.builder import build_plugin_zip
from market.store import PluginStore

DEFAULT_URL = "http://localhost:8765"

# 仓库根（market/cli.py 的上一级）；暂存区与内置插件目录都锚定这里，不依赖 cwd
BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
STAGING_ROOT = os.path.join(BASE_DIR, "data", "plugin_staging")
PLUGINS_ROOT = os.path.join(BASE_DIR, "plugins")

# 与 plugin_generator._validate_name 同口径：字母开头，仅字母数字下划线连字符，防路径注入
_NAME_RE = re.compile(r"^[A-Za-z][A-Za-z0-9_-]{2,63}$")


# ---------- 服务端 ----------

def cmd_serve(args):
    from market.server import main as server_main

    sys.argv = [
        "market-server",
        "--host", args.host,
        "--port", str(args.port),
        "--data", args.data,
    ]
    server_main()


# ---------- 客户端 ----------

def cmd_build(args):
    zip_path = build_plugin_zip(args.plugin_dir, args.output)
    if not zip_path:
        sys.exit(1)
    print(f"[OK] 打包成功: {zip_path}")


def cmd_publish(args):
    url = args.url.rstrip("/")
    if not args.zip.endswith(".zip"):
        # 如果给的是目录，先打包
        zip_path = build_plugin_zip(args.zip)
        if not zip_path:
            sys.exit(1)
        args.zip = zip_path
    with open(args.zip, "rb") as f:
        data = f.read()
    resp = requests.post(
        f"{url}/api/plugins",
        data=data,
        headers={
            "Content-Type": "application/zip",
            "X-Filename": args.zip,
        },
        timeout=30,
    )
    if resp.status_code in (200, 201):
        result = resp.json()
        print(f"[OK] {result.get('message', '发布成功')}")
        plugin = result.get("plugin", {})
        print(f"   名称: {plugin.get('name')} 版本: {plugin.get('version')}")
        print(f"   下载地址: {plugin.get('download_url')}")
    else:
        print(f"[ERR] 发布失败 ({resp.status_code}): {resp.text[:200]}")
        sys.exit(1)


def cmd_list(args):
    url = args.url.rstrip("/")
    resp = requests.get(f"{url}/api/plugins", timeout=10)
    resp.raise_for_status()
    items = resp.json().get("items", [])
    if not items:
        print("市场为空")
        return
    print(f"{'名称':<22} {'版本':<14} {'类型':<14} {'作者':<14} {'下载':>6} {'评分':>5}")
    print("-" * 80)
    for item in items:
        print(
            f"{item.get('name',''):<22} {item.get('version',''):<14} "
            f"{item.get('type',''):<14} {item.get('author',''):<14} "
            f"{item.get('downloads',0):>6} {item.get('rating',0):>5}"
        )


def cmd_delete(args):
    url = args.url.rstrip("/")
    resp = requests.delete(f"{url}/api/plugins/{args.plugin_id}", timeout=10)
    if resp.status_code == 200:
        print(f"[OK] {resp.json().get('message', '删除成功')}")
    else:
        print(f"[ERR] 删除失败 ({resp.status_code}): {resp.text[:200]}")
        sys.exit(1)


def cmd_search(args):
    url = args.url.rstrip("/")
    resp = requests.get(
        f"{url}/api/search", params={"q": args.query, "per_page": 20}, timeout=10
    )
    resp.raise_for_status()
    data = resp.json()
    items = data.get("items", [])
    print(f"搜索 '{args.query}': 共 {data.get('total', 0)} 个结果")
    for item in items:
        print(
            f"  - {item.get('name')} v{item.get('version')} "
            f"[{item.get('type')}] 下载 {item.get('downloads')} "
            f"评分 {item.get('rating')}"
        )


def cmd_top(args):
    url = args.url.rstrip("/")
    resp = requests.get(f"{url}/api/top", params={"limit": args.limit}, timeout=10)
    resp.raise_for_status()
    items = resp.json().get("items", [])
    print(f"热门插件 TOP {len(items)}:")
    for i, item in enumerate(items, 1):
        print(
            f"  {i}. {item.get('name')} v{item.get('version')} "
            f"下载 {item.get('downloads')} 评分 {item.get('rating')}"
        )


# ---------- 暂存区安装（U5 断头路修复：生成 → 暂存 → 人工审核 → 安装） ----------

def _staged_items():
    """读暂存区：返回 [(名称, 版本, 描述, 目录)]，损坏条目如实标注。"""
    items = []
    if not os.path.isdir(STAGING_ROOT):
        return items
    for name in sorted(os.listdir(STAGING_ROOT)):
        plugin_dir = os.path.join(STAGING_ROOT, name)
        manifest_path = os.path.join(plugin_dir, "plugin.json")
        if not os.path.isfile(manifest_path):
            items.append((name, "?", "⚠ 缺 plugin.json，不是合法暂存插件", plugin_dir))
            continue
        try:
            with open(manifest_path, "r", encoding="utf-8") as f:
                data = json.load(f)
            items.append((str(data.get("name", name)),
                          str(data.get("version", "?")),
                          str(data.get("description", "")),
                          plugin_dir))
        except Exception as e:
            items.append((name, "?", f"⚠ plugin.json 解析失败: {e}", plugin_dir))
    return items


def cmd_list_staged(args):
    items = _staged_items()
    if not items:
        print("暂存区为空（data/plugin_staging/）")
        return
    print(f"暂存区待审插件 {len(items)} 个：")
    for name, version, desc, plugin_dir in items:
        print(f"  - {name}  v{version}  {desc[:40]}")
        print(f"      目录: {plugin_dir}")
    print("\n审核方式：打开目录人工阅读 main.py 与 plugin.json，")
    print("确认无恶意代码后执行 install-staged <名称> --yes 完成安装。")


def cmd_install_staged(args):
    name = args.name
    if not _NAME_RE.fullmatch(name):
        print(f"[ERR] 非法插件名 {name!r}（仅允许字母开头的字母/数字/_/-，防路径注入）")
        sys.exit(1)
    if not args.yes:
        print("[ERR] 安装生成代码前必须人工审核。请先阅读暂存目录里的 main.py，")
        print("      确认无恶意代码后加 --yes 重新执行。")
        sys.exit(1)

    plugin_dir = os.path.join(STAGING_ROOT, name)
    manifest_path = os.path.join(plugin_dir, "plugin.json")
    main_path = os.path.join(plugin_dir, "main.py")
    if not (os.path.isfile(manifest_path) and os.path.isfile(main_path)):
        print(f"[ERR] 暂存区不存在完整插件 {name}（需同时含 plugin.json 与 main.py）")
        sys.exit(1)

    # 与内置/已安装插件同名 → 拒绝（同 plugin_generator 生成时口径，双保险）
    target = os.path.join(PLUGINS_ROOT, "tools", name)
    if os.path.exists(target):
        print(f"[ERR] plugins/tools/{name} 已存在，拒绝覆盖内置/已安装插件")
        sys.exit(1)

    from core.plugin_manager import PluginManager
    pm = PluginManager(plugins_dir=PLUGINS_ROOT, autoload=False)
    if pm._manifest_cache.get(name):
        print(f"[ERR] 插件名 {name} 与已发现插件冲突，拒绝安装")
        sys.exit(1)

    # 原子落地：先搬走旧占位（理论不存在），rename 失败回滚
    backup = None
    try:
        with open(manifest_path, "r", encoding="utf-8") as f:
            manifest = json.load(f)
        manifest.pop("staging_only", None)
        manifest.pop("pending_review", None)
        with open(manifest_path, "w", encoding="utf-8") as f:
            json.dump(manifest, f, ensure_ascii=False, indent=4)

        os.makedirs(os.path.dirname(target), exist_ok=True)
        backup = target + ".bak-" + uuid.uuid4().hex[:8]
        os.rename(plugin_dir, target)
        pm._discover_plugins()
        if pm.load_plugin(name) is None:
            raise RuntimeError("插件已落地但加载失败，已回滚")
        print(f"[OK] 插件 {name} 已从暂存区安装并加载成功: {target}")
        print("     重启智办后可在所有场景使用（当前进程已加载）。")
    except Exception as exc:
        if os.path.isdir(target) and not os.path.isdir(plugin_dir):
            shutil.move(target, plugin_dir)  # 回滚：搬回暂存区
        if backup and os.path.isdir(backup):
            shutil.rmtree(backup, ignore_errors=True)
        print(f"[ERR] 安装失败：{type(exc).__name__}: {str(exc)[:200]}（暂存区已还原）")
        sys.exit(1)


def main():
    parser = argparse.ArgumentParser(description="智办 插件市场工具")
    sub = parser.add_subparsers(dest="command", required=True)

    # serve
    p = sub.add_parser("serve", help="启动市场服务端")
    p.add_argument("--host", default="0.0.0.0")
    p.add_argument("--port", type=int, default=8765)
    p.add_argument("--data", default=None, help="数据目录（默认 market/data）")
    p.set_defaults(func=cmd_serve)

    # build
    p = sub.add_parser("build", help="打包插件目录为 zip")
    p.add_argument("plugin_dir")
    p.add_argument("-o", "--output", default=None)
    p.set_defaults(func=cmd_build)

    # publish
    p = sub.add_parser("publish", help="发布插件包到市场")
    p.add_argument("zip", help="zip 包路径，或插件目录（自动打包）")
    p.add_argument("--url", default=DEFAULT_URL)
    p.set_defaults(func=cmd_publish)

    # list
    p = sub.add_parser("list", help="列出市场插件")
    p.add_argument("--url", default=DEFAULT_URL)
    p.set_defaults(func=cmd_list)

    # delete
    p = sub.add_parser("delete", help="删除插件")
    p.add_argument("plugin_id")
    p.add_argument("--url", default=DEFAULT_URL)
    p.set_defaults(func=cmd_delete)

    # search
    p = sub.add_parser("search", help="搜索插件")
    p.add_argument("query")
    p.add_argument("--url", default=DEFAULT_URL)
    p.set_defaults(func=cmd_search)

    # top
    p = sub.add_parser("top", help="热门插件")
    p.add_argument("--limit", type=int, default=10)
    p.add_argument("--url", default=DEFAULT_URL)
    p.set_defaults(func=cmd_top)

    # list-staged
    p = sub.add_parser("list-staged", help="列出暂存区待审插件")
    p.set_defaults(func=cmd_list_staged)

    # install-staged
    p = sub.add_parser("install-staged", help="人工审核后从暂存区安装插件")
    p.add_argument("name", help="暂存插件名称（见 list-staged）")
    p.add_argument("--yes", action="store_true",
                   help="确认已人工审核该插件代码（不带此参数拒绝安装）")
    p.set_defaults(func=cmd_install_staged)

    args = parser.parse_args()
    args.func(args)


if __name__ == "__main__":
    main()
