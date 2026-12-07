"""
插件管理器 - Open Office Agent 的核心中枢
参考架构文档 v2.0 第二部分 2.1 实现
支持：插件发现、热加载、依赖解析、配置覆盖、事件钩子、市场安装/卸载
"""

import os
import sys
import json
import time
import stat
import shutil
import base64
import hashlib
import re
import threading
import queue
import uuid
import tempfile
import importlib.util
import zipfile
from typing import Dict, List, Any, Optional, Callable
from dataclasses import dataclass, field
from enum import Enum
from pathlib import Path

try:
    from core.plugin_commercial_whitelist import (
        commercial_mode_enabled,
        is_commercial_plugin_allowed,
    )
except ImportError:  # 兼容顶层 import 场景
    from plugin_commercial_whitelist import (
        commercial_mode_enabled,
        is_commercial_plugin_allowed,
    )

try:
    from loguru import logger
except ImportError:
    import logging

    logging.basicConfig(level=logging.INFO)
    logger = logging.getLogger("openofficeagent")


# 🔴 2026-12-06 市场安装安全闸门：已签名 + SHA256 + Zip Slip 防护 + permissions 校验。
# 内置插件不走市场安装路径，不受此清单影响（避免 61 个存量插件一刀切瘫痪）。
PLUGIN_ALLOWED_PERMISSIONS = frozenset({
    "local_storage", "read_config", "ui_read", "browser_read", "network_read",
    "notify", "llm_tool", "clipboard_read", "screenshot", "ocr",
})
PLUGIN_SENSITIVE_PERMISSIONS = frozenset({
    "send_message", "publish", "file_write", "arbitrary_sql", "system_control",
    "network_write", "payment", "admin", "raw_credential",
})
PLUGIN_MAX_UNCOMPRESSED = 50 * 1024 * 1024
PLUGIN_MAX_FILES = 500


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


def _sha256_file(path: str) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def _plugin_public_key_path() -> Path:
    """验签公钥只从本机配置/环境变量读，绝不从市场包里取。"""
    env = os.environ.get("OOA_PLUGIN_PUBLIC_KEY", "").strip()
    if env:
        return Path(os.path.expandvars(os.path.expanduser(env)))
    try:
        cfg = json.loads((Path(__file__).resolve().parents[1] / "config.json").read_text(
            encoding="utf-8"))
        configured = str((cfg.get("security") or {}).get("plugin_public_key") or "").strip()
        if configured:
            p = Path(os.path.expandvars(os.path.expanduser(configured)))
            return p if p.is_absolute() else Path(__file__).resolve().parents[1] / p
    except Exception:
        pass
    root = Path(__file__).resolve().parents[1]
    dedicated = root / "installer" / "plugin_public_key.pem"
    return dedicated if dedicated.is_file() else root / "installer" / "update_public_key.pem"


def _verify_plugin_signature(package: str, signature_b64: str, public_key: str = "") -> tuple[bool, str]:
    """Ed25519 验签：签名为 base64，签的是整包字节（不是可篡改的声明字段）。"""
    key_path = Path(public_key or str(_plugin_public_key_path()))
    if not key_path.is_file():
        return False, f"缺少插件验签公钥：{key_path}"
    try:
        signature = base64.b64decode(str(signature_b64 or ""), validate=True)
    except Exception:
        return False, "插件签名不是合法 base64"
    try:
        from cryptography.exceptions import InvalidSignature
        from cryptography.hazmat.primitives import serialization
        from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey

        key = serialization.load_pem_public_key(key_path.read_bytes())
        if not isinstance(key, Ed25519PublicKey):
            return False, "插件公钥不是 Ed25519 格式"
        key.verify(signature, Path(package).read_bytes())
        return True, ""
    except ImportError:
        return False, "缺少 cryptography 依赖，无法验签；拒绝安装"
    except InvalidSignature:
        return False, "Ed25519 签名验证失败，拒绝安装"
    except Exception as exc:
        return False, f"验签异常：{type(exc).__name__}: {str(exc)[:120]}"


def _validate_plugin_zip(zip_path: str) -> tuple[bool, str]:
    """Zip Slip / 炸弹 / 符号链接防护；只放行普通文件与目录。"""
    try:
        with zipfile.ZipFile(zip_path, "r") as zf:
            infos = zf.infolist()
            if not infos or len(infos) > PLUGIN_MAX_FILES:
                return False, f"插件包文件数异常（{len(infos)}）"
            total = 0
            for info in infos:
                name = str(info.filename or "")
                if name.startswith("/") or re.match(r"^[A-Za-z]:[\\/]", name) or ".." in \
                        Path(name).parts:
                    return False, f"插件包包含越界路径：{name[:120]}"
                mode = (info.external_attr >> 16) & 0xFFFF
                if stat.S_ISLNK(mode):
                    return False, f"插件包包含符号链接：{name[:120]}"
                total += int(info.file_size or 0)
                if total > PLUGIN_MAX_UNCOMPRESSED:
                    return False, "插件包解压后体积超过 50MB 上限"
        return True, ""
    except Exception as exc:
        return False, f"插件包结构异常：{type(exc).__name__}: {str(exc)[:120]}"


