"""
本地 AI 模型工具插件 - 由 transformers + sentence-transformers 开源库组装
- sentiment: 情感分析（参数: text, model 可选）
- classify: 文本分类（参数: text, labels 可选列表, model 可选）
- summarize: 文本摘要（参数: text, max_length 可选）
- embed: 语义向量（参数: texts 列表）
- similarity: 两段文本相似度（参数: a, b）

首次使用自动下载模型（网络），之后离线可用。
"""

import os

from sdk.plugin_base import ToolPlugin

try:
    from loguru import logger
except ImportError:
    import logging

    logging.basicConfig(level=logging.INFO)
    logger = logging.getLogger("agentbrowser")


class LocalAiTool(ToolPlugin):
    """本地 AI 工具（transformers 组装）"""

    def __init__(self):
        self.config: dict = {}
        self.model_cache: str = os.path.expanduser("~/AgentBrowserWorkspace/models")
        self._sentiment_pipeline = None
        self._embedder = None

    def get_name(self) -> str:
        return "local_ai_tool"

    def get_version(self) -> str:
        return "1.0.0"

    def configure(self, config: dict):
        super().configure(config)
        self.model_cache = os.path.expanduser(
            self.config.get("model_cache", "~/AgentBrowserWorkspace/models")
        )
        os.makedirs(self.model_cache, exist_ok=True)
        os.environ.setdefault("HF_HOME", self.model_cache)

    def get_description(self) -> str:
        return """
本地 AI 模型（transformers + sentence-transformers 开源组装，模型缓存: {cache}）
- sentiment: 情感分析（参数: text）
- classify: 文本分类（参数: text, labels 可选）
- summarize: 文本摘要（参数: text, max_length 可选）
- embed: 语义向量（参数: texts 列表）
- similarity: 文本相似度（参数: a, b）
场景："用本地模型分析这篇文档的情感"（无需联网、隐私安全）
""".format(cache=self.model_cache)

    def get_parameters_schema(self) -> dict:
        return {
            "type": "object",
            "properties": {
                "action": {
                    "type": "string",
                    "description": "操作: sentiment, classify, summarize, embed, similarity",
                    "enum": ["sentiment", "classify", "summarize", "embed", "similarity"],
                },
                "text": {"type": "string", "description": "输入文本"},
                "texts": {"type": "array", "description": "文本列表（embed）"},
                "labels": {"type": "array", "description": "分类候选标签（classify）"},
                "a": {"type": "string", "description": "文本 A（similarity）"},
                "b": {"type": "string", "description": "文本 B（similarity）"},
                "max_length": {"type": "integer", "description": "摘要最大长度"},
            },
            "required": ["action"],
        }

    def _get_sentiment(self):
        if self._sentiment_pipeline is None:
            from transformers import pipeline

            self._sentiment_pipeline = pipeline("sentiment-analysis")
        return self._sentiment_pipeline

    def _get_embedder(self):
        if self._embedder is None:
            from sentence_transformers import SentenceTransformer

            self._embedder = SentenceTransformer("all-MiniLM-L6-v2", cache_folder=self.model_cache)
        return self._embedder

    def execute(self, page, **kwargs) -> dict:
        action = kwargs.get("action", "")
        try:
            if action == "sentiment":
                text = kwargs.get("text", "")
                if not text:
                    return {"success": False, "error": "缺少 text 参数"}
                result = self._get_sentiment()(text[:2000])
                return {"success": True, "engine": "transformers", "content": result[0]}
            if action == "classify":
                text = kwargs.get("text", "")
                if not text:
                    return {"success": False, "error": "缺少 text 参数"}
                labels = kwargs.get("labels")
                if labels:
                    from transformers import pipeline

                    pipe = pipeline("text-classification", model="facebook/bart-large-mnli")
                    result = pipe(text, candidate_labels=list(labels))
                    return {"success": True, "engine": "transformers", "content": result[0]}
                result = self._get_sentiment()(text[:2000])
                return {"success": True, "engine": "transformers", "content": result[0]}
            if action == "summarize":
                text = kwargs.get("text", "")
                if not text:
                    return {"success": False, "error": "缺少 text 参数"}
                from transformers import pipeline

                pipe = pipeline("summarization", model="facebook/bart-large-cnn")
                result = pipe(text[:3000], max_length=int(kwargs.get("max_length", 150) or 150))
                return {"success": True, "engine": "transformers", "content": result[0]["summary_text"]}
            if action == "embed":
                texts = kwargs.get("texts") or []
                if not texts:
                    return {"success": False, "error": "缺少 texts 参数"}
                emb = self._get_embedder().encode(list(texts))
                return {"success": True, "engine": "sentence-transformers", "content": emb.tolist(), "dim": emb.shape[1]}
            if action == "similarity":
                a = kwargs.get("a", "")
                b = kwargs.get("b", "")
                if not a or not b:
                    return {"success": False, "error": "缺少 a/b 参数"}
                emb = self._get_embedder().encode([a, b])
                import numpy as np

                vec_a, vec_b = emb[0], emb[1]
                score = float(np.dot(vec_a, vec_b) / (np.linalg.norm(vec_a) * np.linalg.norm(vec_b) + 1e-9))
                return {"success": True, "engine": "sentence-transformers", "content": round(score, 4)}
            return {"success": False, "error": f"未知操作: {action}"}
        except Exception as e:
            msg = str(e)
            if "download" in msg.lower() or "network" in msg.lower() or "connection" in msg.lower():
                return {"success": False, "error": "本地模型下载失败，请检查网络后重试"}
            return {"success": False, "error": f"本地 AI 失败: {msg[:200]}"}

    def on_load(self):
        logger.info(f"本地 AI 工具已加载（transformers + sentence-transformers 开源组装，缓存: {self.model_cache}）")

    def on_unload(self):
        self._sentiment_pipeline = None
        self._embedder = None
        logger.info("本地 AI 工具已卸载")
