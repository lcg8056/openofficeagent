"""
OOA 集成注册中心
统一管理所有外部开源项目适配器：发现、开关、商用安全闸门、健康检查。
"""

import json
from pathlib import Path
from typing import Dict, List, Any

from integrations.base import IntegrationBase, CATALOG_PATH, is_meta_commercial_safe


class IntegrationRegistry:
    def __init__(self, commercial_mode: bool = False):
        """
        Args:
            commercial_mode: 是否对外多租户商用模式。True 时受限项目会被拒绝启用。
        """
        self.commercial_mode = commercial_mode
        self._adapters: Dict[str, IntegrationBase] = {}
        self._catalog = json.loads(CATALOG_PATH.read_text(encoding="utf-8"))

    def register(self, adapter: IntegrationBase) -> bool:
        if self.commercial_mode:
            try:
                adapter.check_commercial_safety()
            except PermissionError:
                return False
        self._adapters[adapter.project_id] = adapter
        return True

    def get(self, project_id: str) -> IntegrationBase:
        return self._adapters.get(project_id)

    def invoke(self, project_id: str, action: str, **kwargs) -> Dict[str, Any]:
        adapter = self.get(project_id)
        if not adapter:
            return {"success": False, "error": f"集成未启用: {project_id}"}
        if self.commercial_mode:
            try:
                adapter.check_commercial_safety()
            except PermissionError as e:
                return {"success": False, "error": str(e)}
        return adapter.invoke(action, **kwargs)

    def health_all(self) -> List[Dict[str, Any]]:
        out = []
        for pid, adapter in self._adapters.items():
            try:
                h = adapter.health()
            except Exception as e:
                h = {"available": False, "detail": str(e)[:200]}
            row = adapter.describe()
            row.update(h)
            out.append(row)
        return out

    def catalog(self, only_safe: bool = False) -> List[Dict[str, Any]]:
        projects = self._catalog["projects"]
        if only_safe:
            projects = [p for p in projects if is_meta_commercial_safe(p)]
        return projects

    def summary(self) -> str:
        projects = self._catalog["projects"]
        safe = sum(1 for p in projects if is_meta_commercial_safe(p))
        restricted = sum(1 for p in projects if p.get("status") == "restricted")
        excluded = sum(1 for p in projects if p.get("status") == "excluded")
        return (
            f"目录 {len(projects)} 项：{safe} 项可商用集成 / "
            f"{restricted} 项受限 / {excluded} 项排除；"
            f"当前已启用适配器 {len(self._adapters)} 个"
        )
