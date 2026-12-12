"""
浏览器自动化工具箱（BrowserKit）
================================
把用户真实 Web 需求收敛成一个插件、多个 action，避免"每个动作一个空壳插件"。

覆盖场景：
  inspect        网页识别（可交互元素 + 语义角色 + 坐标）
  click          点击（支持文字/role/CSS，自动滚动）
  fill           智能填表（按 label/placeholder/name 自动匹配）
  form_fill      批量填表（一次填完整个表单）
  select         下拉框选择
  check          复选框 / 单选框
  screenshot     网页截图（整页/元素）
  wait           等待条件（元素出现/文字出现/URL 变化）
  login          用户登录（填账号密码 + 提交 + 保存登录态）
  iframe         在 iframe 内操作
  dialog         处理 alert/confirm/prompt
  table          抓取表格为 JSON
  scroll         滚动（到底/到元素/无限加载）
  extract        按 CSS 批量抽取文本/属性
  upload         文件上传（Playwright 真上传；QWebEngine 提示手动选）
  ocr            图片文字识别（easyocr，ch_sim+en；直读本地图或截图当前页/元素）

设计：所有页面操作通过 _eval 统一走 JS，Playwright 与 QWebEngine 都兼容。
"""
from __future__ import annotations

import json
import os
import time
import uuid
import weakref
from pathlib import Path

from core import page_adapter, site_profiles

# OCR 引擎：全局单例 Reader（模型首次加载约 1 分钟，绝不每次动作重载）
_OCR_READER = None
_OCR_LANGS = None

# 网络响应缓存：page.on("response") 后台记录，让 network_wait 能等到"动作之前已发生"的响应。
# （Playwright expect_response 必须先注册再触发，但 Agent 流程是 click→network_wait，故需缓存兜底）
_NET_RESPONSES = {}
_NET_HOOKED = set()
_NET_SEQ = 0  # 全局单调序号：成功判据必须关联"本次点击之后"的响应，不能复用历史 200
# 上一次真实动作开始时的响应序号；network_wait 只能认这次动作之后的响应。
_LAST_ACTION_SEQ = 0

# P2：id(page) 在对象回收后会被新对象复用，导致网络响应缓存串页。
# 用弱引用表给页面发稳定 token；页面销毁后条目自动消失，新页面必得新 token。
_PAGE_KEYS = weakref.WeakKeyDictionary()


def _page_key(page):
    """返回页面稳定标识；绝不直接用 id(page) 当跨调用缓存键。"""
    try:
        key = _PAGE_KEYS.get(page)
        if key is None:
            key = uuid.uuid4().hex
            _PAGE_KEYS[page] = key
        return key
    except TypeError:
        # 少数对象不支持弱引用：在对象自身挂一次性 token。
        key = getattr(page, "_oaa_page_key", "")
        if not key:
            key = uuid.uuid4().hex
            try:
                setattr(page, "_oaa_page_key", key)
            except Exception:
                return repr(page)[:120]
        return key


def _safe_output_path(path: str, *, config=None) -> Path:
    """截图/导出路径白名单：只允许宿主配置目录或项目/用户截图目录。

    🔴 LLM 不能借 screenshot/export 在用户机器上任意建目录、覆盖文件。
    路径不存在时按文件名处理；绝对路径越界直接拒绝。
    """
    cfg = config if isinstance(config, dict) else {}
    root = Path(__file__).resolve().parents[3]
    bases = [root / "data" / "screenshots",
             Path.home() / ".openofficeagent" / "screenshots"]
    extra = str(cfg.get("save_dir") or cfg.get("screenshot_dir") or "")
    if extra:
        bases.insert(0, Path(extra))
    target = Path(str(path or "")).expanduser()
    if not target.is_absolute():
        target = bases[0] / target
    resolved = target.resolve()
    for base in bases:
        try:
            b = Path(base).resolve()
            if os.path.commonpath([str(b), str(resolved)]) == str(b):
                return resolved
        except Exception:
            continue
    raise ValueError("路径超出允许的截图/导出目录")


def _hook_responses(page):
    global _NET_SEQ
    pid = _page_key(page)
    if pid in _NET_HOOKED or not hasattr(page, "on"):
        return
    try:
        def _on_response(resp):
            global _NET_SEQ
            try:
                _NET_SEQ += 1
                _NET_RESPONSES.setdefault(pid, []).append(
                    {"url": resp.url, "status": resp.status, "seq": _NET_SEQ})
                buf = _NET_RESPONSES[pid]
                if len(buf) > 200:      # 防内存膨胀
                    del buf[:100]
            except Exception:
                pass
        page.on("response", _on_response)
        _NET_HOOKED.add(pid)
    except Exception:
        pass


def _get_ocr_reader(langs):
    """懒加载 easyocr.Reader，同语言复用单例。缺库返回 (None, 原因)。"""
    global _OCR_READER, _OCR_LANGS
    try:
        import easyocr  # noqa: F401
    except ImportError:
        return None, "easyocr 未安装（pip install easyocr）"
    key = tuple(langs)
    if _OCR_READER is not None and _OCR_LANGS == key:
        return _OCR_READER, None
    try:
        _OCR_READER = easyocr.Reader(list(langs), gpu=False, verbose=False)
        _OCR_LANGS = key
        return _OCR_READER, None
    except Exception as e:
        return None, f"easyocr 初始化失败: {str(e)[:200]}"

from sdk.plugin_base import ToolPlugin

try:
    from loguru import logger
except ImportError:
    import logging
    logging.basicConfig(level=logging.INFO)
    logger = logging.getLogger("openofficeagent")


def _s(v) -> str:
    return json.dumps(str(v), ensure_ascii=False)


