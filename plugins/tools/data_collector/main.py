# -*- coding: utf-8 -*-
"""营销数据自动采集插件（data_collector）

痛点：marketing_review 的数据靠人工回填——打开每个平台后台、抄数字、换算"1.2万"、
再录进系统，一天几十分钟纯体力活。本插件把这件事自动化：
  - collect: 从配置的数据页 URL 采集（requests + CSS/XPath，静态页直采）
  - collect_and_record: 采集后自动回填 marketing_review（一步到位）
  - from_manual: 把人工贴的文本（"播放1.2万 点赞800"）解析后回填 —— 动态页兜底
  - templates: 平台采集模板管理

数字规范化（体力活核心）：1.2万/3.4w/5k/1,234/12.3亿 → int。
红线：只做读取与回填；不自动登录、不碰验证码、不伪造指纹、单次串行低频。
公开层自包含，仅用 requests + 标准库；动态页靠 run_task 语义采集（可选，不硬编码 selector）。
"""
from __future__ import annotations

import json
import os
import re
from datetime import datetime
from pathlib import Path

from sdk.plugin_base import ToolPlugin

try:
    import requests
except ImportError:
    requests = None

try:
    from loguru import logger
except ImportError:
    import logging
    logging.basicConfig(level=logging.INFO)
    logger = logging.getLogger("data_collector")

# 采集字段 → marketing_review 指标映射（统一口径）
METRIC_ALIASES = {
    "views": ["views", "播放", "播放量", "曝光", "阅读", "阅读量", "浏览量", "观看"],
    "likes": ["likes", "点赞", "点赞数", "喜欢", "赞"],
    "comments": ["comments", "评论", "评论数", "留言"],
    "shares": ["shares", "转发", "分享", "分享数", "转发数"],
    "conversions": ["conversions", "转化", "成交", "下单", "订单"],
    "leads": ["leads", "线索", "留资", "咨询", "私信"],
}

DEFAULT_TEMPLATES = {
    "xiaohongshu": {
        "label": "小红书", "url": "",
        "fields": {"views": {"selectors": [".view-count", "[class*='read']"]},
                   "likes": {"selectors": [".like-count", "[class*='like']"]},
                   "comments": {"selectors": [".comment-count", "[class*='comment']"]}},
        "note": "公开数据页可直采；创作后台需本人登录后用语义采集",
    },
    "douyin": {
        "label": "抖音", "url": "",
        "fields": {"views": {"selectors": ["[data-e2e='video-play']", ".video-card__play"]},
                   "likes": {"selectors": ["[data-e2e='video-like']", ".video-card__like"]},
                   "comments": {"selectors": ["[data-e2e='video-comment']", ".video-card__comment"]}},
        "note": "创作者中心需登录态；字段可复用 config/site_templates/douyin_capture.json",
    },
    "wechat": {
        "label": "公众号", "url": "",
        "fields": {"views": {"selectors": [".read-count", "#js_to_bar"]},
                   "likes": {"selectors": [".like-count", "#js_like_service"]}},
        "note": "后台数据需本人登录，建议用 from_manual 粘贴",
    },
    "generic": {
        "label": "通用", "url": "",
        "fields": {"views": {"selectors": [".views", ".play", ".exposure"]},
                   "likes": {"selectors": [".likes", ".like"]},
                   "comments": {"selectors": [".comments", ".comment"]}},
        "note": "自建数据页/落地页用此模板，CSS 选择器按实际页面配置",
    },
}


def normalize_number(text) -> int:
    """把 '1.2万'/'3.4w'/'5k'/'1,234'/'12.3亿' 规范成整数。体力活自动化的核心。"""
    if text is None:
        return 0
    if isinstance(text, (int, float)):
        return max(0, int(text))
    s = str(text).strip().replace(",", "").replace("，", "")
    m = re.search(r"(-?\d+(?:\.\d+)?)\s*([万亿wkK千万]?)", s)
    if not m:
        return 0
    num = float(m.group(1))
    unit = m.group(2)
    mult = {"万": 10000, "w": 10000, "W": 10000, "亿": 100000000,
            "k": 1000, "K": 1000, "千": 1000, "": 1}.get(unit, 1)
    return max(0, int(num * mult))


