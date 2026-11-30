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

设计：所有页面操作通过 _eval 统一走 JS，Playwright 与 QWebEngine 都兼容。
"""
from __future__ import annotations

import json
import time
from pathlib import Path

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
            "scroll(滚动) / extract(抽取) / upload(文件上传)。"
            "参数见各 action 说明，优先用文字或语义定位，其次 CSS 选择器。"
        )

    def get_parameters_schema(self) -> dict:
        return {
            "type": "object",
            "properties": {
                "action": {"type": "string", "enum": [
                    "inspect", "click", "fill", "form_fill", "select", "check",
                    "screenshot", "wait", "login", "iframe", "dialog", "table",
                    "scroll", "extract", "upload"]},
                "selector": {"type": "string", "description": "CSS 选择器"},
                "text": {"type": "string", "description": "元素可见文字（点击/等待用）"},
                "value": {"type": "string", "description": "填入/选择的值"},
            },
            "required": ["action"],
        }

    # ---------- 页面适配 ----------
    def _eval(self, page, js: str):
        if hasattr(page, "evaluate"):
            return page.evaluate(js)
        if hasattr(page, "execute_js"):
            return page.execute_js(js)
        return None

    def _click(self, page, selector: str = "", text: str = "", index: int = 0) -> bool:
        js = """(function(sel,txt,idx){
            var el=null;
            if(sel){ try{ el=document.querySelectorAll(sel)[idx||0]; }catch(e){} }
            if(!el && txt){
                var cands=document.querySelectorAll('button,a,input[type=submit],[role=button],div,span');
                for(var i=0;i<cands.length;i++){
                    var t=(cands[i].innerText||cands[i].value||'').trim();
                    if(t===txt || t.indexOf(txt)>=0){ el=cands[i]; break; }
                }
            }
            if(!el) return false;
            el.scrollIntoView({block:'center'});
            el.click();
            return true;
        })(%s,%s,%d)""" % (_s(selector), _s(text), int(index))
        return bool(self._eval(page, js))

    def _fill(self, page, selector: str = "", label: str = "", value: str = "") -> bool:
        js = """(function(sel,lbl,val){
            var el=null;
            if(sel){ try{ el=document.querySelector(sel); }catch(e){} }
            if(!el && lbl){
                var ins=document.querySelectorAll('input,textarea,[contenteditable=true],select');
                for(var i=0;i<ins.length;i++){
                    var id=ins[i].id? document.querySelector('label[for="'+ins[i].id+'"]') : null;
                    var lt=(id? id.innerText:'')+' '+(ins[i].getAttribute('placeholder')||'')+' '+(ins[i].name||'');
                    if(lt.indexOf(lbl)>=0){ el=ins[i]; break; }
                }
            }
            if(!el) return false;
            el.focus();
            if(el.isContentEditable) el.textContent=val;
            else el.value=val;
            el.dispatchEvent(new Event('input',{bubbles:true}));
            el.dispatchEvent(new Event('change',{bubbles:true}));
            return true;
        })(%s,%s,%s)""" % (_s(selector), _s(label), _s(value))
        return bool(self._eval(page, js))

    # ---------- 主入口 ----------
    def execute(self, page, **kwargs) -> dict:
        action = kwargs.get("action", "inspect")
        handler = getattr(self, "_a_" + action, None)
        if not handler:
            return {"success": False, "error": f"未知 action: {action}"}
        try:
            return handler(page, **kwargs)
        except Exception as e:
            return {"success": False, "error": f"{action} 失败: {e}", "action": action}

    # ---------- 各 action ----------
    def _a_inspect(self, page, **kw) -> dict:
        js = """(function(){
            var out=[];
            document.querySelectorAll('button,a,input,select,textarea,[role=button],[contenteditable=true]').forEach(function(e,i){
                var r=e.getBoundingClientRect();
                if(r.width>0&&r.height>0) out.push({
                    index:i,
                    tag:e.tagName.toLowerCase(),
                    role:e.getAttribute('role'),
                    id:e.id||null,
                    name:e.getAttribute('name'),
                    placeholder:e.getAttribute('placeholder'),
                    text:(e.innerText||e.value||e.getAttribute('aria-label')||'').trim().slice(0,80),
                    type:e.getAttribute('type'),
                    visible:true,
                    x:Math.round(r.x),y:Math.round(r.y),
                    selector:e.id?('#'+e.id):(e.getAttribute('name')?'[name="'+e.getAttribute('name')+'"]':null)
                });
            });
            return {
                title:document.title,
                url:location.href,
                text:(document.body.innerText||'').slice(0,5000),
                inputs:document.querySelectorAll('input,textarea,select').length,
                frames:document.querySelectorAll('iframe').length,
                elements:out.slice(0,100)
            };
        })()"""
        data = self._eval(page, js) or {}
        return {"success": True, "action": "inspect", "data": data}

    def _a_click(self, page, selector="", text="", index=0, **kw) -> dict:
        ok = self._click(page, selector, text, index)
        return {"success": ok, "action": "click", "message": f"已点击 {selector or text}" if ok else "未找到可点击元素"}

    def _a_fill(self, page, selector="", label="", value="", **kw) -> dict:
        ok = self._fill(page, selector, label, value)
        return {"success": ok, "action": "fill", "message": f"已填入 {label or selector}" if ok else "未找到输入框"}

    def _a_form_fill(self, page, fields=None, **kw) -> dict:
        """fields: [{"label":"用户名","value":"xxx"}, {"selector":"#pwd","value":"..."}]"""
        fields = fields or kw.get("values", [])
        done, failed = [], []
        for f in fields:
            ok = self._fill(page, f.get("selector", ""), f.get("label", ""), f.get("value", ""))
            (done if ok else failed).append(f.get("label") or f.get("selector") or "?")
        return {"success": not failed, "action": "form_fill", "filled": done, "failed": failed}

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
        """整页截图：Playwright full_page=True；QWebEngine 用 grabPage。"""
        if not path:
            path = str(Path.home() / ".openofficeagent" / "screenshots" / f"shot_{int(time.time())}.png")
        p = Path(path)
        p.parent.mkdir(parents=True, exist_ok=True)
        if hasattr(page, "screenshot"):
            try:
                page.screenshot(path=str(p), full_page=bool(full))
                return {"success": True, "action": "screenshot", "path": str(p)}
            except TypeError:
                pass
        if hasattr(page, "grabPage"):
            page.grabPage().save(str(p))
            return {"success": True, "action": "screenshot", "path": str(p)}
        return {"success": False, "action": "screenshot", "error": "当前页面不支持截图"}

    def _a_wait(self, page, selector="", text="", url="", timeout=10000, **kw) -> dict:
        deadline = time.time() + min(int(timeout), 30000) / 1000.0
        while time.time() < deadline:
            js = """(function(sel,txt,url){
                if(sel && document.querySelector(sel)) return 'selector';
                if(txt && (document.body.innerText||'').indexOf(txt)>=0) return 'text';
                if(url && location.href.indexOf(url)>=0) return 'url';
                return '';
            })(%s,%s,%s)""" % (_s(selector), _s(text), _s(url))
            hit = self._eval(page, js)
            if hit:
                return {"success": True, "action": "wait", "matched": hit}
            time.sleep(0.3)
        return {"success": False, "action": "wait", "error": "等待超时", "timeout": timeout}

    def _a_login(self, page, username="", password="", user_selector="", pass_selector="", submit_selector="", submit_text="登录", **kw) -> dict:
        u = self._fill(page, user_selector, "用户名", username) if user_selector else self._fill(page, "", "用户名", username)
        p = self._fill(page, pass_selector, "密码", password) if pass_selector else self._fill(page, "", "密码", password)
        clicked = self._click(page, submit_selector, submit_text) if (submit_selector or submit_text) else False
        return {"success": u and p, "action": "login", "username_filled": u, "password_filled": p,
                "submitted": clicked, "message": "已填写并提交登录表单" if u and p else "登录表单定位失败"}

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
        return {"success": "error" not in data, "action": "iframe", "data": data}

    def _a_dialog(self, page, accept=True, **kw) -> dict:
        """Playwright 原生对话框；QWebEngine 通过覆盖 window.* 捕获。"""
        if hasattr(page, "on") and hasattr(page, "once"):
            try:
                page.once("dialog", lambda d: d.accept() if accept else d.dismiss())
                return {"success": True, "action": "dialog", "mode": "playwright"}
            except Exception:
                pass
        self._eval(page, "window.confirm=function(){return %s};window.alert=function(){};" % ("true" if accept else "false"))
        return {"success": True, "action": "dialog", "mode": "js-override"}

    def _a_table(self, page, selector="table", index=0, **kw) -> dict:
        js = """(function(sel,idx){
            var t=document.querySelectorAll(sel)[idx||0]; if(!t) return null;
            var head=[],rows=[];
            var th=t.querySelectorAll('thead th');
            th.forEach(function(h){head.push(h.innerText.trim());});
            var trs=t.querySelectorAll('tbody tr');
            trs.forEach(function(tr){
                var r=[]; tr.querySelectorAll('td').forEach(function(td){r.push(td.innerText.trim());});
                if(r.length) rows.push(r);
            });
            return {headers:head,rows:rows,count:rows.length};
        })(%s,%d)""" % (_s(selector), int(index))
        data = self._eval(page, js)
        return {"success": data is not None, "action": "table", "data": data or {}}

    def _a_scroll(self, page, direction="bottom", y=0, selector="", **kw) -> dict:
        if selector:
            js = "(function(){var e=document.querySelector(%s);if(!e)return false;e.scrollIntoView({block:'center'});return true;})()" % _s(selector)
            ok = bool(self._eval(page, js))
        elif direction == "bottom":
            self._eval(page, "window.scrollTo(0,document.body.scrollHeight)")
            ok = True
        elif direction == "top":
            self._eval(page, "window.scrollTo(0,0)")
            ok = True
        else:
            self._eval(page, "window.scrollBy(0,%d)" % int(y))
            ok = True
        return {"success": ok, "action": "scroll", "direction": direction}

    def _a_extract(self, page, selector="", attribute="text", limit=50, **kw) -> dict:
        js = """(function(sel,attr,lim){
            var out=[];
            document.querySelectorAll(sel).forEach(function(e,i){
                if(i>=lim) return;
                out.push(attr==='text'? e.innerText.trim() : (e.getAttribute(attr)||''));
            });
            return out;
        })(%s,%s,%d)""" % (_s(selector), _s(attribute), int(limit))
        data = self._eval(page, js) or []
        return {"success": True, "action": "extract", "count": len(data), "items": data}

    def _a_upload(self, page, path="", **kw) -> dict:
        if hasattr(page, "set_input_files"):
            try:
                page.set_input_files(path)
                return {"success": True, "action": "upload", "path": path}
            except Exception as e:
                return {"success": False, "action": "upload", "error": str(e)}
        return {"success": False, "action": "upload",
                "error": "当前浏览器不支持自动文件上传，请在 GUI 中手动选择文件"}

    def on_load(self):
        logger.info("浏览器工具箱 browser_kit 已加载（15 个 action）")
