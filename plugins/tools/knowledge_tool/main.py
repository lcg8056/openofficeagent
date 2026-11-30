"""
本地语义知识库工具插件 - chromadb 开源向量数据库组装（v2）

v1 动作：add / add_file / query / list
v2 强化动作：
- update: 按 doc_id/namespace 增量更新已存在文档（upsert 语义）
- delete: 按 doc_id 或 source 删除文档
- stats: 知识库统计（总数/按 namespace/按 source）
- query 增强: 支持 namespace 分区 + where 元数据过滤 + top_k
- add 增强: 支持 namespace 分区 + metadata 自定义元数据
- add_file 增强: 支持 namespace + metadata，按段落切分

分区通过 chromadb collection 实现：主集合 "knowledge"，分区集合 "kb__<namespace>"。
元数据 source 默认 "manual"；where 过滤按 chromadb metadata 契约。
首次使用会自动下载 embedding 模型（网络），之后离线可用。
"""

import os
import re
import hashlib

from sdk.plugin_base import ToolPlugin

try:
    from loguru import logger
except ImportError:
    import logging

    logging.basicConfig(level=logging.INFO)
    logger = logging.getLogger("openofficeagent")


def _safe_ns(namespace) -> str:
    """namespace → collection 名后缀（只保留安全字符，避免非法集合名）"""
    if not namespace:
        return ""
    s = re.sub(r"[^0-9A-Za-z_-]", "_", str(namespace))[:40]
    return s or hashlib.md5(str(namespace).encode()).hexdigest()[:8]


