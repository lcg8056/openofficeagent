"""
插件管理器 - Open Office Agent 的核心中枢
参考架构文档 v2.0 第二部分 2.1 实现
支持：插件发现、热加载、依赖解析、配置覆盖、事件钩子、市场安装/卸载
"""

import os
import sys
import json
import time
import shutil
import threading
import queue
import importlib.util
from typing import Dict, List, Any, Optional, Callable
from dataclasses import dataclass, field
from enum import Enum

try:
    from loguru import logger
except ImportError:
    import logging

    logging.basicConfig(level=logging.INFO)
    logger = logging.getLogger("openofficeagent")


class PluginType(Enum):
    """插件类型枚举"""

    LLM_ADAPTER = "llm_adapter"
    TOOL = "tool"
    SKILL = "skill"
    UI_EXTENSION = "ui_extension"
    SESSION_PROVIDER = "session_provider"
    EVENT_HOOK = "event_hook"


@dataclass
class PluginManifest:
    """插件清单 - plugin.json 的解析结果"""

    name: str
    version: str
    type: PluginType
    description: str = ""
    author: str = "unknown"
    license: str = "MIT"
    dependencies: List[str] = field(default_factory=list)
    permissions: List[str] = field(default_factory=list)
    entry_point: str = "main.py:Plugin"
    config_schema: Dict = field(default_factory=dict)
    default_config: Dict = field(default_factory=dict)
    icon: Optional[str] = None
    repository: Optional[str] = None
    min_app_version: str = "1.0.0"
    max_app_version: Optional[str] = None


@dataclass
class PluginInstance:
    """已加载的插件实例"""

    manifest: PluginManifest
    instance: Any
    path: str
    config: Dict = field(default_factory=dict)
    enabled: bool = True
    loaded_at: float = 0.0


