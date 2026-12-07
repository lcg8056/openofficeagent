"""
插件市场服务端 - 基于 Python 标准库 http.server，零额外依赖

API 端点：
    GET  /api/plugins?status=approved            # 插件列表（默认已审核）
    GET  /api/plugins/{id}                       # 插件详情（最新版）
    GET  /api/plugins/{id}/versions              # 版本列表
    GET  /api/plugins/{id}/download              # 下载最新版包（计数+1）
    GET  /api/plugins/{id}/{version}             # 指定版本详情
    GET  /api/plugins/{id}/{version}/download    # 下载指定版本包
    GET  /api/plugins/{id}/{version}/icon        # 插件图标
    GET  /api/plugins/{id}/ratings               # 评分详情（平均/人数/星级分布）
    GET  /api/search?q=&type=&category=&page=&status=   # 搜索
    GET  /api/search_semantic?q=&limit=                  # 语义搜索（向量检索，自动降级关键词）
    GET  /api/categories                         # 分类（插件类型）
    GET  /api/top?limit=&status=                 # 热门插件
    GET  /api/stats?days=30                      # 市场统计（趋势/热门/评分榜/待审数）
    POST /api/plugins                            # 上传插件（zip 原始字节 或 multipart/file）
         # 请求头：X-API-Token（--token 管理令牌，可选）、X-Author（上传者）
         # 新上传默认 status=pending（待审核）；携带管理令牌可直达 approved
    POST /api/plugins/{id}/rate                  # 评分 {"rating": 4.5, "user_id": "u1"}
    POST /api/plugins/{id}/review                # 审核 {"status": "approved"}（需管理令牌）
    DELETE /api/plugins/{id}                     # 删除插件（需管理令牌）

启动：python market/server.py --port 8765 [--token xxx]
"""

import os
import re
import sys
import json
import argparse
import datetime
import threading
import urllib.parse
from typing import Optional  # 修复预存 NameError：_extract_multipart_file 注解用到 Optional
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

# 支持 `python market/server.py` 直接运行：把项目根目录加入 sys.path
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from market.store import PluginStore, STATUS_PENDING, STATUS_APPROVED, STATUS_REJECTED


def _disposition_filename(line: bytes) -> str:
    """从 Content-Disposition 行提取 filename"""
    m = re.search(rb'filename="([^"]+)"', line)
    if m:
        return m.group(1).decode("utf-8", errors="replace")
    m = re.search(rb"filename=([^;]+)", line)
    if m:
        return m.group(1).decode("utf-8", errors="replace").strip()
    return ""

try:
    from loguru import logger
except ImportError:
    import logging

    logging.basicConfig(level=logging.INFO)
    logger = logging.getLogger("openofficeagent.market")


class MarketHTTPServer(ThreadingHTTPServer):
    """持有 PluginStore 的 HTTP 服务器"""

    def __init__(self, server_address, handler, store: PluginStore, admin_token: str = ""):
        super().__init__(server_address, handler)
        self.store = store
        self.admin_token = admin_token


