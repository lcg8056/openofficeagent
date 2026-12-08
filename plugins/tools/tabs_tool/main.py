"""
多标签页管理工具 - 跨网页搬运流水线的基石
========================================
让 Agent 能：
  - 列出所有打开的网页标签（标题 + 索引）
  - 新建标签页（可选打开 URL）
  - 切换当前操作的目标标签
  - 关闭标签页

配合 watch_tool（页面监听）+ fill/click/read 等工具，
即可实现"A 页面出新内容 → 复制到 B → 发送 → B 出新结果 → 再搬运"的自动化流水线。
"""

import os
import sys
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


class TabsTool(ToolPlugin):
    """多标签页管理"""

    def __init__(self):
        self.config: dict = {}
        self._main_window = None   # 由 main.py 注入（提供 tab_widget）

    def get_name(self) -> str:
        return "tabs_tool"

    def get_version(self) -> str:
        return "1.0.0"

    def get_description(self) -> str:
        return """
标签页管理工具：管理多个网页标签，让 Agent 在多个网页间穿梭。
- list: 列出所有标签页（索引+标题）
- new: 新建标签页（url 可选）
- switch: 切换到指定索引的标签页（后续操作作用在该页）
- close: 关闭指定索引的标签页
- count: 当前标签页数量
参数: action(必填), index(switch/close用), url(new用)。
适合场景：用户同时打开多个网页（如 A 网页生成内容 → 搬运到 B 网页 → 触发 B 处理）。
"""

    def get_parameters_schema(self) -> dict:
        return {
            "type": "object",
            "properties": {
                "action": {"type": "string", "description": "list/new/switch/close/count",
                           "enum": ["list", "new", "switch", "close", "count"]},
                "index": {"type": "integer", "description": "标签索引（switch/close）"},
                "url": {"type": "string", "description": "新建标签页的 URL"},
                "title": {"type": "string", "description": "新建标签页的显示名（可选）"},
            },
            "required": ["action"],
        }

    def _tabs(self):
        """获取 tab_widget（优先注入，否则从当前 QApplication 查找）"""
        if self._main_window is not None:
            return getattr(self._main_window, "tab_widget", None)
        # 兜底：从 Qt 应用主窗口查找
        try:
            from PyQt6.QtWidgets import QApplication

            app = QApplication.instance()
            for w in app.topLevelWidgets():
                if hasattr(w, "tab_widget"):
                    self._main_window = w
                    return w.tab_widget
        except Exception as e:
            logger.debug(f"查找主窗口失败: {e}")
        return None

    def _sync_active_page(self, widget):
        """切换 UI 标签后同步 Agent 的操作目标，避免"切到 #N 却仍操作旧页"。"""
        mw = self._main_window
        if mw is not None and hasattr(mw, "set_active_browser_page"):
            try:
                mw.set_active_browser_page(widget)
            except Exception as e:
                logger.debug(f"同步活动浏览器页失败: {e}")

    def _list_tabs(self) -> List[Dict]:
        tabs = self._tabs()
        if tabs is None:
            return []
        result = []
        for i in range(tabs.count()):
            widget = tabs.widget(i)
            title = tabs.tabText(i) or "新标签页"
            url = ""
            try:
                url = widget.get_current_url() if hasattr(widget, "get_current_url") else ""
            except Exception:
                pass
            result.append({"index": i, "title": title, "url": url,
                           "current": i == tabs.currentIndex()})
        return result

    def execute(self, page, **kwargs) -> dict:
        action = (kwargs.get("action") or "").strip().lower()
        tabs = self._tabs()

        if action == "list":
            items = self._list_tabs()
            return {"success": True, "tabs": items, "count": len(items),
                    "message": f"共 {len(items)} 个标签页"}

        if tabs is None:
            return {"success": False, "error": "无法访问标签页管理器（需要 GUI 环境）"}

        if action == "count":
            return {"success": True, "count": tabs.count(),
                    "message": f"共 {tabs.count()} 个标签页"}

        if action == "new":
            url = (kwargs.get("url") or "").strip()
            title = (kwargs.get("title") or "").strip()
            try:
                # 🔴 2026-12-08 视频站分流：优先走主窗口统一工厂（视频站用
                # WebView2 Edge 内核，普通页 QWebEngine），保证 Agent 建的
                # 抖音等视频标签页同样可播；主窗口不在时回退直建 QWebEngine。
                mw = self._main_window
                factory = getattr(mw, "_make_browser_page", None) if mw is not None else None

                # 复用主窗口会话创建逻辑
                session_id = "default"
                profile = None
                if mw is not None and hasattr(mw, "session_manager"):
                    sel = getattr(mw, "session_selector", None)
                    session_id = sel.currentText() if sel and sel.currentText() else "default"
                    profile = mw.session_manager.create_profile(session_id)

                if callable(factory):
                    new_page = factory(url or None)
                else:
                    from core.browser_engine import BrowserEngine
                    # 🔴 BrowserEngine.__init__ 只接受 (parent, profile)：旧版多传
                    # session_id 必然 TypeError，new 从未真正建出标签页。
                    new_page = BrowserEngine(profile=profile)
                new_page.session_id = session_id
                # 权限人工闸门：主窗口提供 handler 就注入；缺失时引擎自身
                # fail-closed（无 handler 即拒绝），不静默放行。
                wire = getattr(mw, "_wire_browser_permissions", None)
                if callable(wire):
                    try:
                        wire(new_page)
                    except Exception:
                        pass
                if url:
                    new_page.navigate(url)
                idx = tabs.addTab(new_page, title or "新标签页")
                tabs.setCurrentIndex(idx)
                self._sync_active_page(new_page)
                if self._main_window is not None:
                    new_page.loadFinished.connect(
                        lambda ok, i=idx, p=new_page: tabs.setTabText(
                            i, (p.get_page_title() or "新标签页")[:20]))
                return {"success": True, "index": idx, "url": url,
                        "message": f"已新建标签页 #{idx}" + (f"：{url}" if url else "")}
            except Exception as e:
                return {"success": False, "error": f"新建标签页失败: {str(e)[:120]}"}

        if action == "switch":
            try:
                idx = int(kwargs.get("index", -1))
            except (TypeError, ValueError):
                return {"success": False, "error": "index 必须为整数"}
            if 0 <= idx < tabs.count():
                tabs.setCurrentIndex(idx)
                w = tabs.widget(idx)
                self._sync_active_page(w)
                url = ""
                try:
                    url = w.get_current_url() if hasattr(w, "get_current_url") else ""
                except Exception:
                    pass
                return {"success": True, "index": idx, "url": url,
                        "message": f"已切换到标签页 #{idx}（{tabs.tabText(idx)}）"}
            return {"success": False, "error": f"标签页 #{idx} 不存在（共 {tabs.count()} 个）"}

        if action == "close":
            try:
                idx = int(kwargs.get("index", -1))
            except (TypeError, ValueError):
                return {"success": False, "error": "index 必须为整数"}
            if 0 <= idx < tabs.count() and tabs.count() > 1:
                title = tabs.tabText(idx)
                w = tabs.widget(idx)
                tabs.removeTab(idx)
                if w is not None:
                    w.deleteLater()
                return {"success": True, "message": f"已关闭标签页 #{idx}（{title}）"}
            return {"success": False, "error": f"无法关闭 #{idx}（索引无效或只剩一个标签）"}

        return {"success": False, "error": f"未知操作: {action}（应为 list/new/switch/close/count）"}

    def on_load(self):
        logger.info("多标签页工具已加载（Agent 可在多网页间穿梭）")
