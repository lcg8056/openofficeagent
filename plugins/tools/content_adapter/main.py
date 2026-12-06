# -*- coding: utf-8 -*-
"""同源不同形文案适配插件（content_adapter）

解决营销痛点：一份原稿原样发六个平台 = 被判搬运、权重互殴、谁都没优化。
本插件把一份原稿按各平台调性改写成"标题/正文/标签/话题"，观点与事实不变，只做形式适配。

两种模式：
- 纯本地（默认兜底，零依赖）：按平台画像做标题截断+钩子开头+话题补齐+结构提示，
  保证没配 LLM 也能出可用草稿。
- LLM 增强（可选）：探测 llm_adapter / gateway，按画像让模型改写，效果更好；
  失败自动回退本地，绝不因 LLM 不可用而阻断。

输出可直接喂给 content_distributor 的 platforms[] 配置。
"""
from __future__ import annotations

import json
import os
import re
from datetime import datetime
from pathlib import Path

from sdk.plugin_base import ToolPlugin

from profiles import PLATFORMS, get_profile, list_platforms

try:
    from loguru import logger
except ImportError:
    import logging
    logging.basicConfig(level=logging.INFO)
    logger = logging.getLogger("content_adapter")

BASE_DIR = Path(__file__).resolve().parent
ROOT = BASE_DIR.parents[1]