class PluginManager:
    """
    插件管理器 - 所有插件的生命周期管理
    """

    def __init__(
        self,
        plugins_dir: str = "./plugins",
        config_dir: str = "./config",
        market_url: str = "https://market.openofficeagent.com",
    ):
        self.plugins_dir = plugins_dir
        self.config_dir = config_dir
        self.market_url = market_url
        self._plugins: Dict[str, PluginInstance] = {}
        self._manifest_cache: Dict[str, PluginManifest] = {}
        #: 插件名 -> 相对插件根目录的路径（支持 plugins/llm/llm_adapter 这类嵌套目录）
        self._plugin_dirs: Dict[str, str] = {}
        self._event_hooks: Dict[str, List[Callable]] = {}
        self._lock = threading.RLock()
        self._plugin_queue: queue.Queue = queue.Queue()

        # 创建必要目录
        os.makedirs(plugins_dir, exist_ok=True)
        os.makedirs(config_dir, exist_ok=True)

        # 自动发现并加载插件
        self._discover_plugins()
        self._load_all_plugins()

    # ========== 插件发现 ==========

    def _discover_plugins(self):
        """递归扫描插件目录，发现所有可用插件"""
        if not os.path.isdir(self.plugins_dir):
            return
        for root, _dirs, files in os.walk(self.plugins_dir):
            if "plugin.json" not in files:
                continue
            rel_dir = os.path.relpath(root, self.plugins_dir)
            manifest_path = os.path.join(root, "plugin.json")
            try:
                with open(manifest_path, "r", encoding="utf-8") as f:
                    data = json.load(f)
                manifest = self._parse_manifest(data)
                self._manifest_cache[manifest.name] = manifest
                self._plugin_dirs[manifest.name] = rel_dir
                logger.info(f"发现插件: {manifest.name} v{manifest.version} @ {rel_dir}")
            except Exception as e:
                logger.error(f"解析插件 {rel_dir} 失败: {e}")

    def _parse_manifest(self, data: Dict) -> PluginManifest:
        """解析 plugin.json 并返回 PluginManifest 对象"""
        return PluginManifest(
            name=data.get("name", "unknown"),
            version=data.get("version", "0.0.1"),
            type=PluginType(data.get("type", "tool")),
            description=data.get("description", ""),
            author=data.get("author", "unknown"),
            license=data.get("license", "MIT"),
            dependencies=data.get("dependencies", []),
            permissions=data.get("permissions", []),
            entry_point=data.get("entry_point", "main.py:Plugin"),
            config_schema=data.get("config_schema", {}),
            default_config=data.get("default_config", {}),
            icon=data.get("icon"),
            repository=data.get("repository"),
            min_app_version=data.get("min_app_version", "1.0.0"),
            max_app_version=data.get("max_app_version"),
        )

    # ========== 插件加载 ==========

    def load_plugin(self, plugin_name: str) -> Optional[Any]:
        """
        加载指定插件（支持热加载）
        自动解析依赖，按顺序加载
        """
        with self._lock:
            if plugin_name in self._plugins:
                return self._plugins[plugin_name].instance

            manifest = self._manifest_cache.get(plugin_name)
            if not manifest:
                logger.error(f"插件 {plugin_name} 未发现")
                return None

            # 递归加载依赖
            for dep in manifest.dependencies:
                if dep not in self._plugins:
                    self.load_plugin(dep)

            # 加载插件
            try:
                instance = self._load_plugin_module(manifest)

                # 加载配置（用户配置覆盖默认配置）
                config = self._load_plugin_config(plugin_name, manifest.default_config)

                # 注入配置
                if hasattr(instance, "configure"):
                    instance.configure(config)

                # 调用初始化钩子
                if hasattr(instance, "on_load"):
                    instance.on_load()

                # 注册事件钩子
                if hasattr(instance, "register_hooks"):
                    instance.register_hooks(self)

                plugin_instance = PluginInstance(
                    manifest=manifest,
                    instance=instance,
                    path=self._plugin_dir(plugin_name),
                    config=config,
                    loaded_at=time.time(),
                )

                self._plugins[plugin_name] = plugin_instance
                logger.success(f"插件加载成功: {plugin_name} v{manifest.version}")
                return instance

            except Exception as e:
                logger.error(f"加载插件 {plugin_name} 失败: {e}")
                return None

    def _plugin_dir(self, plugin_name: str) -> str:
        """插件实际目录（支持嵌套路径）"""
        return os.path.join(
            self.plugins_dir, self._plugin_dirs.get(plugin_name, plugin_name)
        )

    def _load_plugin_module(self, manifest: PluginManifest) -> Any:
        """动态加载插件模块"""
        entry_point = manifest.entry_point
        module_path, class_name = entry_point.split(":")
        plugin_dir = self._plugin_dir(manifest.name)
        full_path = os.path.join(plugin_dir, module_path)

        # 临时把插件目录加入 sys.path，使插件内部可以 `from providers.xxx import ...`；
        # 插件自身 main.py 可能也会插入（绝对路径），加载完成后用快照整体恢复，
        # 避免插件目录里的 main.py 遮蔽项目根目录的同名模块
        snapshot = list(sys.path)
        if plugin_dir not in sys.path:
            sys.path.insert(0, plugin_dir)
        try:
            spec = importlib.util.spec_from_file_location(manifest.name, full_path)
            module = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(module)
            plugin_class = getattr(module, class_name)
            return plugin_class()
        finally:
            sys.path[:] = snapshot

    def _load_plugin_config(self, plugin_name: str, default: Dict) -> Dict:
        """加载插件配置（用户配置覆盖默认配置）"""
        config_path = os.path.join(self.config_dir, f"{plugin_name}.json")
        if os.path.exists(config_path):
            with open(config_path, "r", encoding="utf-8") as f:
                user_config = json.load(f)
                return self._deep_merge(default, user_config)
        return dict(default)

    def _deep_merge(self, base: Dict, override: Dict) -> Dict:
        """深度合并字典"""
        result = dict(base)
        for key, value in override.items():
            if key in result and isinstance(result[key], dict) and isinstance(value, dict):
                result[key] = self._deep_merge(result[key], value)
            else:
                result[key] = value
        return result

    def unload_plugin(self, plugin_name: str):
        """
        卸载插件（可逆副作用原则）
        清理所有注册的事件、资源
        """
        with self._lock:
            if plugin_name not in self._plugins:
                return

            plugin = self._plugins[plugin_name]

            # 调用卸载钩子
            if hasattr(plugin.instance, "on_unload"):
                plugin.instance.on_unload()

            # 移除所有事件钩子
            for hook_type in list(self._event_hooks.keys()):
                self._event_hooks[hook_type] = [
                    hook
                    for hook in self._event_hooks[hook_type]
                    if getattr(hook, "__self__", None) != plugin.instance
                ]

            # 检查依赖关系（先卸载依赖此插件的插件）
            for name, inst in list(self._plugins.items()):
                if plugin_name in inst.manifest.dependencies:
                    self.unload_plugin(name)

            del self._plugins[plugin_name]
            logger.info(f"插件已卸载: {plugin_name}")

    def _load_all_plugins(self):
        """加载所有发现的插件"""
        for plugin_name in list(self._manifest_cache.keys()):
            self.load_plugin(plugin_name)

    # ========== 插件查询 ==========

    def get_plugin(self, plugin_name: str) -> Optional[Any]:
        """获取已加载的插件实例"""
        if plugin_name in self._plugins:
            return self._plugins[plugin_name].instance
        return None

    def get_plugins_by_type(self, plugin_type: PluginType) -> List[Any]:
        """按类型获取插件实例列表"""
        return [
            plugin.instance
            for plugin in self._plugins.values()
            if plugin.manifest.type == plugin_type
        ]

    def get_plugins_by_type_names(self, plugin_type: PluginType) -> List[str]:
        """按类型获取插件名称列表"""
        return [
            name
            for name, plugin in self._plugins.items()
            if plugin.manifest.type == plugin_type
        ]

    def get_all_plugins(self) -> List[Dict]:
        """获取所有插件信息（用于 UI 展示）"""
        return [
            {
                "name": name,
                "version": plugin.manifest.version,
                "type": plugin.manifest.type.value,
                "description": plugin.manifest.description,
                "author": plugin.manifest.author,
                "enabled": plugin.enabled,
                "icon": plugin.manifest.icon,
                "config": plugin.config,
            }
            for name, plugin in self._plugins.items()
        ]

    # ========== 插件安装/卸载（从市场） ==========

    def install_plugin(self, plugin_id: str, version: str = "latest") -> bool:
        """从插件市场安装插件"""
        # 1. 从市场获取插件信息
        plugin_info = self._fetch_from_market(plugin_id, version)
        if not plugin_info:
            logger.error(f"从市场获取插件 {plugin_id} 失败")
            return False

        # 2. 清理旧版本
        plugin_path = self._plugin_dir(plugin_id)
        if os.path.exists(plugin_path):
            shutil.rmtree(plugin_path)

        # 3. 解压到插件目录
        self._download_and_extract(plugin_info["download_url"], plugin_path)

        # 4. 加载插件
        self._discover_plugins()
        self.load_plugin(plugin_id)

        logger.success(f"插件 {plugin_id} 安装成功")
        return True

    def uninstall_plugin(self, plugin_name: str) -> bool:
        """卸载并删除插件"""
        if plugin_name in self._plugins:
            self.unload_plugin(plugin_name)

        plugin_path = self._plugin_dir(plugin_name)
        if os.path.exists(plugin_path):
            shutil.rmtree(plugin_path)
            self._manifest_cache.pop(plugin_name, None)
            logger.success(f"插件 {plugin_name} 已删除")
            return True

        self._manifest_cache.pop(plugin_name, None)
        return False

    def _fetch_from_market(self, plugin_id: str, version: str) -> Optional[Dict]:
        """从市场 API 获取插件信息"""
        import requests

        try:
            url = f"{self.market_url}/api/plugins/{plugin_id}/{version}"
            response = requests.get(url, timeout=10)
            if response.status_code == 200:
                return response.json()
        except Exception as e:
            logger.error(f"获取市场插件失败: {e}")
        return None

    def _download_and_extract(self, url: str, target_path: str):
        """下载并解压插件包（带重试，支持失败重试 3 次）"""
        import requests
        import zipfile
        import tempfile

        last_error = None
        for attempt in range(1, 4):
            try:
                response = requests.get(url, stream=True, timeout=60)
                response.raise_for_status()
                with tempfile.NamedTemporaryFile(delete=False, suffix=".zip") as tmp:
                    for chunk in response.iter_content(chunk_size=8192):
                        tmp.write(chunk)
                    tmp_path = tmp.name

                with zipfile.ZipFile(tmp_path, "r") as zip_ref:
                    zip_ref.extractall(target_path)

                os.unlink(tmp_path)
                return
            except Exception as e:
                last_error = e
                logger.warning(f"下载插件包失败（第 {attempt}/3 次）: {e}")
                if attempt < 3:
                    time.sleep(2 * attempt)
        raise RuntimeError(f"下载插件包失败: {last_error}")

    # ========== 事件系统 ==========

    def register_hook(self, hook_type: str, callback: Callable):
        """注册事件钩子"""
        if hook_type not in self._event_hooks:
            self._event_hooks[hook_type] = []
        self._event_hooks[hook_type].append(callback)

    def trigger_hooks(self, hook_type: str, *args, **kwargs):
        """触发事件钩子"""
        if hook_type in self._event_hooks:
            for hook in self._event_hooks[hook_type]:
                try:
                    hook(*args, **kwargs)
                except Exception as e:
                    logger.error(f"执行钩子 {hook_type} 失败: {e}")

    # ========== 插件配置 ==========

    def update_plugin_config(self, plugin_name: str, config: Dict) -> bool:
        """更新插件配置"""
        if plugin_name in self._plugins:
            merged = self._deep_merge(self._plugins[plugin_name].config, config)
            self._plugins[plugin_name].config = merged
            self._plugins[plugin_name].instance.configure(merged)

            config_path = os.path.join(self.config_dir, f"{plugin_name}.json")
            with open(config_path, "w", encoding="utf-8") as f:
                json.dump(merged, f, indent=2, ensure_ascii=False)

            logger.info(f"插件 {plugin_name} 配置已更新")
            return True
        return False
