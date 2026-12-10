"""
工作流工具 - 用户与 Agent 之间的标准工作协议
============================================
把"用户随口一句话"升级为"标准工作单"：

  create  ：用 LLM 把自然语言任务解析为六要素工作单（目标/输入/步骤/逻辑/验收/汇报）
  show    ：展示工作单文本（供用户确认）
  run     ：按工作单执行（每一步调用工具，检查依赖/条件/验收）
  save    ：保存为模板（个人自动化流程库）
  list    ：列出已保存模板
  load    ：加载模板

这是"用户↔Agent 沟通协议"的落地点：用户用自然语言描述工作，
Agent 先给出结构化理解，确认后按单执行，结果可预期、可回溯、可复用。
"""

import os
import sys
import json
import time
from typing import Dict, List, Optional

BASE_DIR = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(
    os.path.abspath(__file__)))))
if BASE_DIR not in sys.path:
    sys.path.insert(0, BASE_DIR)

from sdk.plugin_base import ToolPlugin  # noqa: E402
from core.workflow import (  # noqa: E402
    new_blueprint, validate, to_prompt_text,
    save_template, load_template, list_templates,
)

try:
    from loguru import logger
except ImportError:
    import logging

    logging.basicConfig(level=logging.INFO)
    logger = logging.getLogger("openofficeagent")

#: 工作单解析提示词（教 LLM 把自然语言转成六要素）
PARSE_PROMPT = """你是一位流程工程师，把用户的自然语言工作描述解析为标准工作单 JSON。
只输出 JSON，不要其他文字。工作单结构：

{
  "title": "简短标题",
  "objective": "一句话目标（做什么）",
  "inputs": [{"type": "web|file|clipboard|text", "name": "资源名", "desc": "说明"}],
  "steps": [
    {"id": "s1", "action": "工具名", "params": {"参数": "值"},
     "depends_on": [], "if": "可选条件，如 'A页出现生成完成'" }
  ],
  "acceptance": {"done_when": "完成标准（什么算完成）", "deliverables": ["产物"]},
  "report": {"format": "summary|detail|file", "include": ["result"], "file_path": ""}
}

要求：
1. steps 的动作必须是可用工具名（navigate/fill/click/read/content/search/watch/tabs/file_system/clipboard_tool/pdf_tool/excel_tool/doc_tool/download_tool 等）
2. 跨网页搬运场景必须用 watch（等待内容）和 tabs（切换标签），并正确标注 depends_on 依赖
3. 每个步骤给出明确 params；涉及等待的步骤在 if 或 params 里写等待条件
4. acceptance.done_when 必须具体可检查
5. 不要编造用户没提到的资源；不确定的输入留空由用户补充
"""


