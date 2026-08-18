"""
本地语义知识库工具插件 - 由 chromadb 开源向量数据库组装
- add: 添加文档到知识库（参数: text 内容, doc_id 可选, metadata 可选）
- add_file: 读取本地文本/PDF 文件并加入知识库（参数: path）
- query: 语义检索（参数: query 问题, top_k 可选）
- list: 列出知识库文档
首次使用会自动下载 embedding 模型（网络），之后离线可用。
"""

import os

from sdk.plugin_base import ToolPlugin

try:
    from loguru import logger
except ImportError:
    import logging

    logging.basicConfig(level=logging.INFO)
    logger = logging.getLogger("agentbrowser")


class KnowledgeTool(ToolPlugin):
    """本地语义知识库工具（chromadb 组装）"""

    def __init__(self):
        self.config: dict = {}
        self.db_dir: str = os.path.expanduser("~/AgentBrowserWorkspace/knowledge")
        self._client = None
        self._collection = None

    def get_name(self) -> str:
        return "knowledge_tool"

    def get_version(self) -> str:
        return "1.0.0"

    def configure(self, config: dict):
        super().configure(config)
        self.db_dir = os.path.expanduser(
            self.config.get("db_dir", "~/AgentBrowserWorkspace/knowledge")
        )
        os.makedirs(self.db_dir, exist_ok=True)

    def get_description(self) -> str:
        return f"""
本地语义知识库（chromadb 开源向量数据库组装，数据目录: {self.db_dir}）
- add: 添加文本到知识库（参数: text, doc_id 可选）
- add_file: 读取 txt/pdf 文件加入知识库（参数: path）
- query: 语义检索（参数: query, top_k 可选，默认 5）
- list: 列出知识库文档数量与样本
"""

    def get_parameters_schema(self) -> dict:
        return {
            "type": "object",
            "properties": {
                "action": {
                    "type": "string",
                    "description": "操作: add, add_file, query, list",
                    "enum": ["add", "add_file", "query", "list"],
                },
                "text": {"type": "string", "description": "文本内容（add）"},
                "path": {"type": "string", "description": "文件路径（add_file）"},
                "doc_id": {"type": "string", "description": "文档 ID（可选）"},
                "query": {"type": "string", "description": "检索问题（query）"},
                "top_k": {"type": "integer", "description": "返回结果数（默认 5）"},
            },
            "required": ["action"],
        }

    # ---------- chromadb 连接 ----------

    def _get_collection(self):
        import chromadb

        if self._client is None:
            self._client = chromadb.PersistentClient(path=self.db_dir)
            self._collection = self._client.get_or_create_collection("knowledge")
        return self._collection

    # ---------- 执行 ----------

    def execute(self, page, **kwargs) -> dict:
        action = kwargs.get("action", "")
        try:
            coll = self._get_collection()
            if action == "add":
                return self._add(coll, kwargs.get("text", ""), kwargs.get("doc_id"))
            elif action == "add_file":
                return self._add_file(coll, kwargs.get("path", ""))
            elif action == "query":
                return self._query(coll, kwargs.get("query", ""), int(kwargs.get("top_k", 5) or 5))
            elif action == "list":
                return self._list(coll)
            return {"success": False, "error": f"未知操作: {action}"}
        except Exception as e:
            msg = str(e)
            if "download" in msg.lower() or "network" in msg.lower() or "connection" in msg.lower():
                return {"success": False, "error": "embedding 模型下载失败，请检查网络后重试"}
            return {"success": False, "error": f"知识库操作失败: {msg[:200]}"}

    def _add(self, coll, text: str, doc_id=None) -> dict:
        if not text:
            return {"success": False, "error": "缺少 text 参数"}
        import uuid

        did = doc_id or f"doc_{uuid.uuid4().hex[:8]}"
        coll.add(documents=[text], ids=[did], metadatas=[{"source": "manual"}])
        return {"success": True, "message": f"已添加文档 {did}（{len(text)} 字符）", "doc_id": did}

    def _add_file(self, coll, path: str) -> dict:
        if not os.path.exists(path):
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
        # 按段落切分入库
        chunks = [c.strip() for c in text.split("\n\n") if c.strip()][:50]
        import uuid

        ids = [f"{os.path.basename(path)}_{i}" for i in range(len(chunks))]
        coll.add(documents=chunks, ids=ids, metadatas=[{"source": path}] * len(chunks))
        return {
            "success": True,
            "message": f"已把 {os.path.basename(path)} 的 {len(chunks)} 个片段加入知识库",
        }

    def _query(self, coll, query: str, top_k: int) -> dict:
        if not query:
            return {"success": False, "error": "缺少 query 参数"}
        results = coll.query(query_texts=[query], n_results=min(top_k, 10))
        docs = (results.get("documents") or [[]])[0]
        distances = (results.get("distances") or [[]])[0]
        items = [
            {"text": d[:300], "distance": round(float(dist), 3)}
            for d, dist in zip(docs, distances)
        ]
        return {"success": True, "content": items, "count": len(items)}

    def _list(self, coll) -> dict:
        data = coll.get(limit=20)
        return {
            "success": True,
            "content": {
                "count": coll.count(),
                "ids": data.get("ids", [])[:20],
                "sources": [m.get("source", "") for m in (data.get("metadatas") or [])],
            },
        }

    def on_load(self):
        logger.info(f"知识库工具已加载（chromadb 开源组装，数据目录: {self.db_dir}）")

    def on_unload(self):
        self._client = None
        self._collection = None
        logger.info("知识库工具已卸载")