class DataCollectorTool(ToolPlugin):
    def __init__(self):
        self.config: dict = {}
        self.config_path = Path(os.path.expanduser("~/OOAWorkspace/data_collector_config.json"))
        self.review_db = Path(os.path.expanduser("~/OOAWorkspace/marketing_review.json"))

    def get_name(self) -> str:
        return "data_collector"

    def get_version(self) -> str:
        return "1.0.0"

    def configure(self, config: dict):
        super().configure(config)
        self.config = config or {}
        self.config_path = Path(os.path.expanduser(
            self.config.get("config_path", "~/OOAWorkspace/data_collector_config.json")))
        self.review_db = Path(os.path.expanduser(
            self.config.get("review_db_path", "~/OOAWorkspace/marketing_review.json")))
        self.config_path.parent.mkdir(parents=True, exist_ok=True)
        if not self.config_path.exists():
            self._save_config({"templates": DEFAULT_TEMPLATES})

    def get_description(self) -> str:
        return f"""
营销数据自动采集（消除人工回填体力活；只读取不发布，单次低频）
- templates: 列出/初始化平台采集模板
- set_template: 配置某平台数据页 url 与字段 selector
- collect: 采集指定平台数据页（静态页 requests 直采）
- collect_and_record: 采集后自动回填 marketing_review（一步到位）
- from_manual: 解析人工贴的文本（如"播放1.2万 点赞800 评论56"）回填
- normalize: 把中文数字（1.2万/3.4w/5k）转成整数
"""

    def get_parameters_schema(self) -> dict:
        return {
            "type": "object",
            "properties": {
                "action": {"type": "string",
                           "enum": ["templates", "set_template", "collect",
                                    "collect_and_record", "from_manual", "normalize"]},
                "platform": {"type": "string"},
                "url": {"type": "string"},
                "fields": {"type": "object"},
                "topic": {"type": "string"},
                "date": {"type": "string"},
                "text": {"type": "string", "description": "人工贴的原始文本（from_manual）"},
                "value": {"type": "string", "description": "待规范化的数字（normalize）"},
                "timeout": {"type": "number"},
            },
            "required": ["action"],
        }

    # ---------- 配置 ----------
    def _load_config(self) -> dict:
        try:
            d = json.loads(self.config_path.read_text(encoding="utf-8"))
            if isinstance(d, dict) and "templates" in d:
                return d
        except Exception:
            pass
        return {"templates": DEFAULT_TEMPLATES}

    def _save_config(self, d: dict) -> None:
        self.config_path.write_text(json.dumps(d, ensure_ascii=False, indent=2), encoding="utf-8")

    # ---------- 指标映射 ----------
    @staticmethod
    def _match_metric(name: str) -> str | None:
        n = str(name).strip().lower()
        for canonical, aliases in METRIC_ALIASES.items():
            for a in aliases:
                if n == a.lower() or a.lower() in n:
                    return canonical
        return None

    # ---------- 数字规范化 ----------
    def _normalize(self, k: dict) -> dict:
        return {"success": True, "value": normalize_number(k.get("value")),
                "raw": str(k.get("value") or "")}

    # ---------- 模板 ----------
    def _templates(self, k: dict) -> dict:
        d = self._load_config()
        return {"success": True, "templates": d["templates"], "count": len(d["templates"])}

    def _set_template(self, k: dict) -> dict:
        platform = str(k.get("platform") or "").strip()
        if not platform:
            return {"success": False, "error": "platform 必填"}
        d = self._load_config()
        cur = d["templates"].get(platform, {"label": platform, "fields": {}})
        if k.get("url") is not None:
            cur["url"] = str(k["url"])
        if isinstance(k.get("fields"), dict):
            cur["fields"] = k["fields"]
        d["templates"][platform] = cur
        self._save_config(d)
        return {"success": True, "platform": platform, "template": cur}

    # ---------- 采集（静态页直采） ----------
    def _fetch_text(self, url: str, timeout: float) -> str | None:
        # 本地 file:// 也支持：用户导出的数据页是真实场景，且便于离线验收
        if url.lower().startswith("file://"):
            try:
                from urllib.parse import urlparse, unquote
                parsed = urlparse(url)
                raw = unquote(parsed.path)
                # Windows file:///H:/path → 去掉首斜杠得 H:/path
                if re.match(r"^/[A-Za-z]:", raw):
                    raw = raw[1:]
                return Path(raw).read_text(encoding="utf-8", errors="ignore")
            except Exception as e:
                logger.warning(f"本地页面读取失败 {url}: {e}")
                return None
        if requests is None:
            return None
        try:
            r = requests.get(url, timeout=timeout, headers={"User-Agent": "Mozilla/5.0"})
            r.raise_for_status()
            return r.text
        except Exception as e:
            logger.warning(f"采集请求失败 {url}: {e}")
            return None

    @staticmethod
    def _css_text(html: str, selector: str) -> str:
        """极简 CSS 文本提取（class/id 选择器），不引入 bs4 依赖。
        复杂页面请用语义采集或配置 spider_tool 的 XPath。"""
        sel = selector.strip()
        if sel.startswith("."):
            cls = re.escape(sel[1:].split()[0])
            m = re.search(rf'<[^>]*class="[^"]*\b{cls}\b[^"]*"[^>]*>(.*?)</', html, re.S | re.I)
            if m:
                return re.sub(r"<[^>]+>", "", m.group(1)).strip()
        elif sel.startswith("#"):
            sid = re.escape(sel[1:].split()[0])
            m = re.search(rf'<[^>]*id="{sid}"[^>]*>(.*?)</', html, re.S | re.I)
            if m:
                return re.sub(r"<[^>]+>", "", m.group(1)).strip()
        return ""

    def _collect(self, k: dict) -> dict:
        platform = str(k.get("platform") or "generic").strip()
        d = self._load_config()
        tpl = d["templates"].get(platform) or d["templates"].get("generic")
        url = str(k.get("url") or tpl.get("url") or "").strip()
        if not url:
            return {"success": False,
                    "error": f"平台「{platform}」未配置 url，请先用 set_template 配置或本次传 url"}
        html = self._fetch_text(url, float(k.get("timeout", 10)))
        if html is None:
            return {"success": False,
                    "error": "静态采集失败（可能需登录/JS渲染）。动态页请用语义采集或 from_manual 粘贴"}
        metrics = {}
        detail = {}
        for field, spec in (tpl.get("fields") or {}).items():
            canonical = self._match_metric(field) or field
            raw = ""
            for sel in (spec.get("selectors") or []):
                raw = self._css_text(html, str(sel))
                if raw:
                    break
            metrics[canonical] = normalize_number(raw)
            detail[field] = {"raw": raw, "value": metrics[canonical]}
        return {"success": True, "platform": platform, "url": url,
                "metrics": metrics, "detail": detail,
                "note": "静态页直采；selector 未命中返回0，请核对模板或改用语义采集"}

    # ---------- 采集 + 自动回填 ----------
    def _record_into_review(self, metrics: dict, topic: str, platform: str, date: str) -> dict:
        """回填到 marketing_review。公开层插件间通过文件+契约调用，不 import 私域。"""
        try:
            payload = {"topic": topic, "platform": platform, "date": date}
            payload.update({m: metrics.get(m, 0) for m in
                            ["views", "likes", "comments", "shares", "conversions", "leads"]})
            # 复用 marketing_review 插件（公开层，合法）
            import importlib.util
            mr_path = Path(__file__).resolve().parents[1] / "marketing_review" / "main.py"
            spec = importlib.util.spec_from_file_location("_oa_mr", mr_path)
            mod = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(mod)
            tool = mod.MarketingReviewTool()
            tool.configure({"db_path": str(self.review_db)})
            return tool.execute(None, action="record", **payload)
        except Exception as e:
            return {"success": False, "error": f"回填失败: {type(e).__name__}: {e}"}

    def _collect_and_record(self, k: dict) -> dict:
        topic = str(k.get("topic") or "").strip()
        if not topic:
            return {"success": False, "error": "回填需要 topic（同源内容标识）"}
        c = self._collect(k)
        if not c.get("success"):
            return c
        date = str(k.get("date") or datetime.now().strftime("%Y-%m-%d"))
        rec = self._record_into_review(c["metrics"], topic, c["platform"], date)
        return {"success": bool(rec.get("success")), "collected": c,
                "record": rec, "review_db": str(self.review_db)}

    # ---------- 人工文本解析回填（动态页兜底） ----------
    def _from_manual(self, k: dict) -> dict:
        text = str(k.get("text") or "").strip()
        topic = str(k.get("topic") or "").strip()
        platform = str(k.get("platform") or "generic").strip()
        if not text:
            return {"success": False, "error": "text 必填"}
        if not topic:
            return {"success": False, "error": "回填需要 topic"}
        metrics = {}
        # 逐行/逐段解析 "播放1.2万 点赞800 评论56"
        for canonical, aliases in METRIC_ALIASES.items():
            for a in aliases:
                m = re.search(rf"{re.escape(a)}\s*[:：]?\s*(\d+(?:\.\d+)?\s*[万亿wkK千]?)", text, re.I)
                if m:
                    metrics[canonical] = normalize_number(m.group(1))
                    break
        if not metrics:
            return {"success": False,
                    "error": "未识别到指标，格式示例：播放1.2万 点赞800 评论56 线索3"}
        date = str(k.get("date") or datetime.now().strftime("%Y-%m-%d"))
        rec = self._record_into_review(metrics, topic, platform, date)
        return {"success": bool(rec.get("success")), "parsed_metrics": metrics,
                "record": rec, "hint": "动态页无法直采时，抄关键数字贴进来即可自动换算回填"}

    def execute(self, page, **kwargs) -> dict:
        action = (kwargs.get("action") or "templates").strip()
        handlers = {
            "templates": self._templates, "set_template": self._set_template,
            "collect": self._collect, "collect_and_record": self._collect_and_record,
            "from_manual": self._from_manual, "normalize": self._normalize,
        }
        fn = handlers.get(action)
        if not fn:
            return {"success": False, "error": f"未知 action: {action}"}
        try:
            return fn(kwargs)
        except Exception as e:
            logger.exception("data_collector 执行失败")
            return {"success": False, "error": f"{type(e).__name__}: {e}"}