class WorkflowTool(ToolPlugin):
    """标准工作流协议工具"""

    def __init__(self):
        self.config: dict = {}
        self._llm = None            # 由 main.py 注入
        self._plugin_manager = None  # 由 main.py 注入
        self._agent_engine = None   # 由 main.py 注入
        self._current: Optional[Dict] = None  # 当前工作单

    def get_name(self) -> str:
        return "workflow_tool"

    def get_version(self) -> str:
        return "1.0.0"

    def get_description(self) -> str:
        return """
标准工作流工具：把用户的任务转成"标准工作单"（目标/输入/步骤/逻辑/验收/汇报），确认后按单执行。
- create: 从自然语言描述解析工作单（参数: description 必填）。解析后先展示给用户确认（确认/修改）。
- show: 展示当前工作单（供确认）
- run: 按工作单执行（执行前会展示工作单；confirm=true 且用户已确认则直接执行）
- save: 保存为模板（name 可选）
- list: 列出已保存模板
- load: 加载模板（name 必填）
- validate: 校验当前工作单完整性
适合场景：复杂多步任务、跨网页搬运、需要用户确认流程的任务。
"""

    def get_parameters_schema(self) -> dict:
        return {
            "type": "object",
            "properties": {
                "action": {"type": "string", "description": "create/show/run/save/list/load/validate",
                           "enum": ["create", "show", "run", "save", "list", "load", "validate"]},
                "description": {"type": "string", "description": "自然语言任务描述（create 用）"},
                "confirm": {"type": "boolean", "description": "run 时是否已获用户确认（默认 false）"},
                "name": {"type": "string", "description": "模板名（save/load 用）"},
                "confirm_text": {"type": "string", "description": "用户修改后的工作单 JSON（可选）"},
            },
            "required": ["action"],
        }

    # ---------- LLM 解析 ----------

    def _parse(self, description: str) -> Dict:
        # 🔴 2026-12-10 架构整改：self._llm 全代码库无任何注入点，
        # 这条 LLM 路径从未真正跑通过。统一回落到 core.llm_key_path 的
        # 服务端 Key 通道；若宿主显式注入了已挂网关的 adapter 则优先复用。
        llm = self._llm
        if llm is None:
            from core.llm_key_path import gateway_chat
            llm = gateway_chat(feature="workflow_parse")
        reply = llm.chat([
            {"role": "system", "content": PARSE_PROMPT},
            {"role": "user", "content": f"用户的工作描述：{description}\n请解析为标准工作单 JSON。"},
        ]) or ""
        data = self._extract_json(reply)
        bp = new_blueprint(**{k: v for k, v in data.items()
                              if k in ("title", "objective", "inputs", "steps",
                                       "acceptance", "report")})
        bp["title"] = data.get("title") or description[:40]
        bp["objective"] = data.get("objective") or description
        return bp

    @staticmethod
    def _extract_json(reply: str) -> Dict:
        import re

        reply = reply.strip()
        m = re.search(r"```(?:json)?\s*(\{.*\})\s*```", reply, re.DOTALL)
        if m:
            reply = m.group(1)
        else:
            s, e = reply.find("{"), reply.rfind("}")
            if s >= 0 and e > s:
                reply = reply[s:e + 1]
        return json.loads(reply)

    # ---------- 执行 ----------

    def _exec_step(self, page, step: Dict) -> Dict:
        """执行单步：调用对应工具"""
        action = step.get("action", "")
        params = step.get("params", {}) or {}
        engine = self._agent_engine
        # 优先用 Agent 引擎的工具表（复用其工具注册）
        if engine is not None and hasattr(engine, "tools") and action in engine.tools:
            tool = engine.tools[action]
            return tool.execute(page, **params)
        # 兜底：从插件管理器取工具
        if self._plugin_manager is not None:
            tool = self._plugin_manager.get_plugin(action + "_tool") or \
                   self._plugin_manager.get_plugin(action)
            if tool is not None and hasattr(tool, "execute"):
                return tool.execute(page, **params)
        return {"success": False, "error": f"工具不可用: {action}"}

    def run_blueprint(self, page, blueprint: Dict, confirm: bool = True) -> Dict:
        """按工作单执行（核心）"""
        problems = validate(blueprint)
        if problems:
            return {"success": False, "error": "工作单不完整: " + "; ".join(problems[:3]),
                    "blueprint": blueprint}

        blueprint["status"] = "running"
        results = {}
        done_steps = set()
        logic = blueprint.get("logic", {})
        retries = int(logic.get("retries", 2))
        on_error = logic.get("on_error", "ask")

        for step in blueprint["steps"]:
            sid = step.get("id", "")
            # 依赖检查
            deps = step.get("depends_on", [])
            if any(d not in done_steps for d in deps):
                results[sid] = {"success": False, "error": f"前置步骤未完成: {deps}"}
                if on_error == "abort":
                    blueprint["status"] = "failed"
                    break
                continue
            # 条件检查（if 条件 → 用 watch 工具真正等待条件满足，而非跳过）
            if step.get("if"):
                cond = step["if"]
                watch_tool = None
                engine = self._agent_engine
                if engine is not None and hasattr(engine, "tools"):
                    watch_tool = engine.tools.get("watch")
                if watch_tool is None and self._plugin_manager is not None:
                    watch_tool = self._plugin_manager.get_plugin("watch_tool")
                if watch_tool is not None:
                    wr = watch_tool.execute(page, action="wait_text", text=cond,
                                            timeout=int(logic.get("step_timeout", 120)))
                    if wr.get("success"):
                        results[sid] = {"success": True,
                                        "message": f"条件已满足: {cond}",
                                        "waited": True}
                        done_steps.add(sid)
                        continue
                    results[sid] = {"success": False, "error": f"等待条件超时: {cond}"}
                else:
                    results[sid] = {"success": False,
                                    "error": f"条件等待: {cond}（无 watch 工具，需用户确认是否已满足）"}
                if on_error == "abort":
                    blueprint["status"] = "failed"
                    break
                continue

            # 执行（带重试）
            last = {"success": False, "error": "未执行"}
            for attempt in range(retries + 1):
                last = self._exec_step(page, step)
                if last.get("success"):
                    break
                if attempt < retries:
                    time.sleep(1)
            results[sid] = {**last, "attempts": attempt + 1}
            if last.get("success"):
                done_steps.add(sid)
            elif on_error == "abort":
                blueprint["status"] = "failed"
                break

        blueprint["results"] = results
        all_ok = all(r.get("success") for r in results.values())
        blueprint["status"] = "done" if all_ok else "failed"

        # 验收检查
        acc = blueprint.get("acceptance", {})
        done_when = acc.get("done_when", "")
        deliverables = acc.get("deliverables", [])
        return {
            "success": all_ok,
            "message": f"工作单执行{'完成' if all_ok else '有失败步骤'}：{len(done_steps)}/{len(blueprint['steps'])} 步成功",
            "status": blueprint["status"],
            "acceptance": {"done_when": done_when, "deliverables": deliverables,
                           "met": all_ok},
            "results": {k: {"success": v.get("success"),
                            "message": v.get("message", v.get("error", ""))}
                        for k, v in results.items()},
        }

    # ---------- 主执行 ----------

    def execute(self, page, **kwargs) -> dict:
        action = (kwargs.get("action") or "").strip().lower()

        if action == "create":
            desc = (kwargs.get("description") or "").strip()
            if not desc:
                return {"success": False, "error": "缺少 description（任务描述）"}
            try:
                bp = self._parse(desc)
                problems = validate(bp)
                self._current = bp
                return {"success": True, "blueprint": bp,
                        "message": "工作单已解析，请确认：" if not problems else
                                   f"工作单已解析（有警告: {'; '.join(problems[:3])}），请确认：",
                        "text": to_prompt_text(bp),
                        "needs_confirm": True}
            except Exception as e:
                return {"success": False, "error": f"解析失败: {str(e)[:150]}"}

        if action == "show":
            if self._current is None:
                return {"success": False, "error": "当前无工作单（先 create）"}
            return {"success": True, "text": to_prompt_text(self._current),
                    "blueprint": self._current}

        if action == "validate":
            if self._current is None:
                return {"success": False, "error": "当前无工作单"}
            problems = validate(self._current)
            return {"success": not problems, "problems": problems,
                    "message": "工作单完整" if not problems else f"问题: {'; '.join(problems)}"}

        if action == "run":
            if self._current is None:
                return {"success": False, "error": "当前无工作单（先 create 或 load）"}
            confirm = bool(kwargs.get("confirm", False))
            if not confirm:
                return {"success": False, "needs_confirm": True,
                        "message": "请先确认工作单（confirm=true）",
                        "text": to_prompt_text(self._current)}
            return self.run_blueprint(page, self._current)

        if action == "save":
            if self._current is None:
                return {"success": False, "error": "当前无工作单"}
            name = (kwargs.get("name") or "").strip() or None
            try:
                path = save_template(self._current, name)
                return {"success": True, "path": path,
                        "message": f"工作单已保存为模板: {os.path.basename(path)}"}
            except Exception as e:
                return {"success": False, "error": f"保存失败: {str(e)[:120]}"}

        if action == "list":
            try:
                items = list_templates()
                return {"success": True, "templates": items, "count": len(items),
                        "message": f"共 {len(items)} 个模板"}
            except Exception as e:
                return {"success": False, "error": f"列出失败: {str(e)[:120]}"}

        if action == "load":
            name = (kwargs.get("name") or "").strip()
            if not name:
                return {"success": False, "error": "缺少 name（模板名）"}
            bp = load_template(name)
            if bp is None:
                return {"success": False, "error": f"模板不存在: {name}"}
            self._current = bp
            return {"success": True, "blueprint": bp,
                    "message": f"已加载模板「{bp.get('title','')}」，请确认：",
                    "text": to_prompt_text(bp), "needs_confirm": True}

        return {"success": False, "error": f"未知操作: {action}（应为 create/show/run/save/list/load/validate）"}

    def on_load(self):
        logger.info("标准工作流工具已加载（用户↔Agent 工作协议）")
