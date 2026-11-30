"""
OOA 集成适配器基类
所有外部开源项目通过统一接口接入，便于多租户开关和计量。
"""

from abc import ABC, abstractmethod
from typing import Dict, Any, Optional
import json
from pathlib import Path

CATALOG_PATH = Path(__file__).resolve().parent / "catalog.json"


class IntegrationBase(ABC):
    """外部开源项目适配器基类"""

    def __init__(self, project_id: str, config: Optional[Dict] = None):
        self.project_id = project_id
        self.config = config or {}
        self._meta = self._load_meta(project_id)

    @staticmethod
    def _load_meta(project_id: str) -> Dict:
        catalog = json.loads(CATALOG_PATH.read_text(encoding="utf-8"))
        for p in catalog["projects"]:
            if p["id"] == project_id:
                return p
        return {}

    @property
    def name(self) -> str:
        return self._meta.get("name", self.project_id)

    @property
    def license(self) -> str:
        return self._meta.get("license", "unknown")

    @property
    def commercial_safe(self) -> bool:
        return bool(self._meta.get("commercial_safe", False))

    def check_commercial_safety(self) -> None:
        """商用安全闸门：受限项目默认拒绝在对外多租户模式启用"""
        if not self.commercial_safe:
            raise PermissionError(
                f"{self.name} 许可为 {self.license}，未获商业授权前不可用于对外多租户服务。"
                f"说明：{self._meta.get('note', '')}"
            )

    @abstractmethod
    def health(self) -> Dict[str, Any]:
        """检查集成是否可用，返回 {'available': bool, 'detail': ...}"""
        ...

    @abstractmethod
    def invoke(self, action: str, **kwargs) -> Dict[str, Any]:
        """统一调用入口"""
        ...

    def describe(self) -> Dict[str, Any]:
        return {
            "id": self.project_id,
            "name": self.name,
            "license": self.license,
            "commercial_safe": self.commercial_safe,
            "role": self._meta.get("role", ""),
            "integration": self._meta.get("integration", ""),
            "status": self._meta.get("status", ""),
        }