class MarketHandler(BaseHTTPRequestHandler):
    """市场 API 请求处理器"""

    server_version = "OpenOfficeAgentMarket/2.0"

    # ---------- 基础 ----------

    @property
    def store(self) -> PluginStore:
        return self.server.store

    def _base_url(self) -> str:
        host = self.headers.get("Host", "localhost")
        return f"http://{host}"

    def _is_admin(self) -> bool:
        """管理令牌校验：请求头 X-API-Token 或查询参数 token。

        D4 止血（2026-12-07）：fail-closed。服务端启动时已强制要求 token，
        运行期若仍为空（异常构造/测试直连）一律视为非管理员，绝不开放放行。
        """
        token = self.server.admin_token
        if not token:
            return False  # 无令牌 = 一律非管理员（不再有"开放模式"）
        got = self.headers.get("X-API-Token", "")
        if got:
            return got == token
        parts, query = self._parse_path()
        return (query.get("token") or [""])[0] == token

    def _send_json(self, data, status: int = 200):
        body = json.dumps(data, ensure_ascii=False, indent=2).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _send_error(self, message: str, status: int = 400):
        self._send_json({"error": message}, status)

    def _send_bytes(self, data: bytes, content_type: str, status: int = 200):
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def _read_body(self) -> bytes:
        length = int(self.headers.get("Content-Length") or 0)
        return self.rfile.read(length) if length > 0 else b""

    def _parse_path(self) -> tuple:
        """解析路径，返回 (parts, query dict)"""
        parsed = urllib.parse.urlparse(self.path)
        parts = [p for p in parsed.path.split("/") if p]
        query = urllib.parse.parse_qs(parsed.query)
        return parts, query

    def log_message(self, fmt, *args):
        """用 loguru 记录访问日志"""
        logger.info(f"{self.address_string()} - {fmt % args}")

    # ---------- 路由 ----------

    def do_GET(self):
        parts, query = self._parse_path()
        try:
            if not parts:
                self._send_html_index()
            elif parts == ["api", "plugins"]:
                self._handle_list(query)
            elif parts[:2] == ["api", "plugins"] and len(parts) == 3:
                self._handle_detail(parts[2])
            elif parts[:2] == ["api", "plugins"] and len(parts) == 4:
                pid, sub = parts[2], parts[3]
                if sub == "versions":
                    self._handle_versions(pid)
                elif sub == "download":
                    self._handle_download(pid, "latest")
                elif sub == "ratings":
                    self._handle_ratings(pid)
                else:
                    self._handle_detail(pid, sub)
            elif parts[:2] == ["api", "plugins"] and len(parts) == 5:
                pid, version, sub = parts[2], parts[3], parts[4]
                if sub == "download":
                    self._handle_download(pid, version)
                elif sub == "icon":
                    self._handle_icon(pid, version)
                else:
                    self._send_error(f"未知子路径: {sub}", 404)
            elif parts == ["api", "search"]:
                self._handle_search(query)
            elif parts == ["api", "search_semantic"]:
                self._handle_search_semantic(query)
            elif parts == ["api", "categories"]:
                self._send_json({"categories": self.store.categories()})
            elif parts == ["api", "top"]:
                self._handle_top(query)
            elif parts == ["api", "stats"]:
                self._handle_stats(query)
            else:
                self._send_error(f"路径不存在: /{'/'.join(parts)}", 404)
        except Exception as e:
            logger.exception("GET 处理异常")
            self._send_error(f"服务器内部错误: {e}", 500)

    def do_POST(self):
        parts, _query = self._parse_path()
        try:
            if parts == ["api", "plugins"]:
                self._handle_publish()
            elif parts[:2] == ["api", "plugins"] and len(parts) == 4 and parts[3] == "rate":
                self._handle_rate(parts[2])
            elif parts[:2] == ["api", "plugins"] and len(parts) == 4 and parts[3] == "review":
                self._handle_review(parts[2])
            else:
                self._send_error(f"路径不存在: /{'/'.join(parts)}", 404)
        except Exception as e:
            logger.exception("POST 处理异常")
            self._send_error(f"服务器内部错误: {e}", 500)

    def do_DELETE(self):
        parts, _query = self._parse_path()
        try:
            if parts[:2] == ["api", "plugins"] and len(parts) == 3:
                if not self._is_admin():
                    self._send_error("需要管理令牌（X-API-Token）", 403)
                    return
                if self.store.delete(parts[2]):
                    self._send_json({"success": True, "message": f"插件 {parts[2]} 已删除"})
                else:
                    self._send_error(f"插件不存在: {parts[2]}", 404)
            else:
                self._send_error(f"路径不存在: /{'/'.join(parts)}", 404)
        except Exception as e:
            logger.exception("DELETE 处理异常")
            self._send_error(f"服务器内部错误: {e}", 500)

    # ---------- 处理器 ----------

    def _handle_list(self, query: dict):
        status = (query.get("status") or [STATUS_APPROVED])[0]
        # 查看非 approved 列表需管理令牌
        if status != STATUS_APPROVED and not self._is_admin():
            self._send_error("查看待审核/已拒绝列表需要管理令牌（X-API-Token）", 403)
            return
        items = self.store.list_plugins(self._base_url(), status=status)
        self._send_json({"items": items, "count": len(items), "status": status})

    def _handle_detail(self, plugin_id: str, version: str = "latest"):
        info = self.store.get_plugin(plugin_id, version, self._base_url())
        if info is None:
            self._send_error(f"插件不存在: {plugin_id} {version}", 404)
        else:
            self._send_json(info)

    def _handle_versions(self, plugin_id: str):
        versions = self.store.get_versions(plugin_id)
        if not versions and plugin_id not in self.store._data:
            self._send_error(f"插件不存在: {plugin_id}", 404)
        else:
            self._send_json({"id": plugin_id, "versions": versions})

    def _handle_download(self, plugin_id: str, version: str):
        entry = self.store._data.get(plugin_id)
        if entry is None or entry.get("status") != STATUS_APPROVED:
            self._send_error(f"插件不存在或未通过审核: {plugin_id} {version}", 404)
            return
        path = self.store.get_package_path(plugin_id, version)
        if path is None:
            self._send_error(f"插件包不存在: {plugin_id} {version}", 404)
            return
        with open(path, "rb") as f:
            data = f.read()
        self.store.increment_downloads(plugin_id, version)
        filename = os.path.basename(path)
        self.send_response(200)
        self.send_header("Content-Type", "application/zip")
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Content-Disposition", f'attachment; filename="{filename}"')
        self.end_headers()
        self.wfile.write(data)

    def _handle_icon(self, plugin_id: str, version: str):
        """从插件包 zip 中提取 icon 返回（如果存在）"""
        import io
        import zipfile

        path = self.store.get_package_path(plugin_id, version)
        if path is None:
            self._send_error(f"插件包不存在: {plugin_id} {version}", 404)
            return
        with zipfile.ZipFile(path) as zf:
            icon_name = next(
                (n for n in zf.namelist() if n.endswith(("icon.png", "icon.jpg", "icon.svg"))),
                None,
            )
            if icon_name is None:
                self._send_error("插件没有图标", 404)
                return
            data = zf.read(icon_name)
        ext = os.path.splitext(icon_name)[1].lower()
        content_type = {
            ".png": "image/png",
            ".jpg": "image/jpeg",
            ".svg": "image/svg+xml",
        }.get(ext, "application/octet-stream")
        self._send_bytes(data, content_type)

    def _handle_search(self, query: dict):
        q = (query.get("q") or [""])[0]
        plugin_type = (query.get("type") or [""])[0]
        category = (query.get("category") or [""])[0]
        page = int((query.get("page") or ["1"])[0] or 1)
        per_page = int((query.get("per_page") or ["20"])[0] or 20)
        status = (query.get("status") or [STATUS_APPROVED])[0]
        if status != STATUS_APPROVED and not self._is_admin():
            self._send_error("查看非 approved 列表需要管理令牌（X-API-Token）", 403)
            return
        items, total = self.store.search(
            q, plugin_type, category, page, per_page, self._base_url(), status=status
        )
        self._send_json({"items": items, "total": total, "page": page, "per_page": per_page})

    # 语义搜索的嵌入模型（懒加载，只初始化一次）
    _embedder = None
    _embedder_loading = False

    def _get_embedder(self):
        """获取语义嵌入模型；仅使用本地缓存，不阻塞下载。
        模型未下载时返回 None（调用方降级关键词搜索），并在后台异步预下载。"""
        if MarketHandler._embedder is not None:
            return MarketHandler._embedder
        if MarketHandler._embedder_loading:
            return None
        try:
            import os as _os

            # 检查模型是否已缓存（避免首次请求卡在下载）
            hf_cache = _os.path.join(
                _os.path.expanduser("~"), ".cache", "huggingface", "hub",
                "models--sentence-transformers--paraphrase-multilingual-MiniLM-L12-v2")
            if not _os.path.isdir(hf_cache):
                MarketHandler._embedder_loading = True
                threading.Thread(
                    target=MarketHandler._preload_embedder,
                    daemon=True,
                ).start()
                return None
            from sentence_transformers import SentenceTransformer

            MarketHandler._embedder = SentenceTransformer(
                "paraphrase-multilingual-MiniLM-L12-v2",
                local_files_only=True)
        except Exception as e:
            logger.info(f"嵌入模型加载失败（将用关键词检索）: {e}")
            MarketHandler._embedder = False  # 标记失败，不再重试
        return MarketHandler._embedder or None

    @staticmethod
    def _preload_embedder():
        """后台预下载语义模型（不影响请求）"""
        try:
            from sentence_transformers import SentenceTransformer

            SentenceTransformer("paraphrase-multilingual-MiniLM-L12-v2")
            logger.success("语义搜索模型已预下载")
        except Exception as e:
            logger.warning(f"语义模型预下载失败: {e}")
        finally:
            MarketHandler._embedder_loading = False

    def _handle_search_semantic(self, query: dict):
        """
        语义搜索：用 sentence-transformers 对查询与插件描述做向量相似度排序。
        - 模型未下载/加载失败时自动降级为关键词搜索（返回 mode=keyword）
        - 使用开源模型 paraphrase-multilingual-MiniLM（多语言，中文友好）
        """
        q = (query.get("q") or [""])[0].strip()
        limit = min(int((query.get("limit") or ["5"])[0] or 5), 20)
        status = (query.get("status") or [STATUS_APPROVED])[0]
        if status != STATUS_APPROVED and not self._is_admin():
            self._send_error("查看非 approved 列表需要管理令牌（X-API-Token）", 403)
            return
        if not q:
            self._send_json({"items": [], "count": 0, "mode": "semantic"})
            return

        candidates = self.store.list_plugins(self._base_url(), status=status)
        if not candidates:
            self._send_json({"items": [], "count": 0, "mode": "semantic"})
            return

        # 尝试语义向量检索（仅用本地缓存模型）
        embedder = self._get_embedder()
        if embedder:
            try:
                docs = [
                    " ".join([
                        c.get("name", ""), c.get("description", ""),
                        c.get("author", ""), c.get("type", ""),
                    ])
                    for c in candidates
                ]
                q_vec = embedder.encode([q], normalize_embeddings=True)[0]
                d_vecs = embedder.encode(docs, normalize_embeddings=True)
                scored = sorted(
                    zip(candidates, (float(v @ q_vec) for v in d_vecs)),
                    key=lambda x: x[1], reverse=True,
                )
                top = [c for c, s in scored[:limit] if s > 0.15]
                if not top:  # 相似度太低，退回关键词
                    top = [c for c, _s in scored[:limit]]
                self._send_json({"items": top, "count": len(top), "mode": "semantic"})
                return
            except Exception as e:
                logger.info(f"语义检索执行失败，降级关键词: {e}")

        # 降级：词级匹配 + 相似度排序（无模型时也能有合理结果）
        try:
            import difflib

            ql = q.lower()
            # 中英文分词（中文按字符二元组，英文按单词）
            def tokens(s: str):
                s = s.lower()
                words = re.findall(r"[a-z0-9]+", s)
                cjk = re.findall(r"[\u4e00-\u9fff]", s)
                # 中文用相邻字符对增强区分度
                bigrams = [cjk[i] + cjk[i + 1] for i in range(len(cjk) - 1)] or cjk
                return set(words) | set(bigrams) | ({s} if len(s) <= 12 else set())

            qt = tokens(q)
            scored = []
            for c in candidates:
                text = " ".join([c.get("name", ""), c.get("description", "")])
                ct = tokens(text)
                overlap = len(qt & ct)
                if overlap > 0:
                    sim = difflib.SequenceMatcher(None, ql, text.lower()).ratio()
                    scored.append((overlap + sim, c))
            scored.sort(key=lambda x: x[0], reverse=True)
            items = [c for _s, c in scored[:limit]]
        except Exception:
            ql = q.lower()
            items = [
                c for c in candidates
                if ql in " ".join([c.get("name", ""), c.get("description", "")]).lower()
            ][:limit]
        self._send_json({"items": items, "count": len(items), "mode": "keyword"})

    def _handle_top(self, query: dict):
        limit = int((query.get("limit") or ["10"])[0] or 10)
        plugin_type = (query.get("type") or [""])[0]
        status = (query.get("status") or [STATUS_APPROVED])[0]
        if status != STATUS_APPROVED and not self._is_admin():
            self._send_error("查看非 approved 列表需要管理令牌（X-API-Token）", 403)
            return
        items = self.store.top(limit, self._base_url(), plugin_type, status=status)
        self._send_json({"items": items, "count": len(items)})

    def _handle_stats(self, query: dict):
        days = int((query.get("days") or ["30"])[0] or 30)
        self._send_json(self.store.stats(self._base_url(), days=days))

    def _handle_publish(self):
        """上传插件：支持 zip 原始字节（X-Filename）或 multipart/form-data（file 字段）"""
        content_type = self.headers.get("Content-Type", "")
        uploaded_by = self.headers.get("X-Author", "") or "anonymous"
        # 管理令牌：携带令牌的请求直接 approved，否则进入待审核
        status = STATUS_APPROVED if self._is_admin() else STATUS_PENDING

        zip_bytes = b""
        filename = self.headers.get(
            "X-Filename", f"plugin_{datetime.datetime.now():%Y%m%d%H%M%S}.zip"
        )
        if content_type.startswith("multipart/form-data"):
            raw = self._read_body()
            boundary = content_type.split("boundary=")[-1].strip().strip('"')
            file_part = self._extract_multipart_file(raw, boundary)
            if file_part is None:
                self._send_error("multipart 解析失败：缺少 file 字段", 400)
                return
            zip_bytes, filename = file_part
        else:
            zip_bytes = self._read_body()

        if not zip_bytes:
            self._send_error(
                "请求体为空，请上传插件 zip 包（Content-Type: application/zip 或 multipart/file）"
            )
            return

        info, message = self.store.publish(
            zip_bytes, filename, self._base_url(), uploaded_by=uploaded_by, status=status
        )
        if not info:
            self._send_error(message, 400)
        else:
            self._send_json(
                {
                    "success": True,
                    "message": message,
                    "status": info.get("status"),
                    "plugin": info,
                },
                201,
            )

    def _handle_rate(self, plugin_id: str):
        body = self._read_body()
        try:
            data = json.loads(body.decode("utf-8")) if body else {}
            rating = float(data.get("rating", 0))
            user_id = str(data.get("user_id", "") or "")
        except (ValueError, json.JSONDecodeError):
            self._send_error('评分格式错误：body 应为 {"rating": 4.5, "user_id": "u1"}')
            return
        result = self.store.rate(plugin_id, rating, user_id=user_id)
        if result is None:
            self._send_error(f"插件不存在: {plugin_id}", 404)
        else:
            self._send_json({"success": True, **result})

    def _handle_ratings(self, plugin_id: str):
        detail = self.store.rating_detail(plugin_id)
        if detail is None:
            self._send_error(f"插件不存在: {plugin_id}", 404)
        else:
            self._send_json(detail)

    def _handle_review(self, plugin_id: str):
        """审核插件：{"status": "approved"|"rejected"|"pending"}（需管理令牌）"""
        if not self._is_admin():
            self._send_error("需要管理令牌（X-API-Token）", 403)
            return
        body = self._read_body()
        try:
            data = json.loads(body.decode("utf-8")) if body else {}
            status = data.get("status", "")
        except json.JSONDecodeError:
            self._send_error('审核格式错误：body 应为 {"status": "approved"}')
            return
        reviewer = data.get("reviewer", "") or self.headers.get("X-Author", "admin")
        result = self.store.set_status(plugin_id, status, reviewer=reviewer)
        if result is None:
            self._send_error(f"插件不存在或状态无效: {plugin_id}", 404)
        else:
            self._send_json({"success": True, "status": result.get("status"), "plugin": result})

    # ---------- multipart 解析（最小实现） ----------

    @staticmethod
    def _extract_multipart_file(raw: bytes, boundary: str) -> Optional[tuple]:
        """从 multipart body 中提取 file 字段，返回 (bytes, filename)"""
        try:
            sep = f"--{boundary}".encode()
            parts = raw.split(sep)
            for part in parts:
                if b"\r\n\r\n" not in part or b'name="file"' not in part[:512]:
                    continue
                headers, _, content = part.partition(b"\r\n\r\n")
                filename = ""
                for line in headers.split(b"\r\n"):
                    if line.lower().startswith(b"content-disposition"):
                        filename = _disposition_filename(line)
                content = content.rstrip(b"\r\n")
                if content:
                    return content, filename or "upload.zip"
        except Exception as e:
            logger.error(f"multipart 解析失败: {e}")
        return None

    # ---------- HTML 首页 ----------

    def _send_html_index(self):
        items = self.store.list_plugins(self._base_url())
        rows = "".join(
            f"""
            <tr>
                <td>{i.get('name','')}</td>
                <td>v{i.get('version','')}</td>
                <td>{i.get('type','')}</td>
                <td>{i.get('author','')}</td>
                <td>{i.get('downloads',0)}</td>
                <td>{i.get('rating',0)} ⭐</td>
                <td><a href="{i.get('download_url','#')}">下载</a></td>
            </tr>
            """
            for i in items
        )
        html = f"""<!DOCTYPE html>
<html lang="zh">
<head>
<meta charset="utf-8">
<title>Open Office Agent 插件市场</title>
<style>
body {{ font-family: "Segoe UI", sans-serif; margin: 40px; color: #222; }}
h1 {{ color: #4285f4; }}
table {{ border-collapse: collapse; width: 100%; }}
th, td {{ border: 1px solid #ddd; padding: 8px 12px; text-align: left; }}
th {{ background: #f5f5f5; }}
</style>
</head>
<body>
<h1>🛒 Open Office Agent 插件市场</h1>
<p>共 {len(items)} 个插件（仅显示已审核） · API 见 <code>market/server.py</code></p>
<table>
<tr><th>名称</th><th>版本</th><th>类型</th><th>作者</th><th>下载</th><th>评分</th><th></th></tr>
{rows}
</table>
</body>
</html>
"""
        body = html.encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