class KnowledgeTool(ToolPlugin):
    """本地语义知识库工具（chromadb 组装，v2 分区/增量/删除/过滤/统计）"""

    def __init__(self):
        self.config: dict = {}
        self.db_dir: str = os.path.expanduser("~/OOAWorkspace/knowledge")
        self._client = None
        self._collections = {}

    def get_name(self) -> str:
        return "knowledge_tool"

    def get_version(self) -> str:
        return "2.0.0"

    def configure(self, config: dict):
        super().configure(config)
        self.db_dir = os.path.expanduser(
            self.config.get("db_dir", "~/OOAWorkspace/knowledge")
        )
        os.makedirs(self.db_dir, exist_ok=True)

    # ---------- chromadb 连接 ----------

    def _get_client(self):
        import chromadb

        if self._client is None:
            self._client = chromadb.PersistentClient(path=self.db_dir)
        return self._client

    def _get_collection(self, namespace=None):
        suffix = _safe_ns(namespace)
        name = "knowledge" if not suffix else f"kb__{suffix}"
        if name not in self._collections:
            self._collections[name] = self._get_client().get_or_create_collection(name)
        return self._collections[name]

    def _all_collection_names(self):
        """列出本工具管理的集合名（主集合 + 分区）"""
        try:
            names = [c.name for c in self._get_client().list_collections()]
        except Exception:
            names = []
        return [n for n in names if n == "knowledge" or n.startswith("kb__")]

    # ---------- 执行 ----------

    def get_description(self) -> str:
        return f"""
本地语义知识库（chromadb 开源向量数据库组装，v2，目录: {self.db_dir}）
基础：
- add: 添加文本（text, doc_id 可选, namespace 可选, metadata 可选）
- add_file: 读取 txt/pdf 文件加入（path, namespace 可选, metadata 可选）
- query: 语义检索（query, top_k 默认5, namespace 可选, where 可选如 {{"source":"manual"}}）
- list: 列出文档数量与样本（namespace 可选）
强化：
- update: 增量更新文档（doc_id 必填, text 必填, namespace 可选, metadata 可选）；不存在则新建
- delete: 删除文档（doc_id 或 source 二选一, namespace 可选）
- stats: 知识库统计（总数、按 namespace、按 source）
分区说明：namespace 为空写入主集合，否则写入 kb__<namespace> 分区集合；不同分区互不干扰。
"""

    def get_parameters_schema(self) -> dict:
        return {
            "type": "object",
            "properties": {
                "action": {"type": "string",
                           "description": "操作: add, add_file, query, list, update, delete, stats",
                           "enum": ["add", "add_file", "query", "list", "update", "delete", "stats"]},
                "text": {"type": "string"},
                "path": {"type": "string"},
                "doc_id": {"type": "string"},
                "namespace": {"type": "string"},
                "metadata": {"type": "object"},
                "query": {"type": "string"},
                "where": {"type": "object"},
                "source": {"type": "string"},
                "top_k": {"type": "integer"},
            },
            "required": ["action"],
        }

    def execute(self, page, **kwargs) -> dict:
        action = kwargs.get("action", "")
        try:
            ns = kwargs.get("namespace")
            if action == "add":
                return self._add(kwargs.get("text", ""), kwargs.get("doc_id"), ns, kwargs.get("metadata"))
            if action == "add_file":
                return self._add_file(kwargs.get("path", ""), ns, kwargs.get("metadata"))
            if action == "query":
                return self._query(kwargs.get("query", ""), int(kwargs.get("top_k", 5) or 5),
                                   ns, kwargs.get("where"))
            if action == "list":
                return self._list(ns)
            if action == "update":
                return self._update(kwargs.get("doc_id", ""), kwargs.get("text", ""), ns, kwargs.get("metadata"))
            if action == "delete":
                return self._delete(kwargs.get("doc_id"), kwargs.get("source"), ns)
            if action == "stats":
                return self._stats()
            return {"success": False, "error": f"未知操作: {action}"}
        except Exception as e:
            msg = str(e)
            if any(w in msg.lower() for w in ("download", "network", "connection")):
                return {"success": False, "error": "embedding 模型下载失败，请检查网络后重试"}
            return {"success": False, "error": f"知识库操作失败: {msg[:200]}"}

    # ---------- 实现 ----------

    @staticmethod
    def _meta(metadata, source="manual"):
        m = {"source": source}
        if isinstance(metadata, dict):
            for k, v in metadata.items():
                if isinstance(v, (str, int, float, bool)):
                    m[k] = v
                else:
                    m[k] = str(v)
        return m

    def _add(self, text: str, doc_id=None, namespace=None, metadata=None) -> dict:
        if not text:
            return {"success": False, "error": "缺少 text 参数"}
        import uuid

        did = doc_id or f"doc_{uuid.uuid4().hex[:8]}"
        coll = self._get_collection(namespace)
        # 用 upsert：已存在则覆盖，实现增量更新语义
        coll.upsert(documents=[text], ids=[did], metadatas=[self._meta(metadata)])
        return {"success": True, "message": f"已写入文档 {did}（{len(text)} 字符）",
                "doc_id": did, "namespace": namespace or ""}

    def _add_file(self, path: str, namespace=None, metadata=None) -> dict:
        if not path or not os.path.exists(path):
            return {"success": False, "error": f"文件不存在: {path}"}
        ext = os.path.splitext(path)[1].lower()
        if ext == ".pdf":
            from pypdf import PdfReader
            reader = PdfReader(path)
            text = "\n".join((p.extract_text() or "") for p in reader.pages)
        else:
            with open(path, "r", encoding="utf-8", errors="replace") as f:
                text = f.read()
        if not text.strip():
            return {"success": False, "error": "文件内容为空"}
        chunks = [c.strip() for c in text.split("\n\n") if c.strip()][:50]
        coll = self._get_collection(namespace)
        ids = [f"{os.path.basename(path)}_{i}" for i in range(len(chunks))]
        src = self._meta(metadata, source=os.path.basename(path))
        coll.upsert(documents=chunks, ids=ids, metadatas=[src] * len(chunks))
        return {"success": True,
                "message": f"已把 {os.path.basename(path)} 的 {len(chunks)} 个片段加入知识库",
                "namespace": namespace or ""}

    def _query(self, query: str, top_k: int, namespace=None, where=None) -> dict:
        if not query:
            return {"success": False, "error": "缺少 query 参数"}
        coll = self._get_collection(namespace)
        kwargs = {"query_texts": [query], "n_results": min(top_k, 10)}
        if isinstance(where, dict) and where:
            kwargs["where"] = where
        results = coll.query(**kwargs)
        docs = (results.get("documents") or [[]])[0]
        distances = (results.get("distances") or [[]])[0]
        metas = (results.get("metadatas") or [[]])[0]
        ids = (results.get("ids") or [[]])[0]
        items = [
            {"doc_id": did, "text": d[:300], "distance": round(float(dist), 3),
             "metadata": (m or {})}
            for did, d, dist, m in zip(ids, docs, distances, metas)
        ]
        return {"success": True, "content": items, "count": len(items),
                "namespace": namespace or ""}

    def _list(self, namespace=None) -> dict:
        coll = self._get_collection(namespace)
        data = coll.get(limit=20)
        return {
            "success": True,
            "content": {
                "count": coll.count(),
                "ids": data.get("ids", [])[:20],
                "sources": [(m or {}).get("source", "") for m in (data.get("metadatas") or [])],
                "namespace": namespace or "",
            },
        }

    def _update(self, doc_id: str, text: str, namespace=None, metadata=None) -> dict:
        if not doc_id:
            return {"success": False, "error": "缺少 doc_id 参数"}
        if not text:
            return {"success": False, "error": "缺少 text 参数"}
        coll = self._get_collection(namespace)
        exists = doc_id in (coll.get(ids=[doc_id]).get("ids") or [])
        coll.upsert(documents=[text], ids=[doc_id], metadatas=[self._meta(metadata)])
        return {"success": True, "doc_id": doc_id, "created": not exists,
                "message": f"{'新建' if not exists else '已更新'}文档 {doc_id}"}

    def _delete(self, doc_id=None, source=None, namespace=None) -> dict:
        if not doc_id and not source:
            return {"success": False, "error": "需提供 doc_id 或 source 之一"}
        coll = self._get_collection(namespace)
        if doc_id:
            coll.delete(ids=[doc_id])
            return {"success": True, "deleted_by": "doc_id", "doc_id": doc_id}
        # 按 source 删除：先查 metadata 命中的 id
        data = coll.get(include=["metadatas"])
        ids = [i for i, m in zip(data.get("ids", []), data.get("metadatas") or [])
               if (m or {}).get("source") == source]
        if ids:
            coll.delete(ids=ids)
        return {"success": True, "deleted_by": "source", "source": source, "count": len(ids)}

    def _stats(self) -> dict:
        result = {"total": 0, "namespaces": {}, "sources": {}}
        for name in self._all_collection_names():
            coll = self._client.get_collection(name)
            cnt = coll.count()
            result["total"] += cnt
            ns = name[4:] if name.startswith("kb__") else "(main)"
            result["namespaces"][ns] = cnt
            data = coll.get(include=["metadatas"])
            for m in data.get("metadatas") or []:
                s = (m or {}).get("source", "unknown")
                result["sources"][s] = result["sources"].get(s, 0) + 1
        return {"success": True, "content": result, "count": len(self._all_collection_names())}

    def on_load(self):
        logger.info(f"知识库工具已加载（v2 分区/增量/删除，目录: {self.db_dir}）")

    def on_unload(self):
        self._client = None
        self._collections = {}
        logger.info("知识库工具已卸载")
