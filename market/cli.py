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
"""

import argparse
import json
import sys

import requests

from market.builder import build_plugin_zip
from market.store import PluginStore

DEFAULT_URL = "http://localhost:8765"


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


def main():
    parser = argparse.ArgumentParser(description="Open Office Agent 插件市场工具")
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

    args = parser.parse_args()
    args.func(args)


if __name__ == "__main__":
    main()
