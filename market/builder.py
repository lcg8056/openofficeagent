"""
插件打包器 - 把插件目录打成可发布的市场 zip 包
打包格式（参考交付文档 v2.0 第四部分 4.2）：
    <name>_v<version>.zip
    ├── plugin.json          # 清单文件（必须）
    ├── main.py              # 插件代码（必须）
    ├── README.md            # 说明（可选）
    ├── icon.png             # 图标（可选）
    ├── requirements.txt     # 依赖（可选）
    └── resources/           # 资源文件（可选）
"""

import os
import json
import zipfile
from typing import List, Optional
from pathlib import Path

try:
    from loguru import logger
except ImportError:
    import logging

    logging.basicConfig(level=logging.INFO)
    logger = logging.getLogger("openofficeagent.market")


#: 打包时排除的目录/文件
EXCLUDE_DIRS = {"__pycache__", ".git", ".svn", ".idea", ".vscode", "node_modules"}
EXCLUDE_FILES = {".DS_Store", "Thumbs.db"}


def build_plugin_zip(plugin_dir: str, output_dir: str = None) -> Optional[str]:
    """
    把插件目录打包为市场 zip

    Args:
        plugin_dir: 插件目录（必须包含 plugin.json）
        output_dir: 输出目录（默认插件目录的父目录/out）

    Returns:
        生成的 zip 文件路径；失败返回 None
    """
    plugin_dir = os.path.abspath(plugin_dir)
    manifest_path = os.path.join(plugin_dir, "plugin.json")
    if not os.path.isdir(plugin_dir):
        logger.error(f"插件目录不存在: {plugin_dir}")
        return None
    if not os.path.exists(manifest_path):
        logger.error(f"缺少 plugin.json: {manifest_path}")
        return None

    # 读取 manifest 校验
    try:
        with open(manifest_path, "r", encoding="utf-8") as f:
            manifest = json.load(f)
        name = manifest.get("name")
        version = manifest.get("version")
        if not name or not version:
            logger.error("plugin.json 必须包含 name 和 version 字段")
            return None
    except Exception as e:
        logger.error(f"解析 plugin.json 失败: {e}")
        return None

    # 输出目录
    if output_dir is None:
        output_dir = os.path.join(os.path.dirname(plugin_dir), "out")
    os.makedirs(output_dir, exist_ok=True)

    zip_path = os.path.join(output_dir, f"{name}_v{version}.zip")
    with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as zf:
        for root, dirs, files in os.walk(plugin_dir):
            # 跳过排除目录
            dirs[:] = [d for d in dirs if d not in EXCLUDE_DIRS]
            for file in files:
                if file in EXCLUDE_FILES or file.endswith((".pyc", ".pyo")):
                    continue
                full_path = os.path.join(root, file)
                arcname = os.path.relpath(full_path, plugin_dir)
                zf.write(full_path, arcname)

    logger.success(
        f"打包完成: {name} v{version} -> {zip_path}"
    )
    return zip_path


def list_package_contents(zip_path: str) -> List[str]:
    """列出 zip 包内容（调试用）"""
    with zipfile.ZipFile(zip_path) as zf:
        return zf.namelist()


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description="插件打包器")
    parser.add_argument("plugin_dir", help="插件目录")
    parser.add_argument("-o", "--output", default=None, help="输出目录")
    args = parser.parse_args()
    result = build_plugin_zip(args.plugin_dir, args.output)
    if result:
        print(result)
        print("包含文件:", list_package_contents(result))
    else:
        raise SystemExit(1)