class BrowserKitTool(ToolPlugin):
    def __init__(self, *args, **kwargs):
        # ToolPlugin.config 正常由 PluginManager.configure 注入；宿主（如
        # EngagementSkill）直接实例化做白名单自动提交时也必须可用，默认按
        # whitelist 走，绝不因为缺 config 把合法提交误判成失败。
        super().__init__(*args, **kwargs)
        if not hasattr(self, "config"):
            self.config = {}

    def get_name(self) -> str:
        return "browser_kit"

    def get_version(self) -> str:
        return "1.0.0"

    def get_description(self) -> str:
        return (
            "浏览器自动化工具箱。action 取值："
            "inspect(网页识别) / click(点击) / fill(智能填表) / form_fill(批量填表) / "
            "select(下拉框) / check(勾选) / screenshot(截图) / wait(等待条件) / "
            "login(登录) / iframe(框架内操作) / dialog(弹窗) / table(抓表格) / "
            "scroll(滚动) / extract(抽取) / upload(文件上传) / download(下载文件) / "
            "form_detect(识别表单字段) / form_plan(试映射不写入) / "
            "auto_submit(白名单站点全自动提交+回执校验) / "
            "human_type(逐字打字,像真人) / human_click(鼠标轨迹点击,像真人) / "
            "place_cards(逐条读当前页可见商家卡片的店名/电话/地址,用于高德等本地生活站) / "
            "video_cards(逐条读当前页可见作品卡片的标题/作者/互动数据,用于抖音等视频站)。"
            "填表优先用 form_fill 的 smart 模式传语义字段（如 data={\"姓名\":\"张三\"}），"
            "自动识别类型并回读校验；需要真人节奏时用 human_type/human_click（默认 UI 层操作，不用 API）。"
        )

    def get_parameters_schema(self) -> dict:
        return {
            "type": "object",
            "properties": {
                "action": {"type": "string", "enum": [
                    "inspect", "click", "fill", "form_fill", "form_detect", "form_plan", "auto_submit",
                    "human_type", "human_click",
                    "select", "check", "screenshot", "wait", "login", "iframe",
                    "dialog", "table", "scroll", "extract", "upload", "download",
                    "place_cards", "video_cards"]},
                "selector": {"type": "string", "description": "CSS 选择器"},
                "limit": {"type": "integer", "description": "place_cards / video_cards 最多读几条可见卡片（默认30）"},
                "text": {"type": "string", "description": "元素可见文字（点击/等待用）"},
                "value": {"type": "string", "description": "填入/选择的值"},
                "media_ready": {"type": "boolean", "description": "wait 时等待可见视频/音频就绪"},
            },
            "required": ["action"],
        }

    # ---------- 页面适配 ----------
    @staticmethod
    def _pump_events():
        """等待期间给 Qt 事件循环让路；无 Qt 时静默跳过。"""
        try:
            from PyQt6.QtWidgets import QApplication
            app = QApplication.instance()
            if app is not None:
                app.processEvents()
        except Exception:
            pass

    def _eval(self, page, js: str):
        if hasattr(page, "evaluate"):
            return page.evaluate(js)
        if hasattr(page, "execute_js"):
            return page.execute_js(js)
        return None

    def _adapter(self, page, op: str, **params) -> dict:
        """统一走 core.page_adapter；任何无返回都如实记失败，不伪造成功。"""
        out = page_adapter.call(page, op, **params)
        return out if isinstance(out, dict) else {"success": False, "error": "适配层无返回"}

    def _exists(self, page, **params) -> dict:
        """存在性回执：兼容旧 page 直接返回文本/布尔的桩，但不伪造 dict。"""
        out = page_adapter.call(page, "exists", **params)
        if isinstance(out, dict):
            return out
        return {"success": True, "exists": bool(out), "by": "legacy"}

    def _click(self, page, selector: str = "", text: str = "", index: int = 0) -> bool:
        # 通用适配层：顶层文档 + shadow DOM + 同源 iframe + role/aria 组件。
        return bool(self._adapter(page, "click", selector=selector, text=text, index=index)
                    .get("success"))

    def _fill(self, page, selector: str = "", label: str = "", value: str = "") -> bool:
        r = self._adapter(page, "fill", selector=selector, text=label, label=label, value=value)
        return bool(r.get("success"))

    # ---------- 主入口 ----------
    # 哪些 action 走 playwright_actions 真实 locator（动作语义已在 playwright_actions 完整实现）
    _PW_ACTIONS = frozenset((
        "click", "fill", "select", "press", "scroll", "hover", "drag",
        "extract", "extract_all", "content", "upload", "download",
        "wait", "screenshot", "read", "fill_form", "form_detect",
        "inspect",  # inspect 走 page_adapter（已兼容两种引擎）
    ))

    def execute(self, page, **kwargs) -> dict:
        global _LAST_ACTION_SEQ
        action = kwargs.get("action", "inspect")
        # 🔴 2026-12-12 Playwright 分流（P0-A）：
        # Playwright page 且 action 在 playwright_actions 支持列表里 → 直接转调 locator 实现，
        # 跳过 JS 注入 handler。扩展动作（human_type/human_click/network_wait/login 等）
        # 继续走既有 handler，因为它们带真人模拟、网络响应缓存等 browser_kit 专属增强。
        try:
            from core.playwright_actions import is_playwright_page, execute_action as _pw_exec
            if is_playwright_page(page) and action in self._PW_ACTIONS and action != "inspect":
                return _pw_exec(page, action, kwargs)
        except Exception:
            # playwright_actions 不可用时降级到原路径
            pass

        # 任何动作都先挂网络响应监听（幂等），供后续 network_wait 查询已发生的响应。
        _hook_responses(page)
        # network_wait 自身不是业务动作，不能重置基线；其它动作开始即记录响应序号。
        if action != "network_wait":
            _LAST_ACTION_SEQ = _NET_SEQ
        handler = getattr(self, "_a_" + action, None)
        if not handler:
            return {"success": False, "error": f"未知 action: {action}"}
        try:
            return handler(page, **kwargs)
        except Exception as e:
            return {"success": False, "error": f"{action} 失败: {e}", "action": action}

    # ---------- 各 action ----------
    def _a_inspect(self, page, **kw) -> dict:
        data = page_adapter.snapshot(page)
        # 保留旧字段口径，同时补主流站点观察提示与跨根roots信息。
        elements = []
        for i, el in enumerate(data.get("interactive") or []):
            if not isinstance(el, dict):
                continue
            elements.append({
                "index": i, "tag": el.get("tag"), "role": el.get("role") or None,
                "id": el.get("name"), "name": el.get("name"),
                "placeholder": el.get("placeholder"), "text": el.get("text"),
                "type": el.get("type"), "visible": True,
                "selector": el.get("selector"), "root": el.get("root"),
            })
        data["elements"] = elements
        data["inputs"] = len([x for x in (data.get("interactive") or [])
                              if str((x or {}).get("tag")) in ("input", "textarea", "select")])
        data["frames"] = data.get("frames") or []
        data["site_profile"] = site_profiles.profile_for(data.get("url"))
        return {"success": True, "action": "inspect", "data": data}

    def _a_click(self, page, selector="", text="", index=0, **kw) -> dict:
        ok = self._click(page, selector, text, index)
        return {"success": ok, "action": "click", "message": f"已点击 {selector or text}" if ok else "未找到可点击元素"}

    def _a_human_type(self, page, selector="", value="", index=0, **kw) -> dict:
        """逐字打字（真人节奏）。QWebEngine 无原生键盘，降级并如实标记。"""
        from core.human_like import HumanLike, config_from
        sel = selector or ""
        if not sel:
            return {"success": False, "action": "human_type", "error": "human_type 需要 selector"}
        # 支持 index：给 selector 加 nth 由 HumanLike 处理不了，这里简单拼 :nth-of-type 兜底
        h = HumanLike(page, config_from(kw.get("oaa_cfg")))
        sel_use = sel
        if index and sel:
            try:
                sel_use = sel  # HumanLike 内部取 first；多元素时建议传更精确 selector
            except Exception:
                pass
        r = h.type_text(sel_use, value, clear=bool(kw.get("clear", True)))
        return {"success": bool(r.get("ok")), "action": "human_type", **r}

    def _a_human_click(self, page, selector="", index=0, **kw) -> dict:
        """鼠标真实轨迹点击（移动→停顿→按下→抬起）。"""
        from core.human_like import HumanLike, config_from
        if not selector:
            return {"success": False, "action": "human_click", "error": "human_click 需要 selector"}
        h = HumanLike(page, config_from(kw.get("oaa_cfg")))
        r = h.click(selector, index=int(index or 0))
        return {"success": bool(r.get("ok")), "action": "human_click", **r}

    def _a_fill(self, page, selector="", label="", value="", **kw) -> dict:
        ok = self._fill(page, selector, label, value)
        return {"success": ok, "action": "fill", "message": f"已填入 {label or selector}" if ok else "未找到输入框"}

    def _a_form_fill(self, page, fields=None, data=None, smart=False, confirm=False, **kw) -> dict:
        """批量填表。两种模式：

        - smart=True 或传 data：走通用表单引擎，支持语义字段名（"姓名"/"手机号"），
          类型感知 + 回读校验。data 可为 dict 或 list。
        - 默认：兼容旧行为，fields=[{"selector"/"label","value"}] 逐个 _fill。
        """
        if smart or data is not None:
            try:
                from core.form_engine import fill_form
                payload = data if data is not None else fields
                return fill_form(page, payload, confirm=bool(confirm))
            except Exception as e:
                return {"success": False, "action": "form_fill", "error": f"{type(e).__name__}: {str(e)[:160]}"}

        fields = fields or kw.get("values", [])
        done, failed = [], []
        for f in fields:
            ok = self._fill(page, f.get("selector", ""), f.get("label", ""), f.get("value", ""))
            (done if ok else failed).append(f.get("label") or f.get("selector") or "?")
        return {"success": not failed, "action": "form_fill", "filled": done, "failed": failed}

    def _a_download(self, page, url="", selector="", text="", filename="",
                    tenant_id=None, timeout=20000, **kw) -> dict:
        """下载网页文件（带浏览器登录态，区别于裸 requests）。

        两种触发方式：
        - 传 url：导航到该 URL 触发下载（适合直接的下载链接）
        - 传 selector/text：点击页面元素触发下载（适合"导出报表"按钮）
        下载内容由 Playwright 的 download 事件捕获，天然带 cookie/会话。
        """
        from core.download_helper import download_dir, unique_path, record
        ddir = download_dir(tenant_id=tenant_id)
        try:
            if hasattr(page, "expect_download"):
                with page.expect_download(timeout=min(int(timeout), 60000)) as di:
                    if url:
                        page.goto(url, wait_until="domcontentloaded")
                    else:
                        if not (self._click(page, selector, text or "")):
                            return {"success": False, "action": "download",
                                    "error": "未找到触发下载的元素"}
                dl = di.value
                fname = filename or dl.suggested_filename or "download"
                target = unique_path(ddir, fname)
                dl.save_as(str(target))
                rec = {"success": True, "action": "download", "path": str(target),
                       "filename": dl.suggested_filename, "url": dl.url}
                record({"filename": target.name, "path": str(target),
                        "source": dl.url, "tenant": __import__("core.data_source", fromlist=["account_tenant_or_empty"]).account_tenant_or_empty(tenant_id)})
                return rec
        except Exception as e:
            # QWebEngine(GUI) 或其他不支持 expect_download 的后端：如实报不支持
            return {"success": False, "action": "download",
                    "error": f"下载失败（当前后端可能不支持自动捕获）: {type(e).__name__}: {str(e)[:160]}"}
        return {"success": False, "action": "download", "error": "当前页面不支持下载"}

    def _a_form_detect(self, page, **kw) -> dict:
        """识别页面所有表单字段（类型/label/name/required/选项），供 LLM 决定填什么。"""
        try:
            from core.form_engine import detect_fields
            return detect_fields(page)
        except Exception as e:
            return {"success": False, "error": f"{type(e).__name__}: {str(e)[:160]}"}

    def _a_form_plan(self, page, data=None, **kw) -> dict:
        """试映射不写入：查看语义字段会落到哪个控件，供提交前人工确认。"""
        try:
            from core.form_engine import plan
            return plan(page, data or kw.get("fields") or {})
        except Exception as e:
            return {"success": False, "error": f"{type(e).__name__}: {str(e)[:160]}"}

    def _a_auto_submit(self, page, dry_run=False, text="", selector="",
                       timeout=8000, **kw) -> dict:
        """白名单站点全自动提交：授权→定位发布按钮→点击→成功判据+回执提取。

        🔴 非白名单绝不允许提交，返回 pending_confirm 让上层转人工；
        🔴 已点击但未验证成功时返回 submitted=true/success=false，明确禁止重复点击。
        """
        try:
            from core.trust_policy import authorize
        except Exception as e:
            return {"success": False, "action": "auto_submit", "submitted": False,
                    "error": f"信任策略模块不可用: {type(e).__name__}: {str(e)[:120]}"}

        url = getattr(page, "url", "") or str(self._eval(page, "location.href") or "")
        # 🔴 trust_level 是宿主策略，不是模型参数；LLM 传 trust_level=all 不得绕白名单。
        trust_level = str(self.config.get("trust_level", "whitelist") or "whitelist").lower()
        if trust_level not in ("whitelist", "off", "all"):
            trust_level = "whitelist"
        auth = authorize(url, "auto_submit", trust_level=trust_level)
        if not auth.get("allowed"):
            return {"success": False, "action": "auto_submit", "submitted": False,
                    "pending_confirm": True, "reason": auth.get("reason"),
                    "host": auth.get("host"), "path": auth.get("path"), "url": url}

        site = auth.get("site") or {}
        sub = site.get("submit") or {}
        texts = [str(text)] if text else [str(t) for t in (sub.get("text_contains") or [])]
        sel = str(selector or sub.get("selector") or "")
        pattern = str(sub.get("response_pattern") or "")
        _hook_responses(page)

        find_js = r"""
(function(sel, texts){
  var cands = Array.prototype.slice.call(document.querySelectorAll('button,a,input[type=submit],[role=button]'));
  var hit = null, why = '';
  if(sel){ try{ hit = document.querySelector(sel); if(hit) why = 'selector'; }catch(e){} }
  if(!hit){
    for(var i=0;i<texts.length;i++){
      var t = texts[i]; if(!t) continue;
      for(var j=0;j<cands.length;j++){
        var e = cands[j], r = e.getBoundingClientRect();
        if(r.width<=0 && r.height<=0) continue;
        var s = (e.innerText || e.value || e.getAttribute('aria-label') || '').trim();
        if(s === t || s.indexOf(t) >= 0){ hit = e; why = 'text:' + t; break; }
      }
      if(hit) break;
    }
  }
  if(!hit) return {found:false,
    candidate_texts:cands.map(function(e){return (e.innerText||e.value||'').trim();}).filter(Boolean).slice(0,30)};
  // 打稳定标记，供 Python 端用真人鼠标轨迹点击（不在这里 JS click）
  try{ hit.setAttribute('data-oaa-submit','1'); }catch(e){}
  var info = {found:true, tag:hit.tagName.toLowerCase(),
              text:(hit.innerText||hit.value||'').trim().slice(0,80), why:why,
              selector:'[data-oaa-submit="1"]',
              fallback_selector:hit.id ? ('#'+hit.id) : ''};
  return info;
})(%s,%s)
""" % (_s(sel), json.dumps(texts, ensure_ascii=False))

        try:
            target = self._eval(page, find_js) or {}
        except Exception as e:
            return {"success": False, "action": "auto_submit", "submitted": False,
                    "error": f"定位提交按钮失败: {type(e).__name__}: {str(e)[:120]}"}

        if not target.get("found"):
            return {"success": False, "action": "auto_submit", "submitted": False,
                    "error": "未找到发布/提交按钮", "texts": texts,
                    "candidates": target.get("candidate_texts", [])}

        if dry_run:
            return {"success": True, "action": "auto_submit", "submitted": False,
                    "dry_run": True, "would_click": target, "site": site.get("name"),
                    "reason": auth.get("reason"), "url": url}

        # 以点击前的全局序号为界：只有"本次点击之后"的网络响应能证明提交成功。
        # 旧版从缓存里倒序找任意历史 200，失败重试也会被上一次成功响应误判为 submitted。
        resp_baseline = _NET_SEQ
        # 真人鼠标轨迹点击（默认）：移动→停顿→按下；不伪造指纹、不调 API
        click_info = {}
        from core.human_like import HumanLike, config_from as hcfg
        hl = HumanLike(page, hcfg(kw.get("oaa_cfg")))
        click_info = hl.click(target["selector"], index=0)
        target["clicked_by"] = "human_mouse" if click_info.get("real_mouse") else "degraded"
        if not click_info.get("ok"):
            # 真人点击失败时如实失败，不用 JS click 偷偷绕过轨迹
            return {"success": False, "action": "auto_submit", "submitted": False,
                    "error": "真人点击提交按钮失败: " + str(click_info.get("error")),
                    "click": click_info}

        # 等待提交后的页面/network 落地（Playwright 有 load state，QWebEngine 退化为短暂等待）
        try:
            if hasattr(page, "wait_for_load_state"):
                page.wait_for_load_state("domcontentloaded", timeout=int(timeout))
            elif hasattr(page, "wait_for_timeout"):
                page.wait_for_timeout(min(int(timeout), 3000))
            else:
                time.sleep(min(int(timeout), 3000) / 1000.0)
        except Exception:
            pass
        try:
            if hasattr(page, "wait_for_timeout"):
                page.wait_for_timeout(400)
        except Exception:
            pass

        after_url = getattr(page, "url", "") or url
        body = str(self._eval(page, "(document.body.innerText||'').slice(0,4000)") or "")
        succ = site.get("success") or {}
        hit_text = [str(t) for t in (succ.get("text_contains") or []) if str(t) in body]
        hit_url = [str(u) for u in (succ.get("url_contains") or []) if str(u) in after_url]

        resp_hit = None
        if pattern:
            for item in reversed(_NET_RESPONSES.get(_page_key(page), [])):
                if int(item.get("seq", 0) or 0) <= resp_baseline:
                    continue  # 点击之前的历史响应，不能作为本次成功证据
                if pattern in item.get("url", ""):
                    resp_hit = item
                    break
        net_ok = bool(resp_hit and 200 <= int(resp_hit.get("status", 0)) < 400)
        verified = bool(hit_text or hit_url or net_ok)

        receipt = {}
        for rs in (site.get("receipt_selectors") or []):
            try:
                v = self._eval(page, "(function(s){var e=document.querySelector(s);"
                                     "return e?((e.innerText||e.value||'').trim().slice(0,300)):'';})(%s)" % _s(rs))
                if v:
                    receipt[str(rs)] = str(v)
            except Exception:
                pass

        return {
            "success": verified, "action": "auto_submit", "submitted": True,
            "site": site.get("name"), "whitelist": True, "clicked": target,
            "verified": verified,
            "success_hits": {"text": hit_text, "url": hit_url, "network": resp_hit if net_ok else None},
            "receipt": receipt, "url": after_url,
            "error": None if verified else
                     "已点击提交但未验证成功；请勿重复点击，需人工核对页面状态",
        }

    def _a_select(self, page, selector="", label="", value="", **kw) -> dict:
        js = """(function(sel,val){
            var el=document.querySelector(sel); if(!el) return false;
            el.value=val;
            el.dispatchEvent(new Event('change',{bubbles:true}));
            return true;
        })(%s,%s)""" % (_s(selector or label), _s(value))
        ok = bool(self._eval(page, js))
        return {"success": ok, "action": "select", "message": f"已选择 {value}" if ok else "未找到下拉框"}

    def _a_check(self, page, selector="", label="", checked=True, **kw) -> dict:
        js = """(function(sel,c){
            var el=document.querySelector(sel); if(!el) return false;
            el.checked=!!c;
            el.dispatchEvent(new Event('change',{bubbles:true}));
            return true;
        })(%s,%s)""" % (_s(selector or label), "true" if checked else "false")
        ok = bool(self._eval(page, js))
        return {"success": ok, "action": "check", "message": f"已勾选={checked}" if ok else "未找到复选框"}

    def _a_screenshot(self, page, path="", full=False, **kw) -> dict:
        """整页截图：Playwright full_page=True；QWebEngine 用 QWidget.grab。"""
        if not path:
            path = str(Path.home() / ".openofficeagent" / "screenshots" / f"shot_{int(time.time())}.png")
        try:
            p = _safe_output_path(path, config=kw.get("oaa_cfg") or self.config)
        except Exception as exc:
            return {"success": False, "action": "screenshot",
                    "error": f"截图路径不被允许：{str(exc)[:120]}"}
        p.parent.mkdir(parents=True, exist_ok=True)
        if hasattr(page, "screenshot"):
            try:
                page.screenshot(path=str(p), full_page=bool(full))
                if p.exists() and p.stat().st_size > 0:
                    return {"success": True, "action": "screenshot", "path": str(p)}
                return {"success": False, "action": "screenshot",
                        "error": "截图未落盘（文件不存在或为空）"}
            except TypeError:
                pass
            except Exception as e:
                return {"success": False, "action": "screenshot",
                        "error": f"截图失败: {type(e).__name__}: {str(e)[:120]}"}
        if hasattr(page, "grab"):
            ok = bool(page.grab().save(str(p)))
            if ok and p.exists() and p.stat().st_size > 0:
                return {"success": True, "action": "screenshot", "path": str(p)}
            return {"success": False, "action": "screenshot", "error": "截图未落盘（save 返回失败或文件为空）"}
        return {"success": False, "action": "screenshot", "error": "当前页面不支持截图"}

    def _a_wait(self, page, selector="", text="", url="", timeout=10000, **kw) -> dict:
        """短轮询等待：通用适配层覆盖 shadow/iframe；可等元素、URL 或媒体就绪。"""
        deadline = time.monotonic() + min(int(timeout), 30000) / 1000.0
        media_ready = bool(kw.get("media_ready") or kw.get("video_ready"))
        while True:
            if selector or text:
                r = self._exists(page, selector=selector, text=text)
                if r.get("exists"):
                    return {"success": True, "action": "wait", "matched": r.get("by") or "adapter"}
            if media_ready:
                r = self._adapter(page, "media_ready")
                if r.get("exists"):
                    return {"success": True, "action": "wait", "matched": "media_ready",
                            "media": r.get("media") or {}}
            if url:
                try:
                    cur = page.evaluate("() => location.href") if hasattr(page, "evaluate") \
                        else page.execute_js("location.href")
                    if url in str(cur or ""):
                        return {"success": True, "action": "wait", "matched": "url"}
                except Exception:
                    pass
            if time.monotonic() >= deadline:
                return {"success": False, "action": "wait", "error": "等待超时", "timeout": timeout}
            self._pump_events()
            time.sleep(0.02)

    def _login_probe(self, page, user_selector="", pass_selector="") -> dict:
        """探测登录页：账号/密码框、密码 tab、提交按钮、验证码/扫码状态。

        只读取页面可见元素，不提交任何数据；用内部标记属性生成稳定 selector。
        """
        js = r"""(function(useSel,passSel){
            var vis=function(e){var r=e.getBoundingClientRect();return r.width>0&&r.height>0;};
            var bySel=function(s){try{return document.querySelector(s);}catch(e){return null;}};
            var user=useSel?bySel(useSel):null;
            var pass=passSel?bySel(passSel):null;
            var ins=Array.prototype.slice.call(document.querySelectorAll('input'));
            if(!user){
                user=ins.filter(function(e){return vis(e)&&e.type!=='password'&&e.type!=='hidden'&&e.type!=='checkbox'&&e.type!=='radio'&&
                    /user|account|phone|mobile|tel|email|用户名|账号|手机|邮箱|登录/i.test((e.name||'')+' '+(e.id||'')+' '+(e.placeholder||''));})[0]||null;
            }
            if(!pass){
                pass=ins.filter(function(e){return vis(e)&&(e.type==='password'||
                    /pass(word)?|密码/i.test((e.name||'')+' '+(e.id||'')+' '+(e.placeholder||'')));})[0]||null;
            }
            if(user) user.setAttribute('data-oaa-login-user','1');
            if(pass) pass.setAttribute('data-oaa-login-pass','1');
            var tabs=['密码登录','账号登录','账号密码登录','密码登陆','账号密码登陆','password login','use password','账号密码'];
            var cs=document.querySelectorAll('button,a,li,div,span,[role=tab]');
            var tab=null;
            for(var i=0;i<cs.length&&!tab;i++){
                if(!vis(cs[i])) continue;
                var t=(cs[i].innerText||'').trim();
                for(var j=0;j<tabs.length;j++){
                    if(t===tabs[j]||(t.indexOf(tabs[j])>=0&&t.length<=14)){tab=cs[i];break;}
                }
            }
            if(tab) tab.setAttribute('data-oaa-login-tab','1');
            var btns=document.querySelectorAll('button,input[type=submit],a,[role=button]');
            var btn=null;
            for(var k=0;k<btns.length;k++){
                if(!vis(btns[k])) continue;
                var bt=(btns[k].innerText||btns[k].value||'').trim();
                if(/登[录陆]|login|sign\s*in/i.test(bt)){btn=btns[k];break;}
            }
            if(btn) btn.setAttribute('data-oaa-login-submit','1');
            var txt=(document.body.innerText||'').slice(0,1500);
            var codeInput=document.querySelector('input[placeholder*="验证码"],input[name*="captcha"],input[name*="code"],input[placeholder*="code"],input[autocomplete="one-time-code"]');
            var codeAttrs=codeInput?((codeInput.placeholder||'')+' '+(codeInput.name||'')+' '+(codeInput.id||'')+' '+(codeInput.getAttribute('autocomplete')||'')):'';
            return {
                has_user:!!user, has_password:!!pass,
                user_selector:user?'[data-oaa-login-user="1"]':'',
                pass_selector:pass?'[data-oaa-login-pass="1"]':'',
                password_tab_selector:tab?'[data-oaa-login-tab="1"]':'',
                submit_selector:btn?'[data-oaa-login-submit="1"]':'',
                captcha_visible:!!codeInput&&/验证码|captcha|one-time-code|otp/i.test(codeAttrs),
                qr_login:/扫码登录|二维码登录|扫一扫|扫二维码/i.test(txt)&&!pass,
                visible_text:txt
            };
        })(%s,%s)""" % (_s(user_selector or ""), _s(pass_selector or ""))
        try:
            return self._eval(page, js) or {}
        except Exception as e:
            return {"probe_error": str(e)[:160]}

    def _switch_password_tab(self, page, selector: str, kw) -> dict:
        """自动点到密码登录 tab（真人鼠标轨迹优先，QWebEngine 降级如实标记）。"""
        clicked, by = False, "none"
        try:
            from core.human_like import HumanLike, config_from
            r = HumanLike(page, config_from(kw.get("oaa_cfg"))).click(selector, index=0)
            clicked = bool(r.get("ok"))
            by = "human_mouse" if r.get("real_mouse") else "degraded"
        except Exception:
            clicked = bool(self._click(page, selector))
            by = "degraded"
        if clicked:
            try:
                if hasattr(page, "wait_for_timeout"):
                    page.wait_for_timeout(600)
                else:
                    import time
                    time.sleep(0.6)
            except Exception:
                pass
        return {"clicked": clicked, "clicked_by": by, "selector": selector}

    def _fill_like(self, page, selector: str, value: str, kw, label: str = "") -> tuple:
        """优先逐字打字（真人节奏），降级 JS 赋值；返回 (成功, 模式)。"""
        if selector and value:
            try:
                from core.human_like import HumanLike, config_from
                r = HumanLike(page, config_from(kw.get("oaa_cfg"))).type_text(selector, value, clear=True)
                if r.get("ok"):
                    return True, ("degraded" if r.get("degraded") else "human_typed")
            except Exception:
                pass
        return bool(self._fill(page, selector, label, value)), "js"

    def _a_login(self, page, username="", password="", user_selector="", pass_selector="", submit_selector="", submit_text="登录", **kw) -> dict:
        """登录：自动切密码登录 tab、自动填账号密码；仅验证码/扫码挂人工。"""
        from core.human_gate import classify

        probe = self._login_probe(page, user_selector, pass_selector)
        switched = None
        # 当前没有密码框但存在"密码登录/账号登录"tab → 系统自动切过去，无需用户动手
        if not probe.get("has_password") and probe.get("password_tab_selector"):
            switched = self._switch_password_tab(page, probe["password_tab_selector"], kw)
            probe = self._login_probe(page, user_selector, pass_selector)

        # 真人专属环节判定：只认确实存在的验证码输入框 / 纯扫码页，不因页面文案误判
        gate = classify(action="login", text="", context={
            "captcha_visible": bool(probe.get("captcha_visible")),
            "qr_login": bool(probe.get("qr_login")),
        })
        if gate["need_human"] and gate["kind"] == "qr_login" and not probe.get("has_password"):
            return {"success": False, "action": "login", "need_human": True,
                    "human_gate": gate, "username_filled": False, "password_filled": False,
                    "submitted": False, "message": gate["reason"] + "；系统无法代替扫码"}

        u_sel = user_selector or probe.get("user_selector") or ""
        p_sel = pass_selector or probe.get("pass_selector") or ""
        u, u_mode = self._fill_like(page, u_sel, username, kw, "用户名") if (u_sel and username) else (False, "none")
        p, p_mode = self._fill_like(page, p_sel, password, kw, "密码") if (p_sel and password) else (False, "none")

        if gate["need_human"] and gate["kind"] in ("captcha", "human_only_field"):
            # 账号密码已自动填好，只把验证码这一步留给真人；不自动提交，避免失败/重复
            return {"success": False, "action": "login", "need_human": True,
                    "human_gate": gate, "username_filled": u, "password_filled": p,
                    "input_mode": {"username": u_mode, "password": p_mode}, "submitted": False,
                    "message": "账号密码已自动填好，仅验证码需真人输入后提交（" + gate["reason"] + "）"}

        s_sel = submit_selector or probe.get("submit_selector") or ""
        clicked = self._click(page, s_sel, submit_text) if (s_sel or submit_text) else False
        if not (u and p and clicked):
            return {"success": False, "action": "login", "username_filled": u, "password_filled": p,
                    "submitted": clicked, "password_tab_switched": switched,
                    "input_mode": {"username": u_mode, "password": p_mode},
                    "need_human": False,
                    "message": ("仅填写未提交：提交按钮未命中" if u and p else "登录表单定位失败")}

        # P2：点击命中 ≠ 登录成功。必须看页面最新状态，绝不凭 submitted 报成功。
        if hasattr(page, "wait_for_timeout"):
            try:
                page.wait_for_timeout(600)
            except Exception:
                pass
        elif hasattr(page, "wait_for_load_state"):
            try:
                page.wait_for_load_state("domcontentloaded", timeout=3000)
            except Exception:
                pass
        else:
            self._pump_events()

        from core.human_takeover import is_positive_signal
        try:
            after_url = str(getattr(page, "url", "") or
                            self._eval(page, "location.href") or "")
        except Exception:
            after_url = ""
        try:
            body = str(self._eval(page, "(document.body.innerText||'').slice(0,3000)") or "")
        except Exception:
            body = ""
        after_probe = self._login_probe(page)
        left_login_form = (not after_probe.get("has_password")
                           and not after_probe.get("user_selector"))
        positive = is_positive_signal(text=body, url=after_url) and left_login_form
        if not positive:
            return {"success": False, "action": "login", "username_filled": u,
                    "password_filled": p, "submitted": True,
                    "password_tab_switched": switched,
                    "input_mode": {"username": u_mode, "password": p_mode},
                    "need_human": False, "login_state": "unverified",
                    "error": "已提交登录但未验证登录成功，请人工核对页面状态（不冒充成功）"}

        return {"success": True, "action": "login", "username_filled": u, "password_filled": p,
                "submitted": True, "login_state": "verified",
                "password_tab_switched": switched,
                "input_mode": {"username": u_mode, "password": p_mode},
                "need_human": False, "message": "登录态已通过最新页面复核"}

    def _a_iframe(self, page, selector="", op="inspect", **kw) -> dict:
        """在 iframe 内执行简单操作（注入到 iframe document）。op: inspect/text/click/fill。"""
        js = """(function(sel,act,txt,val){
            var f=document.querySelector(sel); if(!f||!f.contentDocument) return {error:'iframe 不可访问'};
            var d=f.contentDocument;
            if(act==='text') return {text:(d.body.innerText||'').slice(0,3000)};
            if(act==='click'){
                var bs=d.querySelectorAll('button,a,input');
                for(var i=0;i<bs.length;i++){ if((bs[i].innerText||'').indexOf(txt)>=0){ bs[i].click(); return {clicked:true}; } }
                return {clicked:false};
            }
            if(act==='fill'){
                var el=d.querySelector('input,textarea'); if(!el) return {filled:false};
                el.value=val; el.dispatchEvent(new Event('input',{bubbles:true})); return {filled:true};
            }
            return {title:d.title,text:(d.body.innerText||'').slice(0,3000)};
        })(%s,%s,%s,%s)""" % (_s(selector), _s(op), _s(kw.get("text", "")), _s(kw.get("value", "")))
        data = self._eval(page, js) or {}
        if "error" in data:
            ok = False
        elif op == "click":
            ok = bool(data.get("clicked"))
        elif op == "fill":
            ok = bool(data.get("filled"))
        else:
            ok = bool(data.get("text") or data.get("title"))
        return {"success": ok, "action": "iframe", "data": data}

    def _a_dialog(self, page, accept=True, **kw) -> dict:
        """绝不自动同意 confirm/alert，也不预注册原生对话框处理器。

        🔴 安全红线：
        - 旧实现 page.once("dialog") + 15s Timer 会误确认 15 秒内任意后续原生 dialog；
        - 中间实现覆盖 window.confirm=()=>true 等价自动同意，仍绕过真人判断；
        - 现在一律返回 need_human，由上层升级为统一接管信号，真人在浏览器里亲自处理。
        不改写页面 JS，不注册 dialog 监听，不替用户点确认/取消。
        """
        return {
            "success": False,
            "action": "dialog",
            "need_human": True,
            "takeover_kind": "confirm_dialog",
            "mode": "manual",
            "native_dialog": "requires_human",
            "message": "确认/提示对话框必须由真人查看并处理；Agent 不代为确认或取消",
        }

    def _a_table(self, page, selector="table", index=0, **kw) -> dict:
        r = self._adapter(page, "table", selector=selector, limit=100)
        data = r.get("data") or {}
        return {"success": bool(r.get("success")), "action": "table",
                "data": data, "root": r.get("root") or "main"}

    def _a_scroll(self, page, direction="bottom", y=0, selector="", **kw) -> dict:
        """单次滚动：先找可见目标（含 shadow/iframe），否则滚窗口；不自动无限滚。"""
        r = self._adapter(page, "scroll", selector=selector, text=kw.get("text", ""),
                          mode=direction, delta=int(y or 600))
        return {"success": bool(r.get("success")), "action": "scroll",
                "direction": direction, "by": r.get("by") or "",
                "x": r.get("x") or 0, "y": r.get("y") or 0,
                "error": r.get("error")}

    def _a_extract(self, page, selector="", attribute="text", limit=50, **kw) -> dict:
        r = self._adapter(page, "extract_all", selector=selector,
                          attribute=attribute, limit=int(limit))
        items = r.get("values") or []
        return {"success": bool(r.get("success")), "action": "extract",
                "count": len(items), "items": items,
                "root_count": r.get("root_count") or 0,
                "error": r.get("error")}

    def _a_upload(self, page, path="", paths=None, selector="", index=0, **kw) -> dict:
        """本地文件上传（Playwright 真上传）。

        正确用法是 ``locator.set_input_files(path)``（Locator/ElementHandle 上的方法），
        而不是 ``page.set_input_files(path)``——后者是 Playwright 的双参数底层 API
        ``page.set_input_files(selector, files)``，只传一个参数会 TypeError。

        参数：
          path     单个本地文件路径（可传目录外绝对路径）
          paths    多个本地文件路径（列表），用于 multiple 文件框
          selector 目标 <input type=file> 的 CSS 选择器；留空则自动探测第一个可见文件框
          index    自动探测时的第几个文件框（默认 0）
        """
        # 汇总待上传文件
        files = []
        if isinstance(paths, (list, tuple)):
            files = [str(p) for p in paths if p]
        elif path:
            if isinstance(path, (list, tuple)):
                files = [str(p) for p in path if p]
            else:
                files = [str(path)]
        if not files:
            return {"success": False, "action": "upload", "error": "未提供文件路径（path/paths）"}

        # 路径存在性校验（本地文件读写是本系统的既有能力）
        missing = [p for p in files if not Path(p).exists()]
        if missing:
            return {"success": False, "action": "upload",
                    "error": "本地文件不存在: " + ", ".join(missing[:3])}

        # 非 Playwright（QWebEngine GUI）：JS 无法设置 file input.value（浏览器安全限制），
        # 只能提示用户手动选择。BrowserEngine.set_file_picker_paths 记录待选路径。
        if not hasattr(page, "locator") and not hasattr(page, "query_selector"):
            try:
                page.set_file_picker_paths(files)
            except Exception:
                pass
            return {"success": False, "action": "upload", "manual": True,
                    "error": "GUI(QWebEngine) 不支持 JS 自动设置文件输入，请在弹出的文件对话框手动选择: "
                             + ", ".join(files[:3])}

        # Playwright 路径
        try:
            # 走 CDP 直连场景：page 本身没有 locator 时用底层 query_selector + set_input_files
            if hasattr(page, "locator"):
                if selector:
                    loc = page.locator(selector).nth(int(index))
                else:
                    loc = page.locator('input[type="file"]').nth(int(index))
                if loc.count() == 0:
                    return {"success": False, "action": "upload",
                            "error": "未找到文件输入框，检查 selector 或页面是否加载完成"}
                loc.set_input_files(files)
            else:
                el = page.query_selector(selector or 'input[type="file"]')
                if not el:
                    return {"success": False, "action": "upload", "error": "未找到文件输入框"}
                el.set_input_files(files)
            return {"success": True, "action": "upload", "path": files[0],
                    "paths": files, "count": len(files), "selector": selector or 'input[type="file"]'}
        except Exception as e:
            return {"success": False, "action": "upload", "error": str(e)[:300]}

    def _a_ocr(self, page, image_path="", selector="", langs=None, full=False, **kw) -> dict:
        """图片文字识别。两种用法：
          - image_path: 直接识别本机已有图片（含中文截图）；
          - 不传 image_path: 对当前页截图（或 selector 元素截图）后识别。
        结果返回 text（拼接）与 texts（逐块），供 run_headless 写入 last_extract。
        """
        langs = langs or ["ch_sim", "en"]
        reader, err = _get_ocr_reader(langs)
        if reader is None:
            return {"success": False, "action": "ocr", "error": err}

        tmp_path = None
        try:
            if image_path:
                p = Path(image_path)
                if not p.exists():
                    return {"success": False, "action": "ocr",
                            "error": "图片不存在: " + str(image_path)}
                target = str(p)
            else:
                # 页面截图：Playwright 走 locator.screenshot / page.screenshot；
                # QWebEngine 用 page.grab().save 落临时文件。
                import tempfile
                tmp_path = str(Path(tempfile.gettempdir()) /
                               ("ooa_ocr_%d.png" % int(time.time() * 1000)))
                if selector and hasattr(page, "locator"):
                    loc = page.locator(selector).first
                    if loc.count() == 0:
                        return {"success": False, "action": "ocr",
                                "error": "截图元素不存在: " + selector}
                    loc.screenshot(path=tmp_path)
                elif hasattr(page, "screenshot"):
                    page.screenshot(path=tmp_path, full_page=bool(full))
                elif hasattr(page, "grab"):
                    page.grab().save(tmp_path)
                else:
                    return {"success": False, "action": "ocr",
                            "error": "当前页面后端不支持截图，请改传 image_path"}
                target = tmp_path

            blocks = reader.readtext(target, detail=1, paragraph=False)
            texts = [str(b[1]) for b in blocks if len(b) > 1]
            return {"success": True, "action": "ocr", "engine": "easyocr",
                    "image": target, "blocks": len(blocks),
                    "texts": texts, "text": "\n".join(texts)}
        except Exception as e:
            return {"success": False, "action": "ocr", "error": str(e)[:300]}
        finally:
            # image_path 直读时不删用户文件；仅清理本动作生成的临时截图。
            if tmp_path:
                try:
                    Path(tmp_path).unlink(missing_ok=True)
                except Exception:
                    pass

    def _a_hover(self, page, selector="", **kw) -> dict:
        """悬停到元素（展开 hover 才出现的菜单/下拉面板）。Playwright 用 locator.hover；
        QWebEngine 无法真触发 CSS :hover，回退派发 mouseover/mouseenter 事件。"""
        if not selector:
            return {"success": False, "action": "hover", "error": "缺少 selector"}
        # Playwright 真悬停
        if hasattr(page, "locator"):
            try:
                loc = page.locator(selector).first
                if loc.count() == 0:
                    return {"success": False, "action": "hover", "error": "元素不存在: " + selector}
                loc.hover(timeout=5000)
                return {"success": True, "action": "hover", "selector": selector, "mode": "playwright"}
            except Exception as e:
                return {"success": False, "action": "hover", "error": str(e)[:200]}
        # QWebEngine 事件兜底（CSS :hover 不保证触发，如实标注）
        js = """(function(sel){
            var el=document.querySelector(sel); if(!el) return false;
            ['mouseover','mouseenter','mousemove'].forEach(function(t){
                el.dispatchEvent(new MouseEvent(t,{bubbles:true,view:window}));
            });
            return true;
        })(%s)""" % _s(selector)
        ok = bool(self._eval(page, js))
        return {"success": ok, "action": "hover", "selector": selector,
                "mode": "event-fallback",
                "note": "QWebEngine 事件模拟，CSS :hover 可能不生效" if ok else "元素不存在"}

    def _a_drag(self, page, from_selector="", to_selector="", from_x=None, from_y=None,
                to_x=None, to_y=None, **kw) -> dict:
        """拖拽：元素到元素（from_selector→to_selector）或坐标到坐标。滑块/排序/验证码拖动。
        Playwright 用 locator.drag_to 或 mouse.down/move/up 兜底；QWebEngine 派发指针事件。"""
        if not (from_selector and to_selector) and not (from_x is not None and to_x is not None):
            return {"success": False, "action": "drag",
                    "error": "需 from_selector+to_selector 或 from_x/from_y/to_x/to_y 坐标"}
        if hasattr(page, "mouse"):
            try:
                if from_selector and to_selector:
                    src = page.locator(from_selector).first
                    dst = page.locator(to_selector).first
                    if src.count() == 0 or dst.count() == 0:
                        return {"success": False, "action": "drag", "error": "拖拽元素不存在"}
                    try:
                        src.drag_to(dst, timeout=5000)
                    except Exception:
                        # drag_to 在部分自定义滑块上失效，用鼠标轨迹兜底
                        sb = src.bounding_box(); db = dst.bounding_box()
                        if not sb or not db:
                            raise
                        page.mouse.move(sb["x"] + sb["width"]/2, sb["y"] + sb["height"]/2)
                        page.mouse.down()
                        page.mouse.move(db["x"] + db["width"]/2, db["y"] + db["height"]/2, steps=12)
                        page.mouse.up()
                    return {"success": True, "action": "drag", "mode": "playwright",
                            "from": from_selector, "to": to_selector}
                # 坐标拖拽
                page.mouse.move(float(from_x), float(from_y))
                page.mouse.down()
                page.mouse.move(float(to_x), float(to_y), steps=12)
                page.mouse.up()
                return {"success": True, "action": "drag", "mode": "playwright-coords",
                        "from": [from_x, from_y], "to": [to_x, to_y]}
            except Exception as e:
                return {"success": False, "action": "drag", "error": str(e)[:200]}
        # QWebEngine：派发 pointer/mouse 事件序列（部分站点不认，如实标注）
        js = """(function(fs,ts){
            var a=document.querySelector(fs), b=document.querySelector(ts);
            if(!a||!b) return false;
            function fire(el,t){el.dispatchEvent(new MouseEvent(t,{bubbles:true,view:window}));}
            fire(a,'mousedown'); fire(b,'mousemove'); fire(b,'mouseup');
            return true;
        })(%s,%s)""" % (_s(from_selector), _s(to_selector))
        ok = bool(self._eval(page, js))
        return {"success": ok, "action": "drag", "mode": "event-fallback",
                "note": "QWebEngine 事件模拟，自定义滑块可能不生效" if ok else "元素不存在"}

    def _a_network_wait(self, page, url_pattern="", timeout=10000, **kw) -> dict:
        """等待匹配 url_pattern 的网络响应（提交/发布后等 XHR 回来再验证，替代盲等防谎报）。
        Agent 流程是 click→network_wait（响应可能已发生），故先查后台 response 缓存；
        未命中再用 expect_response 等待后续响应。QWebEngine 无网络事件 API，如实返回不支持。"""
        if not url_pattern:
            return {"success": False, "action": "network_wait", "error": "缺少 url_pattern"}
        if hasattr(page, "on"):
            _hook_responses(page)   # 幂等：只挂一次
            # 先看已缓存响应：必须属于上一次动作之后，且状态为 2xx/3xx。
            # 旧实现把历史 4xx/5xx 也当成功，会把失败提交谎报为发布成功。
            for item in reversed(_NET_RESPONSES.get(_page_key(page), [])):
                status = int(item.get("status") or 0)
                if (url_pattern in item["url"] and item.get("seq", 0) > _LAST_ACTION_SEQ
                        and 200 <= status < 400):
                    return {"success": True, "action": "network_wait", "url": item["url"],
                            "status": status, "pattern": url_pattern,
                            "source": "cache"}
        if hasattr(page, "expect_response"):
            try:
                with page.expect_response(lambda r: url_pattern in r.url,
                                          timeout=int(timeout)) as info:
                    resp = info.value
                return {"success": True, "action": "network_wait", "url": resp.url,
                        "status": resp.status, "pattern": url_pattern, "source": "wait"}
            except Exception as e:
                return {"success": False, "action": "network_wait",
                        "error": f"等待响应超时/失败: {str(e)[:160]}"}
        return {"success": False, "action": "network_wait",
                "error": "当前页面后端不支持网络响应监听；请改用 wait(selector/text) 兜底"}

    def _a_evaluate(self, page, script="", **kw) -> dict:
        """JS 兜底：selector 够不着时的最后手段（只读为主）。返回值进 last_extract。
        SYSTEM_PROMPT 已注明：优先常规动作，evaluate 仅兜底。"""
        if not script:
            return {"success": False, "action": "evaluate", "error": "缺少 script"}
        # 兼容两种写法：表达式（document.title）与语句（return document.title）。
        # Playwright page.evaluate 顶层 return 非法，需包成 IIFE 函数。
        js = script.strip()
        if js.startswith("return ") or ("\nreturn " in js) or js.startswith("function"):
            if not js.startswith("function"):
                js = "(()=>{" + js + "})()"
        try:
            val = self._eval(page, js)
            if isinstance(val, (dict, list)):
                text = json.dumps(val, ensure_ascii=False)
            else:
                text = str(val)
            return {"success": True, "action": "evaluate", "value": val, "text": text[:8000]}
        except Exception as e:
            return {"success": False, "action": "evaluate", "error": str(e)[:300]}

    def _a_place_cards(self, page, selector="", limit=30, **kw) -> dict:
        """逐条读取当前页面可见的商家卡片（高德等本地生活站）。

        真人浏览路径：页面已由 Agent 打开并搜索好，本动作只读可见文本，
        不调接口、不批量、不自动拨号、不落盘。无结果如实报。
        """
        try:
            from core import map_places
            js = map_places.extract_card_js(selector=selector, limit=limit)
            val = self._eval(page, js) or {}
            texts = [str(x) for x in (val.get("values") or [])]
            result = map_places.normalize_cards(texts)
            return {
                "success": bool(result.get("ok")),
                "action": "place_cards",
                "count": result.get("count", 0),
                "places": result.get("places", []),
                "skipped_no_phone": result.get("skipped_no_phone", 0),
                "source_url": str(val.get("url") or "")[:300],
                "error": result.get("reason", ""),
            }
        except Exception as e:
            return {"success": False, "action": "place_cards",
                    "error": f"{type(e).__name__}: {str(e)[:200]}"}

    def _a_video_cards(self, page, selector="", limit=30, **kw) -> dict:
        """逐条读取当前页可见的作品卡片（抖音等视频站）。

        真人一页页翻看路径：本动作只读当前可见 DOM 文本，
        不调接口、不读接口响应、不批量、不落盘、不绕过登录/风控。
        互动数字原样提取不换算；读不到如实报。
        """
        try:
            from core import video_cards
            js = video_cards.extract_card_js(selector=selector, limit=limit)
            val = self._eval(page, js) or {}
            texts = [str(x) for x in (val.get("values") or [])]
            result = video_cards.normalize_cards(texts)
            return {
                "success": bool(result.get("ok")),
                "action": "video_cards",
                "count": result.get("count", 0),
                "videos": result.get("videos", []),
                "skipped": result.get("skipped", 0),
                "source_url": str(val.get("url") or "")[:300],
                "error": result.get("reason", ""),
            }
        except Exception as e:
            return {"success": False, "action": "video_cards",
                    "error": f"{type(e).__name__}: {str(e)[:200]}"}

    def on_load(self):
        logger.info("浏览器工具箱 browser_kit 已加载（22 个 action）")