def main():
    parser = argparse.ArgumentParser(description="Open Office Agent 插件市场服务端")
    parser.add_argument("--host", default="127.0.0.1", help="监听地址（默认 127.0.0.1，仅本机）")
    parser.add_argument("--port", type=int, default=8765, help="监听端口（默认 8765）")
    parser.add_argument(
        "--data",
        default=os.path.join(os.path.dirname(os.path.abspath(__file__)), "data"),
        help="数据目录（默认 market/data）",
    )
    parser.add_argument(
        "--token",
        default=os.environ.get("MARKET_ADMIN_TOKEN", ""),
        help="管理令牌（上传/审核/删除用，必填；未配置则拒绝启动）",
    )
    args = parser.parse_args()

    # D4 止血（2026-12-07）：无管理令牌拒绝启动，杜绝"默认无鉴权放行"。
    if not args.token:
        logger.error(
            "拒绝启动：未配置管理令牌。请通过 --token 或环境变量 MARKET_ADMIN_TOKEN 设置。"
        )
        raise SystemExit(2)

    store = PluginStore(args.data)
    server = MarketHTTPServer((args.host, args.port), MarketHandler, store, args.token)
    logger.success(f"插件市场服务已启动: http://{args.host}:{args.port}")
    logger.info(f"数据目录: {args.data}")
    logger.info(f"管理令牌: {'已配置' if args.token else '未配置（开放模式）'}")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        logger.info("正在关闭插件市场服务...")
        server.server_close()


if __name__ == "__main__":
    main()
