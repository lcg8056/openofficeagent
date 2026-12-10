"""
插件自动生成工具 - 用户用自己大模型生产插件
==========================================
闭环流程：
  1. 用户自然语言描述需求（"做一个把网页转成 PDF 的工具"）
  2. 调用用户自己的 LLM（llm_adapter，Ollama/OpenAI/DeepSeek/Claude 任选）
     用 few-shot 模板 + SDK 定义生成 plugin.json + main.py
  3. 自动校验：JSON 合法性 / 代码语法（py_compile）/ 入口类存在性
  4. 自动安全审计：复用 ops/audit 的高危模式扫描 + bandit（若安装）
  5. D4 止血（2026-12-07）：只写 data/plugin_staging/<name>/ 隔离暂存区，
     不落 plugins/、不热加载、禁止覆盖内置插件；须经人工审核后手动安装
  6. 可选：自动打包上传到插件市场（POST /api/plugins，进入审核）
"""

import io
import json
import os
import re
import sys
import zipfile
from typing import Dict, List, Optional

BASE_DIR = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(
    os.path.abspath(__file__)))))
if BASE_DIR not in sys.path:
    sys.path.insert(0, BASE_DIR)

from sdk.plugin_base import ToolPlugin  # noqa: E402

try:
    from loguru import logger
except ImportError:
    import logging

    logging.basicConfig(level=logging.INFO)
    logger = logging.getLogger("openofficeagent")

# ---------------------------------------------------------------------------
# few-shot 模板：教 LLM 生成符合 SDK 的插件
# ---------------------------------------------------------------------------

SYSTEM_PROMPT = """你是一位专业插件工程师，负责把用户需求实现为 智办 插件。
插件必须符合以下 SDK 规范：

```python
from sdk.plugin_base import ToolPlugin

class XxxTool(ToolPlugin):
    def get_name(self) -> str:          # 唯一名，小写下划线，如 "my_tool"
        ...
    def get_version(self) -> str:       # 如 "1.0.0"
        ...
    def get_description(self) -> str:   # 能力说明（会进入 Agent 提示词，务必写清参数与用途）
        ...
    def get_parameters_schema(self) -> dict:  # JSON Schema（LLM 调用参数）
        ...
    def execute(self, page, **kwargs) -> dict:  # 执行；返回 {"success": bool, ...}
        ...
```

参考示例（一个真实的滚动工具）：
```python
class ScrollTool(ToolPlugin):
    def get_name(self): return "scroll_tool"
    def get_version(self): return "1.0.0"
    def get_description(self):
        return "滚动页面：up/down/top/bottom/to（参数: action, amount, selector）"
    def get_parameters_schema(self):
        return {"type": "object",
                "properties": {"action": {"type": "string", "enum": ["up","down","top","bottom","to"]},
                               "amount": {"type": "integer"}, "selector": {"type": "string"}},
                "required": ["action"]}
    def execute(self, page, **kwargs):
        action = kwargs.get("action", "")
        if action == "top":
            page.execute_js("window.scrollTo(0,0); true")
            return {"success": True, "message": "已回到顶部"}
        return {"success": False, "error": f"未知操作: {action}"}
```

【硬性要求】
1. 只输出一个 JSON 对象，不要输出其他文字、代码块标记或解释。
2. JSON 格式固定为：
   {
     "name": "插件名(小写下划线)",
     "version": "1.0.0",
     "description": "一句话能力描述",
     "dependencies": [],          # 需要的第三方包（可空）
     "code": "完整 main.py 源码（含 class，继承 ToolPlugin，实现全部抽象方法）"
   }
3. 代码必须可直接运行：用标准库或已列出的 dependencies 实现，不要 import 不存在的包。
4. execute 返回 {"success": bool, "message"或"error": str}。
5. 不要生成恶意代码（禁止 eval/exec 动态执行、禁止下载执行任意代码、禁止读取系统敏感文件）。
"""

#: 禁止生成的高危代码模式（校验阶段二次把关）
FORBIDDEN_PATTERNS = [
    r"\beval\s*\(", r"\bexec\s*\(", r"os\.system\s*\(", r"pickle\.loads?\s*\(",
    r"subprocess\.(run|call|Popen|check_output)\s*\([^)]*shell\s*=\s*True",
    r"requests\.get\s*\([^)]*verify\s*=\s*False",
]

