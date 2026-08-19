"""
插件仓库存储层 - 插件市场服务端的数据核心
负责：插件元数据持久化、插件包(zip)管理、版本管理、搜索、评分、下载计数、审核、统计
存储结构：
    <data_dir>/
    ├── metadata.json           # 全部插件元数据
    └── packages/               # 插件 zip 包
        ├── click_tool_1.0.0.zip
        └── ...
"""

import os
import re
import json
import shutil
import zipfile
import datetime
from collections import defaultdict
from typing import Dict, List, Optional, Tuple

try:
    from loguru import logger
except ImportError:
    import logging

    logging.basicConfig(level=logging.INFO)
    logger = logging.getLogger("openofficeagent.market")

#: 审核状态
STATUS_PENDING = "pending"      # 待审核（新上传默认）
STATUS_APPROVED = "approved"    # 已通过（对外可见）
STATUS_REJECTED = "rejected"    # 已拒绝


def _version_key(version: str) -> tuple:
    """把版本号转为可比较的元组，如 '1.2.3-beta' -> (1, 2, 3, 0)"""
    nums = re.findall(r"\d+", version or "")
    return tuple(int(x) for x in nums) or (0,)


def _today() -> str:
    return datetime.date.today().isoformat()


class PluginStore:
    """插件仓库存储层"""

    def __init__(self, data_dir: str = None):
        self.data_dir = data_dir or os.path.join(os.path.dirname(__file__), "data")
        self.packages_dir = os.path.join(self.data_dir, "packages")
        self.metadata_path = os.path.join(self.data_dir, "metadata.json")
        os.makedirs(self.packages_dir, exist_ok=True)
        #: {plugin_id: {id, created_at, status, downloads, downloads_by_day, ratings, rating_users, versions: {ver: manifest}}}
        self._data: Dict[str, dict] = {}
        self.load()

    # ---------- 持久化 ----------

    def load(self):
        """加载 metadata.json"""
        if os.path.exists(self.metadata_path):
            try:
                with open(self.metadata_path, "r", encoding="utf-8") as f:
                    self._data = json.load(f)
                logger.info(f"加载插件市场数据: {len(self._data)} 个插件")
                self._migrate()
            except Exception as e:
                logger.error(f"加载 metadata.json 失败: {e}")
                self._data = {}

    def _migrate(self):
        """旧数据兼容：补齐 status / downloads_by_day / rating_users 字段"""
        for entry in self._data.values():
            entry.setdefault("status", STATUS_APPROVED)  # 旧插件视为已审核通过
            entry.setdefault("downloads_by_day", {})
            entry.setdefault("ratings", [])
            entry.setdefault("rating_users", {})

    def save(self):
        """保存 metadata.json"""
        with open(self.metadata_path, "w", encoding="utf-8") as f:
            json.dump(self._data, f, indent=2, ensure_ascii=False)
        logger.debug("插件市场数据已保存")

    # ---------- 工具 ----------

    def _base_url(self, request) -> str:
        """从请求构造基础 URL（用于生成绝对 download_url）"""
        host = request.headers.get("Host", "localhost")
        return f"http://{host}"

    def _rating_aggregate(self, entry: dict) -> Tuple[float, int]:
        """评分聚合：(平均分, 评分人数)。优先使用按用户去重的 rating_users。"""
        users = entry.get("rating_users") or {}
        if users:
            values = [float(v) for v in users.values()]
            return round(sum(values) / len(values), 1), len(values)
        ratings = entry.get("ratings") or []
        if ratings:
            values = [float(v) for v in ratings]
            return round(sum(values) / len(values), 1), len(values)
        return 0.0, 0

    def _entry_to_info(
        self, plugin_id: str, entry: dict, version: str, base_url: str
    ) -> Optional[dict]:
        """把存储条目转为对外 API 的插件信息 dict"""
        versions = entry.get("versions", {})
        manifest = versions.get(version) or self._latest_manifest(entry)
        if manifest is None:
            return None

        rating, rating_count = self._rating_aggregate(entry)

        info = dict(manifest)
        info["id"] = plugin_id
        info["version"] = manifest["version"]
        info["downloads"] = entry.get("downloads", 0)
        info["rating"] = rating
        info["rating_count"] = rating_count
        info["status"] = entry.get("status", STATUS_APPROVED)
        info["author"] = manifest.get("author") or entry.get("uploaded_by", "")
        info["uploaded_by"] = entry.get("uploaded_by", "")
        info["reviewed_at"] = entry.get("reviewed_at", "")
        info["updated_at"] = manifest.get("published_at", entry.get("created_at", ""))
        info["versions"] = sorted(versions.keys(), key=_version_key, reverse=True)
        info["download_url"] = (
            f"{base_url}/api/plugins/{plugin_id}/{manifest['version']}/download"
        )
        if manifest.get("icon"):
            info["icon_url"] = (
                f"{base_url}/api/plugins/{plugin_id}/{manifest['version']}/icon"
            )
        return info

    def _latest_manifest(self, entry: dict) -> Optional[dict]:
        """取最新版本 manifest"""
        versions = entry.get("versions", {})
        if not versions:
            return None
        latest = max(versions.keys(), key=_version_key)
        return versions[latest]

    def _sorted_entries(self, status: str = "") -> List[Tuple[str, dict]]:
        """按创建时间排序的 (id, entry) 列表；status 非空时过滤"""
        items = self._data.items()
        if status:
            items = [(pid, e) for pid, e in items if e.get("status") == status]
        return sorted(items, key=lambda kv: kv[1].get("created_at", ""), reverse=True)

    # ---------- 查询 ----------

    def list_plugins(self, base_url: str = "", status: str = STATUS_APPROVED) -> List[dict]:
        """获取插件列表（默认只列已审核通过的）"""
        return [
            self._entry_to_info(pid, entry, "latest", base_url)
            for pid, entry in self._sorted_entries(status)
        ]

    def get_plugin(self, plugin_id: str, version: str = "latest", base_url: str = "") -> Optional[dict]:
        """获取指定插件（指定版本或 latest）"""
        entry = self._data.get(plugin_id)
        if not entry:
            return None
        if version == "latest":
            manifest = self._latest_manifest(entry)
            if manifest is None:
                return None
            version = manifest["version"]
        return self._entry_to_info(plugin_id, entry, version, base_url)

    def get_versions(self, plugin_id: str) -> List[str]:
        """获取插件的所有版本（降序）"""
        entry = self._data.get(plugin_id)
        if not entry:
            return []
        return sorted(entry.get("versions", {}).keys(), key=_version_key, reverse=True)

    def search(
        self,
        query: str = "",
        plugin_type: str = "",
        category: str = "",
        page: int = 1,
        per_page: int = 20,
        base_url: str = "",
        status: str = STATUS_APPROVED,
    ) -> Tuple[List[dict], int]:
        """
        搜索插件（名称/描述/作者/标签/类型 子串匹配，大小写不敏感）
        返回 (结果列表, 总数)
        """
        q = query.strip().lower()
        results = []
        for pid, entry in self._sorted_entries(status):
            manifest = self._latest_manifest(entry)
            if not manifest:
                continue
            if plugin_type and manifest.get("type", "") != plugin_type:
                continue
            haystack = " ".join(
                [
                    pid,
                    manifest.get("name", ""),
                    manifest.get("description", ""),
                    manifest.get("author", ""),
                    entry.get("uploaded_by", ""),
                    " ".join(manifest.get("tags", [])),
                ]
            ).lower()
            if q and q not in haystack:
                continue
            if category and category.lower() not in haystack:
                continue
            info = self._entry_to_info(pid, entry, "latest", base_url)
            if info:
                results.append(info)

        total = len(results)
        start = (max(page, 1) - 1) * per_page
        return results[start : start + per_page], total

    def categories(self) -> List[str]:
        """获取所有插件类型（作为分类）"""
        types = set()
        for entry in self._data.values():
            manifest = self._latest_manifest(entry)
            if manifest and manifest.get("type"):
                types.add(manifest["type"])
        return sorted(types)

    def top(self, limit: int = 10, base_url: str = "", plugin_type: str = "", status: str = STATUS_APPROVED) -> List[dict]:
        """热门插件（按下载量降序，其次评分）；可按类型过滤"""
        infos = []
        for pid, e in self._data.items():
            if status and e.get("status") != status:
                continue
            if plugin_type:
                manifest = self._latest_manifest(e)
                if manifest is None or manifest.get("type", "") != plugin_type:
                    continue
            info = self._entry_to_info(pid, e, "latest", base_url)
            if info:
                infos.append(info)
        infos.sort(key=lambda i: (i["downloads"], i["rating"]), reverse=True)
        return infos[:limit]

    # ---------- 发布 / 删除 / 审核 ----------

    def publish(
        self,
        zip_bytes: bytes,
        filename: str,
        base_url: str = "",
        uploaded_by: str = "",
        status: str = STATUS_PENDING,
    ) -> Tuple[dict, str]:
        """
        发布插件包（默认进入待审核状态；status 参数供管理员直接发布已审核插件）
        返回 (插件信息, 消息)
        """
        # 1. 校验 zip 并解析 plugin.json
        manifest, zip_name = self._extract_manifest(zip_bytes)
        if manifest is None:
            return {}, "插件包无效：缺少或损坏的 plugin.json"

        plugin_id = manifest.get("name", "")
        version = manifest.get("version", "0.0.1")
        if not plugin_id:
            return {}, "插件包无效：plugin.json 缺少 name"

        # 2. 保存 zip 包
        package_file = f"{plugin_id}_{version}.zip"
        package_path = os.path.join(self.packages_dir, package_file)
        with open(package_path, "wb") as f:
            f.write(zip_bytes)

        # 3. 更新元数据
        entry = self._data.setdefault(
            plugin_id,
            {
                "id": plugin_id,
                "created_at": datetime.datetime.now().isoformat(timespec="seconds"),
                "downloads": 0,
                "downloads_by_day": {},
                "ratings": [],
                "rating_users": {},
                "status": status,
                "uploaded_by": uploaded_by,
                "versions": {},
            },
        )
        manifest["published_at"] = datetime.datetime.now().isoformat(timespec="seconds")
        manifest["filename"] = package_file
        entry["versions"][version] = manifest
        # 重新上传（升级版本）时保持原审核状态；新插件默认待审核
        if status:
            entry["status"] = status
        elif not entry.get("status"):
            entry["status"] = STATUS_PENDING
        if uploaded_by:
            entry["uploaded_by"] = uploaded_by
        elif not entry.get("uploaded_by"):
            entry["uploaded_by"] = ""

        self.save()

        info = self.get_plugin(plugin_id, version, base_url)
        existed = len(entry["versions"]) > 1
        message = f"插件 {plugin_id} v{version} 发布成功" + (
            "（覆盖旧版本）" if existed else ""
        )
        logger.success(message)
        return info, message

    def set_status(self, plugin_id: str, status: str, reviewer: str = "") -> Optional[dict]:
        """审核插件：status ∈ pending/approved/rejected。返回更新后的插件信息。"""
        if status not in (STATUS_PENDING, STATUS_APPROVED, STATUS_REJECTED):
            return None
        entry = self._data.get(plugin_id)
        if entry is None:
            return None
        entry["status"] = status
        entry["reviewed_at"] = datetime.datetime.now().isoformat(timespec="seconds")
        entry["reviewer"] = reviewer
        self.save()
        logger.info(f"插件审核: {plugin_id} -> {status} (by {reviewer})")
        return self.get_plugin(plugin_id, "latest", "")

    def delete(self, plugin_id: str) -> bool:
        """删除插件（含全部版本）"""
        entry = self._data.pop(plugin_id, None)
        if entry is None:
            return False
        for manifest in entry.get("versions", {}).values():
            package_path = os.path.join(
                self.packages_dir, manifest.get("filename", "")
            )
            if os.path.exists(package_path):
                os.remove(package_path)
        self.save()
        logger.info(f"插件已删除: {plugin_id}")
        return True

    # ---------- 评分 / 下载 ----------

    def rate(self, plugin_id: str, rating: float, user_id: str = "") -> Optional[dict]:
        """为插件评分（1-5 分）。user_id 提供时按用户去重（重复评分覆盖）。"""
        entry = self._data.get(plugin_id)
        if entry is None:
            return None
        rating = max(1.0, min(5.0, float(rating)))
        entry.setdefault("ratings", [])
        entry.setdefault("rating_users", {})
        if user_id:
            # 用户去重：同用户重复评分覆盖旧值
            if user_id in entry["rating_users"]:
                old = entry["rating_users"][user_id]
                if old in entry["ratings"]:
                    entry["ratings"].remove(old)
            entry["rating_users"][user_id] = rating
        entry["ratings"].append(rating)
        self.save()
        avg, count = self._rating_aggregate(entry)
        return {
            "id": plugin_id,
            "rating": avg,
            "rating_count": count,
            "your_rating": rating,
        }

    def rating_detail(self, plugin_id: str) -> Optional[dict]:
        """评分详情：平均分 / 人数 / 1-5 星分布"""
        entry = self._data.get(plugin_id)
        if entry is None:
            return None
        avg, count = self._rating_aggregate(entry)
        users = entry.get("rating_users") or {}
        values = [float(v) for v in users.values()] if users else [float(v) for v in entry.get("ratings", [])]
        dist = {str(s): 0 for s in range(1, 6)}
        for v in values:
            dist[str(int(v))] = dist.get(str(int(v)), 0) + 1
        return {
            "id": plugin_id,
            "rating": avg,
            "rating_count": count,
            "distribution": dist,
        }

    def get_package_path(self, plugin_id: str, version: str = "latest") -> Optional[str]:
        """获取插件包文件路径（下载用）"""
        entry = self._data.get(plugin_id)
        if entry is None:
            return None
        if version == "latest":
            manifest = self._latest_manifest(entry)
        else:
            manifest = entry.get("versions", {}).get(version)
        if manifest is None:
            return None
        package_path = os.path.join(
            self.packages_dir, manifest.get("filename", "")
        )
        return package_path if os.path.exists(package_path) else None

    def increment_downloads(self, plugin_id: str, version: str):
        """下载计数 +1（含按日统计）"""
        entry = self._data.get(plugin_id)
        if entry is None:
            return
        entry["downloads"] = entry.get("downloads", 0) + 1
        entry.setdefault("downloads_by_day", {})
        day = _today()
        entry["downloads_by_day"][day] = entry["downloads_by_day"].get(day, 0) + 1
        self.save()

    # ---------- 统计 ----------

    def stats(self, base_url: str = "", days: int = 30) -> dict:
        """市场统计：总插件数/总下载/总评分/按日下载趋势/热门榜/评分榜"""
        total_plugins = 0
        total_downloads = 0
        total_ratings = 0
        by_day: Dict[str, int] = defaultdict(int)
        rating_sum = 0.0
        for pid, entry in self._data.items():
            if entry.get("status") != STATUS_APPROVED:
                continue
            total_plugins += 1
            total_downloads += entry.get("downloads", 0)
            for d, c in (entry.get("downloads_by_day") or {}).items():
                by_day[d] += c
            avg, cnt = self._rating_aggregate(entry)
            total_ratings += cnt
            rating_sum += avg * cnt

        # 最近 N 天趋势（补零）
        today = datetime.date.today()
        trend = []
        for i in range(days - 1, -1, -1):
            d = (today - datetime.timedelta(days=i)).isoformat()
            trend.append({"date": d, "downloads": by_day.get(d, 0)})

        return {
            "total_plugins": total_plugins,
            "total_downloads": total_downloads,
            "total_ratings": total_ratings,
            "avg_rating": round(rating_sum / total_ratings, 2) if total_ratings else 0.0,
            "downloads_trend": trend,
            "top_downloads": self.top(10, base_url, status=STATUS_APPROVED),
            "top_rated": sorted(
                (
                    self._entry_to_info(pid, e, "latest", base_url)
                    for pid, e in self._data.items()
                    if e.get("status") == STATUS_APPROVED
                ),
                key=lambda i: (i["rating"], i["rating_count"]),
                reverse=True,
            )[:10],
            "pending_count": sum(
                1 for e in self._data.values() if e.get("status") == STATUS_PENDING
            ),
        }

    # ---------- 内部 ----------

    @staticmethod
    def _extract_manifest(zip_bytes: bytes) -> Tuple[Optional[dict], Optional[str]]:
        """从 zip 字节流中提取 plugin.json 并校验"""
        import io

        try:
            with zipfile.ZipFile(io.BytesIO(zip_bytes)) as zf:
                names = zf.namelist()
                # 查找 plugin.json（顶层或唯一匹配）
                candidates = [
                    n for n in names if n.endswith("plugin.json") and "/" not in n.rstrip("/")
                ]
                if not candidates:
                    # 允许在单个顶层目录内
                    candidates = [
                        n for n in names if n.endswith("plugin.json")
                    ]
                if not candidates:
                    return None, None
                with zf.open(candidates[0]) as f:
                    manifest = json.loads(f.read().decode("utf-8"))
                # 校验必需字段
                if not manifest.get("name") or not manifest.get("version"):
                    return None, None
                return manifest, candidates[0]
        except Exception as e:
            logger.error(f"解析插件包失败: {e}")
            return None, None