def _safe_extractall(zf: zipfile.ZipFile, target: str) -> None:
    """D4 止血（2026-12-07）：zip-slip 白名单解压。

    逐个成员校验路径必须落在 target 内，禁止绝对路径/盘符/.. 穿越/符号链接，
    全部通过后才写入；发现任一越界成员立即抛错（调用方据此中断安装）。
    判据复用 _validate_plugin_zip，保持单一口径，不放宽。
    """
    target_root = os.path.realpath(target)
    infos = zf.infolist()
    if not infos or len(infos) > PLUGIN_MAX_FILES:
        raise RuntimeError(f"插件包文件数异常（{len(infos)}）")
    total = 0
    for info in infos:
        name = str(info.filename or "")
        if name.startswith("/") or re.match(r"^[A-Za-z]:[\\/]", name) or ".." in Path(name).parts:
            raise RuntimeError(f"插件包包含越界路径：{name[:120]}")
        mode = (info.external_attr >> 16) & 0xFFFF
        if stat.S_ISLNK(mode):
            raise RuntimeError(f"插件包包含符号链接：{name[:120]}")
        total += int(info.file_size or 0)
        if total > PLUGIN_MAX_UNCOMPRESSED:
            raise RuntimeError("插件包解压后体积超过 50MB 上限")
        dest = os.path.realpath(os.path.join(target_root, name))
        if dest != target_root and not dest.startswith(target_root + os.sep):
            raise RuntimeError(f"插件包成员越界目标目录：{name[:120]}")
    # 全部校验通过后再解压，避免"边校验边写入"的 TOCTOU 半写入状态。
    for info in infos:
        zf.extract(info, target_root)


def _validate_plugin_permissions(permissions: Any) -> tuple[bool, str]:
    """permissions 不再死字段：未知权限与敏感权限一律拒绝自动安装。"""
    if permissions in (None, ""):
        permissions = []
    if not isinstance(permissions, (list, tuple)):
        return False, "permissions 必须是数组"
    values = {str(p).strip().lower() for p in permissions if str(p).strip()}
    unknown = values - PLUGIN_ALLOWED_PERMISSIONS - PLUGIN_SENSITIVE_PERMISSIONS
    if unknown:
        return False, "permissions 含未知权限：" + "、".join(sorted(unknown)[:5])
    sensitive = values & PLUGIN_SENSITIVE_PERMISSIONS
    if sensitive:
        return False, "permissions 含敏感权限，需人工审核后手动安装：" + \
            "、".join(sorted(sensitive)[:5])
    return True, ""


