# -*- coding: utf-8 -*-
"""话术兜底与工作流模板库插件（借鉴竞品结构，零核心/UI 改动）。

来源
----
竞品「无界科技」的 AI 话术 prompt 结构（静态取证）：
  "依据问题搜索知识库给出答案，无答案时话术回归。
   不要回复不太明确、不太理解、有点不懂这样的模糊词。"

本插件借鉴的是**结构**，不是它的协议登录/群控/接口能力：
  1. fallback_prompt：产出一段可注入的 system prompt 结构（知识库优先 +
     无答案回归话术 + 禁模糊词），供现有 LLM / 智聊按需引用；
  2. draft_reply：按结构生成**草案**，只返回文本，不调用任何发送通道；
  3. save/load/list：把可复用的真人式流程固化为工作单模板，复用
     `core.workflow` 的 save_template/load_template/list_templates。

🔴 硬边界（与宪法保持一致）：
- 本插件不发包、不发送、不写消息、不碰 board_executor；
- 草案一律标注"需人工确认"，对外发送仍走既有 im_risk_policy /
  agent_delivery_gate 四查与确认卡；
- 不生成批量群发话术、不做风控对抗话术。
"""
from __future__ import annotations

import os
from typing import Any

from sdk.plugin_base import ToolPlugin

from core.workflow import (  # 复用既有真源，不另造模板机制
    list_templates, load_template, save_template,
)

try:
    from loguru import logger
except ImportError:
    import logging

    logging.basicConfig(level=logging.INFO)
    logger = logging.getLogger("openofficeagent")


# 无答案时的兜底话术（用户可在 config 中覆盖）
DEFAULT_FALLBACK = "这个问题我需要核实一下，稍后给你准确答复。"

# 竞品同款模糊词禁区：命中即视为无效回复
VAGUE_WORDS = ("不太明确", "不太理解", "有点不懂", "不知道", "不清楚", "大概", "可能吧")

PROMPT_TEMPLATE = """## 角色
你扮演客户服务助手，依据知识库回答用户问题，字数不超过{max_chars}字。

## 语言能力
委婉表达、理解幽默语气；不使用模糊词。

## 技能
1. 接收问题后，先查看之前对话，确定用户提及的产品/事项方向。
2. 搜索知识库；有答案则精准回复，不臆测。
3. 知识库无答案时，使用兜底话术：{fallback}
4. 禁止回复：{vague_words} 等模糊表达。

## 红线
不代用户做决定、不承诺价格/交付/法律意思表示；
本输出为草案，必须经人工确认后方可对外发送。"""


class ReplyFallbackTemplate(ToolPlugin):
    """话术兜底 + 工作单模板库（纯草案与模板，不发送）。"""

    def __init__(self) -> None:
        self.config: dict = {}
        self.template_dir: str = os.path.expanduser("~/OOAWorkspace/reply_templates")
        self.max_chars: int = 30
        self.fallback: str = DEFAULT_FALLBACK

    def get_name(self) -> str:
        return "reply_fallback_template"

    def get_version(self) -> str:
        return "1.0.0"

    def get_description(self) -> str:
        return (
            "生成知识库优先、无答案回归话术、禁模糊词的回复草案（仅草案，不发送）；"
            "并支持保存/加载真人式工作流模板。动作：fallback_prompt / draft_reply / "
            "save / load / list。"
        )

    def get_parameters_schema(self) -> dict:
        return {
            "type": "object",
            "properties": {
                "action": {
                    "type": "string",
                    "enum": ["fallback_prompt", "draft_reply", "save", "load", "list"],
                },
                "question": {"type": "string", "description": "用户问题，draft_reply 用"},
                "knowledge": {"type": "string", "description": "知识库命中内容，draft_reply 用"},
                "blueprint": {"type": "object", "description": "工作单，save 用"},
                "name": {"type": "string", "description": "模板名，save/load 用"},
            },
            "required": ["action"],
        }

    def configure(self, config: dict) -> None:
        super().configure(config)
        self.template_dir = os.path.expanduser(
            str(self.config.get("template_dir", "~/OOAWorkspace/reply_templates"))
        )
        self.max_chars = int(self.config.get("max_chars", 30) or 30)
        self.fallback = str(self.config.get("fallback", DEFAULT_FALLBACK))
        os.makedirs(self.template_dir, exist_ok=True)

    def _prompt(self) -> str:
        return PROMPT_TEMPLATE.format(
            max_chars=self.max_chars,
            fallback=self.fallback,
            vague_words="、".join(VAGUE_WORDS),
        )

    def _draft(self, question: str, knowledge: str) -> str:
        """按结构拼草案。无外部 LLM 依赖，保证离线可用。"""
        q = str(question or "").strip()
        k = str(knowledge or "").strip()
        if k:
            body = k[: self.max_chars]
        else:
            body = self.fallback
        # 兜底自检：命中模糊词则改用兜底话术
        if any(w in body for w in VAGUE_WORDS):
            body = self.fallback
        return f"[草案·需人工确认] {body}"

    def execute(self, page: Any = None, **kwargs: Any) -> dict:
        action = str(kwargs.get("action") or "").strip()
        try:
            if action == "fallback_prompt":
                return {
                    "success": True,
                    "action": action,
                    "prompt": self._prompt(),
                    "note": "仅 prompt 结构；不自动发送，须经人工确认",
                }
            if action == "draft_reply":
                draft = self._draft(kwargs.get("question"), kwargs.get("knowledge"))
                return {
                    "success": True,
                    "action": action,
                    "draft": draft,
                    "needs_confirm": True,
                    "note": "草案不对外发送；发送须走 im_risk_policy + delivery_gate 四查",
                }
            if action == "save":
                blueprint = kwargs.get("blueprint")
                name = str(kwargs.get("name") or "").strip()
                if not isinstance(blueprint, dict) or not name:
                    return {"success": False, "message": "save 需要 blueprint 与 name"}
                path = save_template(blueprint, name, base_dir=self.template_dir)
                return {"success": True, "action": action, "path": path}
            if action == "load":
                name = str(kwargs.get("name") or "").strip()
                if not name:
                    return {"success": False, "message": "load 需要 name"}
                data = load_template(name, base_dir=self.template_dir)
                if data is None:
                    return {"success": False, "message": "模板不存在: " + name}
                return {"success": True, "action": action, "blueprint": data}
            if action == "list":
                return {
                    "success": True,
                    "action": action,
                    "templates": list_templates(base_dir=self.template_dir),
                }
            return {"success": False, "message": "未知 action: " + action}
        except Exception as exc:  # noqa: BLE001 - 插件边界，如实报错
            logger.exception("reply_fallback_template 执行失败")
            return {"success": False, "message": str(exc)}