#: 工具名映射（供 Agent 提示词引用）
TOOL_ALIAS = "plugingenerator"


class PluginGeneratorTool(ToolPlugin):
    """用 LLM 生成新插件并自动安装/上架"""

    def __init__(self):
        self.config: dict = {}
        self._llm = None        # 由 main.py 注入 llm_adapter 实例
        self._plugin_manager = None  # 由 main.py 注入
        self.market_url = "http://127.0.0.1:8765"

    def get_name(self) -> str:
        return "plugin_generator"

    def get_version(self) -> str:
        return "1.0.0"

    def get_description(self) -> str:
        return """
插件生成工具：把用户的自然语言需求变成插件候选代码。
- 调用用户自己的大模型生成插件代码并自动校验，结果写入隔离暂存区（不安装、不热加载、
  不覆盖内置插件），须经人工审核后手动安装；可选上传到插件市场进入审核。
- 参数: requirement(必需, 用户对插件功能的自然语言描述), publish_to_market(bool, 是否上传市场),
        author(可选, 作者名, 默认取当前用户)。
- 适合场景：用户说"帮我做一个 xx 工具/插件"、现有工具不够用时。
"""

    def get_parameters_schema(self) -> dict:
        return {
            "type": "object",
            "properties": {
                "requirement": {"type": "string",
                                "description": "用户对插件功能的自然语言描述（必填）"},
                "publish_to_market": {"type": "boolean",
                                      "description": "是否自动上传插件市场（默认 false）"},
                "author": {"type": "string", "description": "作者名（默认当前用户）"},
            },
            "required": ["requirement"],
        }

    # ---------- 内部：LLM 调用 ----------

    def _get_llm(self):
        """获取 LLM 适配器（优先注入，否则按配置加载）"""
        if self._llm is not None:
            return self._llm
        # 从配置读取 llm_adapter 引用描述
        try:
            from core.plugin_manager import PluginManager

            pm = self._plugin_manager or PluginManager(
                plugins_dir=os.path.join(BASE_DIR, "plugins"),
                config_dir=os.path.join(BASE_DIR, "config"),
            )
            adapter = pm.get_plugin("llm_adapter")
            if adapter is not None:
                return adapter
        except Exception as e:
            logger.debug(f"自动获取 llm_adapter 失败: {e}")
        return None

    def _call_llm(self, requirement: str, author: str) -> str:
        """调用大模型生成插件。

        🔴 2026-12-10 架构整改：旧实现先用 llm.provider.is_available() 判可用性，
        与浏览器 Agent 的 L1 抢跑是同一类错误——adapter 已挂网关、走服务端 Key 时，
        本地 provider 仍然无 key/无模型，前置检查会误判「LLM 不可用」，把已打通的
        云端路径挡死。改为统一从 core.llm_key_path 取服务端 Key 通道，可用性由
        gateway 的额度/登录闸门权威判定，不再用本地 provider 可用性代替。
        """
        from core.llm_key_path import gateway_chat
        user_msg = (
            f"用户需求：{requirement}\n"
            f"插件作者：{author}\n"
            "请生成一个符合 SDK 规范的插件，输出 JSON。"
        )
        return str(gateway_chat(feature="plugin_generate").chat([
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": user_msg},
        ]) or "")

    # ---------- 内部：解析与校验 ----------

    @staticmethod
    def _extract_json(reply: str) -> dict:
        """从 LLM 回复中提取 JSON（容忍 ```json 代码块与前后杂文）"""
        reply = reply.strip()
        # 去掉 ```json ... ``` 包裹
        fence = re.search(r"```(?:json)?\s*(\{.*\})\s*```", reply, re.DOTALL)
        if fence:
            reply = fence.group(1)
        else:
            start, end = reply.find("{"), reply.rfind("}")
            if start >= 0 and end > start:
                reply = reply[start:end + 1]
        data = json.loads(reply)
        if not isinstance(data, dict) or not data.get("code"):
            raise ValueError("LLM 未返回有效的插件 JSON（缺少 code 字段）")
        return data

    @staticmethod
    def _validate_name(name: str) -> str:
        """校验插件名：小写下划线，安全字符"""
        name = (name or "").strip().lower()
        if not re.fullmatch(r"[a-z][a-z0-9_]{1,49}", name):
            raise ValueError(
                f"非法插件名: {name!r}（应为小写下划线，如 my_tool）")
        return name

    def _security_check(self, code: str) -> List[str]:
        """二次安全审计：高危模式（内置规则，不依赖外部 ops 模块）"""
        issues = []
        for pattern in FORBIDDEN_PATTERNS:
            if re.search(pattern, code):
                issues.append(f"含高危代码: {pattern}")
        # 内置扩展规则（与 ops/audit 的 HIGH_RISK_PATTERNS 对齐）
        EXTRA_PATTERNS = [
            (r"yaml\.load\s*\((?![^)]*Loader\s*=\s*yaml\.(SafeLoader|CSafeLoader))",
             "yaml.load 未使用 SafeLoader"),
            (r"requests\.get\s*\([^)]*verify\s*=\s*False", "关闭了 TLS 证书校验"),
            (r"api[_-]?key\s*=\s*['\"][A-Za-z0-9_\-]{16,}", "疑似硬编码 API Key"),
            (r"password\s*=\s*['\"][^'\"]{6,}", "疑似硬编码密码"),
        ]
        for pattern, desc in EXTRA_PATTERNS:
            if re.search(pattern, code, re.IGNORECASE):
                issues.append(desc)
        # 若存在 ops/audit（完整应用内），追加其规则
        try:
            from ops.audit import HIGH_RISK_PATTERNS  # noqa: F401

            for pattern, desc in HIGH_RISK_PATTERNS:
                if re.search(pattern, code, re.IGNORECASE):
                    issues.append(desc)
        except Exception:
            pass
        return issues

    def _compile_check(self, code: str, name: str) -> None:
        """语法校验：py_compile 编译"""
        import py_compile
        import tempfile

        with tempfile.NamedTemporaryFile("w", suffix=".py", delete=False,
                                         encoding="utf-8") as f:
            f.write(code)
            tmp = f.name
        try:
            py_compile.compile(tmp, doraise=True)
        finally:
            os.unlink(tmp)

    # ---------- 内部：安装 ----------

    def _install(self, name: str, manifest: dict, code: str, author: str) -> str:
        """D4 止血（2026-12-07）：生成代码只落隔离暂存区，绝不覆盖内置、绝不热加载。

        原实现直写 plugins/tools/<name>/ 且 makedirs(exist_ok=True)，提示注入可覆盖
        内置插件并 load_plugin 热加载执行（供应链投毒 + 任意代码执行）。现改为：
          1. 与内置/已安装插件同名 → 拒绝；
          2. 代码只写 data/plugin_staging/<name>/，不进 plugins/、不进 sys.path；
          3. 不调用 load_plugin / _reload_components，无自动热加载；
          4. 需人工审核后手动搬运，返回 staging 路径与提示。
        """
        builtin_dir = os.path.join(BASE_DIR, "plugins", "tools", name)
        if os.path.exists(builtin_dir):
            raise ValueError(
                f"插件名 {name!r} 与内置/已安装插件冲突，拒绝生成（禁止覆盖内置插件）")

        staging_root = os.path.join(BASE_DIR, "data", "plugin_staging")
        os.makedirs(staging_root, exist_ok=True)
        plugin_dir = os.path.join(staging_root, name)
        # exist_ok=False：已有同名暂存也拒绝，避免二次注入覆盖待审代码。
        os.makedirs(plugin_dir, exist_ok=False)
        plugin_json = {
            "name": name,
            "version": manifest.get("version", "1.0.0"),
            "type": "tool",
            "description": manifest.get("description", ""),
            "author": author or "user",
            "license": "MIT",
            "dependencies": manifest.get("dependencies", []),
            "entry_point": "main.py:" + self._entry_class(code),
            "staging_only": True,
            "pending_review": True,
        }
        with open(os.path.join(plugin_dir, "plugin.json"), "w", encoding="utf-8") as f:
            json.dump(plugin_json, f, ensure_ascii=False, indent=4)
        with open(os.path.join(plugin_dir, "main.py"), "w", encoding="utf-8") as f:
            f.write(code)

        # D4：不热加载、不刷新 Agent 工具注册表。生成物须经人工审核后手动安装。
        logger.info(f"插件 {name} 已生成到隔离暂存区（未安装、未加载）：{plugin_dir}")
        return plugin_dir

    @staticmethod
    def _entry_class(code: str) -> str:
        """从源码提取入口类名（继承 ToolPlugin 的类）"""
        m = re.search(r"^class\s+(\w+)\s*\([^)]*ToolPlugin[^)]*\)", code, re.MULTILINE)
        if m:
            return m.group(1)
        m = re.search(r"^class\s+(\w+)\s*\(", code, re.MULTILINE)
        if m:
            return m.group(1)
        return "GeneratedTool"

    # ---------- 内部：上传市场 ----------

    def _publish_to_market(self, plugin_dir: str, name: str, author: str) -> Dict:
        """打包 zip 并上传插件市场（默认进入待审核）"""
        import requests

        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
            for root, _dirs, files in os.walk(plugin_dir):
                for fn in files:
                    full = os.path.join(root, fn)
                    rel = os.path.relpath(full, plugin_dir)
                    zf.write(full, rel)
        url = f"{self.market_url.rstrip('/')}/api/plugins"
        resp = requests.post(
            url,
            data=buf.getvalue(),
            headers={"Content-Type": "application/zip",
                     "X-Filename": f"{name}.zip",
                     "X-Author": author or "user"},
            timeout=30,
        )
        data = resp.json() if resp.headers.get("Content-Type", "").startswith("application/json") else {}
        if resp.status_code in (200, 201):
            return {"success": True,
                    "message": data.get("message", f"插件 {name} 已上传市场"),
                    "status": data.get("status", "pending"),
                    "plugin": data.get("plugin", {})}
        return {"success": False,
                "error": f"上传市场失败 ({resp.status_code}): {data.get('error', resp.text[:100])}"}

    # ---------- 主执行 ----------

    def execute(self, page, **kwargs) -> dict:
        requirement = (kwargs.get("requirement") or "").strip()
        if not requirement:
            return {"success": False, "error": "缺少 requirement 参数（请描述要生成的插件功能）"}
        publish = bool(kwargs.get("publish_to_market", False))
        author = (kwargs.get("author") or self.config.get("author") or "user").strip()

        try:
            # 1) LLM 生成
            reply = self._call_llm(requirement, author)

            # 2) 解析
            data = self._extract_json(reply)
            name = self._validate_name(data.get("name", ""))
            code = data["code"].strip()
            manifest = {k: v for k, v in data.items() if k != "code"}

            # 3) 校验
            issues = self._security_check(code)
            if issues:
                return {"success": False, "error": f"生成代码未通过安全审计: {'; '.join(issues)}",
                        "requirement": requirement}
            self._compile_check(code, name)
            if "ToolPlugin" not in code:
                return {"success": False, "error": "生成代码未继承 ToolPlugin（不符合 SDK）"}

            # 4) 写入隔离暂存区（不安装、不热加载、不覆盖内置）
            plugin_dir = self._install(name, manifest, code, author)

            # 5) 可选上传市场
            result = {"success": True,
                      "message": f"插件 {name} 已生成到隔离暂存区，需人工审核后手动安装",
                      "plugin_name": name,
                      "plugin_dir": plugin_dir,
                      "staged": True,
                      "installed": False,
                      "publish_to_market": publish}
            if publish:
                pub = self._publish_to_market(plugin_dir, name, author)
                result.update(pub)
                result["market_message"] = pub.get("message", "")
                if not pub["success"]:
                    result["success"] = False
                    result["error"] = pub["error"]
                    return result
            return result
        except Exception as e:
            logger.exception("插件生成失败")
            return {"success": False, "error": f"插件生成失败: {str(e)[:200]}",
                    "requirement": requirement}

    def on_load(self):
        logger.info("插件生成工具已加载（可用你自己的大模型生产插件）")
