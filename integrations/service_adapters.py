"""
OOA 外部服务适配器
对接本地自部署的开源服务（HTTP API），不把源码嵌进 OOA，许可证隔离最干净。
"""

import requests
from typing import Dict, Any

from integrations.base import IntegrationBase


class HTTPServiceAdapter(IntegrationBase):
    """通用 HTTP 服务适配器基类"""

    default_port = None
    endpoints = {}

    def __init__(self, project_id: str, config: Dict = None):
        super().__init__(project_id, config)
        self.base_url = (self.config.get("base_url") or
                         f"http://127.0.0.1:{self.default_port}").rstrip("/")
        self.timeout = self.config.get("timeout", 5)

    def health(self) -> Dict[str, Any]:
        url = f"{self.base_url}{self.endpoints.get('health', '/health')}"
        try:
            r = requests.get(url, timeout=self.timeout)
            return {"available": r.status_code < 500, "detail": f"HTTP {r.status_code}", "url": self.base_url}
        except Exception as e:
            return {"available": False, "detail": f"未启动: {type(e).__name__}", "url": self.base_url}

    def invoke(self, action: str, **kwargs) -> Dict[str, Any]:
        path = self.endpoints.get(action)
        if not path:
            return {"success": False, "error": f"不支持的操作: {action}"}
        url = f"{self.base_url}{path}"
        try:
            if action in ("create_post", "publish", "generate"):
                r = requests.post(url, json=kwargs, timeout=30)
            else:
                r = requests.get(url, params=kwargs, timeout=self.timeout)
            return {"success": r.status_code < 400, "status": r.status_code, "data": r.text[:4000]}
        except Exception as e:
            return {"success": False, "error": f"{type(e).__name__}: {str(e)[:200]}"}


class AIWriteXAdapter(HTTPServiceAdapter):
    """AIWriteX 公众号全自动服务适配器"""
    default_port = 8766
    endpoints = {
        "health": "/health",
        "generate": "/api/generate",
        "publish": "/api/publish",
        "list": "/api/articles",
    }


class PostizAdapter(HTTPServiceAdapter):
    """postiz-cheap 社媒排期服务适配器"""
    default_port = 5000
    endpoints = {
        "health": "/api/health",
        "create_post": "/api/posts",
        "list": "/api/posts",
    }