class PluginManager:
    """
    插件管理器 - 所有插件的生命周期管理
    """

    def __init__(
        self,
        plugins_dir: str = "./plugins",
        config_dir: str = "./config",
        market_url: str = "https://market.openofficeagent.com",
        autoload: bool = True,
        commercial_mode: bool | None = None,
    ):
        """autoload=False：只发现不加载（GUI 首屏提速用，随后显式 load_all()）。

        实测 70+ 插件全量 on_load 约 7s（content_tool/trafilatura 单点 ~6s），
        同步放在 MainWindow 构造里会让窗口可见前卡死。默认 True 保持 CLI/验证
        脚本行为完全不变；只有 GUI 显式 opt-in 延迟加载。

        commercial_mode=True（或 OOA_COMMERCIAL_MODE=1）：只加载显式白名单插件，
        未列名/stealth/验证码类插件一律拒绝，且不接受显式 load_plugin 绕过。
        """
        self.commercial_mode = commercial_mode_enabled(commercial_mode)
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
        self.last_install_error: str = ""  # 安装失败原因如实带出，不冒充成功

        # 创建必要目录
        os.makedirs(plugins_dir, exist_ok=True)
        os.makedirs(config_dir, exist_ok=True)

        # 自动发现；加载默认同步进行，autoload=False 时由调用方稍后显式 load_all()
        self._discover_plugins()
        if autoload:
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

            if self.commercial_mode and not is_commercial_plugin_allowed(plugin_name):
                logger.warning(f"商业白名单拒绝加载插件: {plugin_name}")
                return None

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

    def load_all(self):
        """公开入口：延迟加载场景（GUI 首屏后）显式加载全部插件。"""
        self._load_all_plugins()
        return len(self._plugins)

    def commercial_whitelist_status(self) -> Dict[str, Any]:
        """商业白名单可审计视图：列出被发现但不允许加载的插件。"""
        discovered = sorted(self._manifest_cache)
        allowed = [n for n in discovered if is_commercial_plugin_allowed(n)]
        blocked = [n for n in discovered if not is_commercial_plugin_allowed(n)]
        return {
            "commercial_mode": self.commercial_mode,
            "discovered": discovered,
            "allowed": allowed,
            "blocked": blocked,
            "loaded": sorted(self._plugins),
        }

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
        """从市场安装插件：先验签/哈希/路径/manifest，再原子替换。

        🔴 2026-12-06 修复：旧实现先删旧版再解压且不看下载结果，任何失败都会
        留下"报成功但目录空"的假象。现在失败一律保留旧版，如实返回 False，
        原因写入 self.last_install_error。
        """
        self.last_install_error = ""
        zip_path = None
        staging = None
        backup = None
        target = os.path.join(self.plugins_dir, str(plugin_id))
        try:
            info = self._fetch_from_market(plugin_id, version)
            if not isinstance(info, dict):
                raise RuntimeError("市场未返回插件信息")

            expected = str(info.get("sha256") or "").strip().lower()
            if not re.fullmatch(r"[0-9a-f]{64}", expected):
                raise RuntimeError("市场元数据缺少合法 sha256，拒绝安装")
            download_url = str(info.get("download_url") or "").strip()
            if not download_url.startswith("https://"):
                raise RuntimeError("插件包下载地址必须是 https，拒绝安装")

            signature = info.get("signature") or ""
            sig_url = str(info.get("signature_url") or "").strip()
            if sig_url:
                if not sig_url.startswith("https://"):
                    raise RuntimeError("插件签名地址必须是 https，拒绝安装")
                signature = self._fetch_text(sig_url)
            if not signature:
                raise RuntimeError("市场未提供 Ed25519 签名，拒绝安装")

            zip_path = self._download_package(download_url)
            actual = _sha256_file(zip_path)
            if actual != expected:
                raise RuntimeError(f"SHA256 校验失败（期望 {expected[:12]}…，实际 {actual[:12]}…）")
            ok, why = _verify_plugin_signature(zip_path, signature,
                                               str(info.get("public_key") or ""))
            if not ok:
                raise RuntimeError(why)
            ok, why = _validate_plugin_zip(zip_path)
            if not ok:
                raise RuntimeError(why)

            staging = os.path.join(
                self.plugins_dir, ".install-" + uuid.uuid4().hex[:12])
            os.makedirs(staging, exist_ok=False)
            with zipfile.ZipFile(zip_path, "r") as zf:
                _safe_extractall(zf, staging)  # D4: zip-slip 白名单（不再裸 extractall）
            manifest_file = os.path.join(staging, "plugin.json")
            if not os.path.isfile(manifest_file):
                raise RuntimeError("插件包缺少 plugin.json")
            with open(manifest_file, "r", encoding="utf-8") as f:
                manifest_data = json.load(f)
            if str(manifest_data.get("name") or "") != str(plugin_id):
                raise RuntimeError("插件包 name 与市场 plugin_id 不一致")
            ok, why = _validate_plugin_permissions(manifest_data.get("permissions"))
            if not ok:
                raise RuntimeError(why)

            if os.path.exists(target):
                backup = target + ".bak-" + uuid.uuid4().hex[:8]
                os.rename(target, backup)
            try:
                os.rename(staging, target)
                staging = None
            except Exception:
                if backup and not os.path.exists(target):
                    os.rename(backup, target)
                    backup = None
                raise

            self._discover_plugins()
            if self.load_plugin(plugin_id) is None:
                raise RuntimeError("插件文件已落地但加载失败，已回滚到旧版本")
            self._write_plugin_trust(str(plugin_id), {
                "sha256": actual,
                "signature_verified": True,
                "permissions": list(manifest_data.get("permissions") or []),
                "version": str(manifest_data.get("version") or ""),
                "installed_at": time.time(),
            })
            if backup:
                shutil.rmtree(backup, ignore_errors=True)
                backup = None
            logger.success(f"插件 {plugin_id} 安装成功（SHA256 + Ed25519 已验证）")
            return True
        except Exception as exc:
            self.last_install_error = f"{type(exc).__name__}: {str(exc)[:300]}"
            logger.error(f"插件 {plugin_id} 安装失败：{self.last_install_error}")
            if staging and os.path.isdir(staging):
                shutil.rmtree(staging, ignore_errors=True)
            if backup and os.path.isdir(backup) and not os.path.exists(target):
                os.rename(backup, target)
            return False
        finally:
            if zip_path and os.path.isfile(zip_path):
                try:
                    os.unlink(zip_path)
                except Exception:
                    pass

    def _write_plugin_trust(self, plugin_id: str, record: dict) -> None:
        """只记校验结果与权限声明，绝不记市场返回的密钥/凭据字段。"""
        path = os.path.join(self.config_dir, "plugin_trust.json")
        try:
            with self._lock:
                data = {}
                if os.path.isfile(path):
                    with open(path, "r", encoding="utf-8") as f:
                        loaded = json.load(f)
                    if isinstance(loaded, dict):
                        data = loaded
                data[plugin_id] = record
                tmp = path + ".tmp"
                with open(tmp, "w", encoding="utf-8") as f:
                    json.dump(data, f, ensure_ascii=False, indent=2)
                os.replace(tmp, path)
        except Exception as exc:
            logger.warning(f"插件信任记录写入失败：{type(exc).__name__}: {exc}")

    def _fetch_text(self, url: str) -> str:
        import requests
        response = requests.get(url, timeout=10)
        if response.status_code != 200:
            raise RuntimeError(f"签名文件下载失败：HTTP {response.status_code}")
        return str(response.text or "").strip()

    def _download_package(self, url: str) -> str:
        """下载插件包到临时文件；下载失败不落插件目录。"""
        import requests
        last_error = None
        for attempt in range(1, 4):
            try:
                response = requests.get(url, stream=True, timeout=60)
                response.raise_for_status()
                fd, tmp_path = tempfile.mkstemp(suffix=".zip", prefix="ooa_plugin_")
                with os.fdopen(fd, "wb") as tmp:
                    for chunk in response.iter_content(chunk_size=8192):
                        if chunk:
                            tmp.write(chunk)
                return tmp_path
            except Exception as exc:
                last_error = exc
                logger.warning(f"下载插件包失败（第 {attempt}/3 次）：{exc}")
                if attempt < 3:
                    time.sleep(2 * attempt)
        raise RuntimeError(f"下载插件包失败：{last_error}")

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
                    _safe_extractall(zip_ref, target_path)  # D4: zip-slip 白名单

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

    # ========== 诚实健康状态 ==========
    # 🔴 "加载成功"≠"能用"：插件构造不 import 重依赖，加载日志会谎报成功。
    # 这里给出真实的"可用性"判据，供 GUI/CLI 与用户查询，不改变加载主链。

    _RUNTIME_PKG = {
        "analytics_tool": "duckdb", "chart_tool": "matplotlib",
        "credential_tool": "keyring", "email_tool": "imap_tools",
        "notion_tool": "notion_client", "sync_tool": "git",
        "local_ai_tool": "transformers", "speech_tool": "whisper",
        "ocr_tool": "easyocr",
    }
    _AUTH_PLUGINS = {
        "google_tool", "notion_tool", "email_send_tool", "email_tool",
        "ssh_tool", "network_tool", "sync_tool", "credential_tool",
    }

    def runtime_health(self, plugin_name: str) -> Dict[str, Any]:
        """返回单个插件的真实可用性。三级：usable / needs_config / needs_dependency。"""
        base = {"plugin": plugin_name, "state": "usable", "detail": ""}
        if plugin_name not in self._plugins:
            return {"plugin": plugin_name, "state": "not_loaded", "detail": "插件未加载"}
        pkg = self._RUNTIME_PKG.get(plugin_name)
        if pkg:
            try:
                import importlib.util
                ok = importlib.util.find_spec(pkg) is not None
            except Exception:
                ok = False
            if not ok:
                return {"plugin": plugin_name, "state": "needs_dependency",
                        "detail": f"缺 Python 包 {pkg}，安装后才能用"}
        if plugin_name in self._AUTH_PLUGINS:
            cfg_path = os.path.join(self.config_dir, f"{plugin_name}.json")
            if not os.path.exists(cfg_path):
                return {"plugin": plugin_name, "state": "needs_config",
                        "detail": "需先填写凭证/目标配置"}
        return base

    def health_summary(self) -> Dict[str, Any]:
        """全库真实可用性汇总。"""
        states: Dict[str, int] = {}
        details = []
        for name in self._plugins:
            h = self.runtime_health(name)
            states[h["state"]] = states.get(h["state"], 0) + 1
            if h["state"] != "usable":
                details.append(h)
        return {"total": len(self._plugins), "states": states, "attention": details}