class ContentAdapterTool(ToolPlugin):
    """同源不同形文案适配。"""

    def __init__(self):
        self.config: dict = {}
        self.use_llm = True
        self.save_dir = Path(os.path.expanduser("~/OOAWorkspace/adapted"))

    def get_name(self) -> str:
        return "content_adapter"

    def get_version(self) -> str:
        return "1.0.0"

    def configure(self, config: dict):
        super().configure(config)
        self.config = config or {}
        self.use_llm = bool(self.config.get("use_llm", True))
        self.save_dir = Path(os.path.expanduser(
            self.config.get("save_dir", "~/OOAWorkspace/adapted")))

    def get_description(self) -> str:
        return """
同源不同形文案适配（营销发布痛点②：一份原稿原样发多平台=被判搬运）
- platforms: 列出支持的平台画像
- adapt: 把一份原稿适配到指定平台（一份→多份，观点事实不变只改形式）
- adapt_all: 一次适配到多个平台，产出可直接喂给 content_distributor 的配置
- 纯本地规则兜底，配了 LLM 自动增强，LLM 失败自动回退，绝不阻断
"""

    def get_parameters_schema(self) -> dict:
        return {
            "type": "object",
            "properties": {
                "action": {"type": "string", "enum": ["platforms", "adapt", "adapt_all"]},
                "title": {"type": "string", "description": "原稿标题"},
                "body": {"type": "string", "description": "原稿正文"},
                "tags": {"type": "array", "items": {"type": "string"}, "description": "原稿标签"},
                "platform": {"type": "string", "description": "单个目标平台 key（adapt）"},
                "platforms": {"type": "array", "items": {"type": "string"},
                              "description": "多个目标平台 key（adapt_all）"},
                "save": {"type": "boolean", "description": "是否落盘 JSON（默认 True）"},
            },
            "required": ["action"],
        }

    # ---------- 平台列表 ----------
    def _platforms(self, **kwargs) -> dict:
        return {"success": True, "platforms": list_platforms(),
                "count": len(PLATFORMS)}

    # ---------- 核心：单平台适配 ----------
    def _adapt_one(self, platform: str, title: str, body: str, tags: list) -> dict:
        p = get_profile(platform)
        if not p:
            return {"platform": platform, "success": False,
                    "error": f"未知平台，可选: {', '.join(PLATFORMS)}"}
        adapted = self._adapt_local(p, title, body, tags)
        used = "local"
        if self.use_llm:
            llm_result = self._try_llm(p, title, body, tags)
            if llm_result:
                adapted = llm_result
                used = "llm"
        adapted["used"] = used
        adapted["platform"] = platform
        adapted["platform_label"] = p["label"]
        return adapted

    def _adapt_local(self, p: dict, title: str, body: str, tags: list) -> dict:
        """纯本地规则适配：零依赖、可解释、不编造事实。"""
        clean_body = (body or "").strip()
        # 标题：截断到平台上限，保留完整语义（不硬切词）
        t = (title or "").strip()
        if len(t) > p["title_max"]:
            cut = t[:p["title_max"]]
            t = cut.rsplit("，", 1)[0].rsplit("。", 1)[0].rsplit(" ", 1)[0] or cut
        # 开头钩子：平台风格差异化，只加形式不造事实
        hook = p["hook"][0] if p["hook"] else ""
        hooked = (hook + clean_body) if hook and not clean_body.startswith(hook) else clean_body
        # 正文上限
        if len(hooked) > p["body_max"]:
            hooked = hooked[:p["body_max"]] + "…（详见完整版）"
        # 话题：平台数量上限 + 前缀
        src_tags = [str(x).strip().lstrip("#") for x in (tags or []) if str(x).strip()]
        n = p["topics"]
        out_tags = [f"{p['tag_prefix']}{x}" for x in src_tags[:n]] if p["tag_prefix"] else src_tags[:n]
        return {
            "success": True,
            "title": t,
            "body": hooked,
            "tags": out_tags,
            "topics": out_tags,
            "style": p["style"],
            "structure": p["structure"],
            "title_hint": p["title_hint"],
            "note": "本地规则适配：标题截断+风格钩子+话题规范化，事实观点未改动",
        }

    def _try_llm(self, p: dict, title: str, body: str, tags: list) -> dict | None:
        """尝试走 LLM 按平台画像改写；任何失败返回 None 回退本地。"""
        try:
            from plugins.llm.llm_adapter.main import LlmAdapterTool
            llm = LlmAdapterTool()
        except Exception:
            return None
        prompt = (
            "你是多平台内容运营专家。请把下面这份原稿适配到【{label}】平台。\n"
            "要求：只改变表达形式（标题/文风/结构/话题），绝不编造新事实、新数据、新承诺。\n"
            "平台画像：标题≤{tmax}字；文风={style}；结构={structure}；标题建议={hint}；话题数={topics}。\n"
            "严格输出 JSON：{{\"title\":\"...\",\"body\":\"...\",\"tags\":[\"...\"]}}\n\n"
            "原稿标题：{title}\n原稿正文：{body}\n原稿标签：{tags}"
        ).format(label=p["label"], tmax=p["title_max"], style=p["style"],
                 structure=p["structure"], hint=p["title_hint"], topics=p["topics"],
                 title=title or "", body=(body or "")[:3000], tags=", ".join(tags or []))
        try:
            # llm_adapter 的 execute 契约探测：常见 action=chat/complete
            for payload in (
                {"action": "chat", "messages": [{"role": "user", "content": prompt}]},
                {"action": "complete", "prompt": prompt},
                {"action": "generate", "prompt": prompt},
            ):
                try:
                    r = llm.execute(None, **payload)
                except Exception:
                    continue
                if not isinstance(r, dict) or not r.get("success"):
                    continue
                text = r.get("text") or r.get("answer") or r.get("content") or ""
                parsed = self._parse_llm_json(str(text))
                if parsed:
                    parsed.update({"style": p["style"], "structure": p["structure"],
                                   "note": "LLM 按平台画像改写，事实观点校验需人工确认"})
                    return parsed
        except Exception:
            return None
        return None

    @staticmethod
    def _parse_llm_json(text: str) -> dict | None:
        # 容忍 ```json ... ``` 包裹和前后废话
        m = re.search(r"\{[\s\S]*\}", text or "")
        if not m:
            return None
        try:
            data = json.loads(m.group(0))
        except Exception:
            return None
        if not isinstance(data, dict) or not data.get("title") or not data.get("body"):
            return None
        tags = data.get("tags") or []
        if isinstance(tags, str):
            tags = [x.strip() for x in re.split(r"[,，\s]+", tags) if x.strip()]
        return {"title": str(data["title"]), "body": str(data["body"]),
                "tags": [str(x) for x in tags]}

    # ---------- adapter ----------
    def _adapt(self, kwargs: dict, many: bool) -> dict:
        title = str(kwargs.get("title") or "").strip()
        body = str(kwargs.get("body") or "").strip()
        tags = kwargs.get("tags") or []
        if not title and not body:
            return {"success": False, "error": "title/body 至少提供一个"}
        if many:
            plats = kwargs.get("platforms") or list(PLATFORMS.keys())
        else:
            one = kwargs.get("platform") or kwargs.get("platforms")
            plats = one if isinstance(one, list) else [one]
        if not plats:
            return {"success": False, "error": "未指定 platform/platforms"}
        results = [self._adapt_one(str(x), title, body, tags) for x in plats]
        ok = [r for r in results if r.get("success")]
        out = {
            "success": bool(ok),
            "source": {"title": title, "body_len": len(body), "tags": tags},
            "adapted": results,
            "count": len(ok),
        }
        # 直接产出 content_distributor 可消费的骨架
        cd_platforms = []
        for r in ok:
            cd_platforms.append({
                "name": r["platform_label"],
                "adapted": {"title": r["title"], "body": r["body"], "tags": r["tags"]},
                "publish_url": "",   # 用户按实际平台填写
                "session": f"oa_{r['platform']}",
                "instruction": f"按{r['style']}发布；结构建议：{r['structure']}",
            })
        out["content_distributor_platforms"] = cd_platforms
        if kwargs.get("save", True):
            out["saved"] = self._save(out)
        return out

    def _save(self, data: dict) -> str:
        try:
            self.save_dir.mkdir(parents=True, exist_ok=True)
            ts = datetime.now().strftime("%Y%m%d_%H%M%S")
            path = self.save_dir / f"adapted_{ts}.json"
            path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
            return str(path)
        except Exception as e:
            return f"[save failed] {e}"

    def execute(self, page, **kwargs) -> dict:
        action = (kwargs.get("action") or "platforms").strip()
        try:
            if action == "platforms":
                return self._platforms(**kwargs)
            if action == "adapt":
                return self._adapt(kwargs, many=False)
            if action == "adapt_all":
                return self._adapt(kwargs, many=True)
            return {"success": False, "error": f"未知 action: {action}"}
        except Exception as e:
            logger.exception("content_adapter 执行失败")
            return {"success": False, "error": f"{type(e).__name__}: {e}"}
