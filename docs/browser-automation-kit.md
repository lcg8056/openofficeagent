# 浏览器自动化组件手册

面向"自动 AI 浏览器"：用户说一句自然语言，系统自动识别网页、操作元素、完成任务。

## 一、已内置的浏览器动作

自然语言服务（`agent_service.py`）当前支持以下动作，LLM 会根据任务自动选择：

| 动作 | 用途 | 典型场景 |
|---|---|---|
| `navigate` | 打开网址 | "打开某网站" |
| `click` | 点击元素 | "点提交按钮" |
| `fill` | 填输入框 | "在搜索框输入xx" |
| `select` | 下拉框选值 | "选择城市上海" |
| `press` | 按键（Enter/Tab） | "回车提交" |
| `scroll` | 滚动页面 | "往下翻找更多" |
| `wait` | 等待元素出现 | "等加载完成后继续" |
| `back` | 返回上一页 | "回到上一页" |
| `extract` | 提取单个元素文本 | "告诉我标题写什么" |
| `extract_all` | 批量结构化提取 | "采集所有商品标题和价格" |
| `content` | 提取干净正文/Markdown/元数据 | "总结这篇文章" |
| `fill_form` | 一次填完整个表单 | "报名表填写" |
| `login` | 一步登录（填账号密码+提交） | "登录后台" |
| `iframe` | 操作 iframe 内页面 | "读取内嵌表格内容" |
| `dialog` | 预设弹窗处理（自动确认） | "确认对话框" |
| `upload` | 文件上传 | "上传简历" |
| `read` / `done` | 读取页面 / 结束回答 | 所有任务的收尾 |

## 二、组件实现位置

- **动作执行层**：`run_headless.py` 的 `SYSTEM_PROMPT` 与动作分发，负责把 LLM 决策转成浏览器操作。
- **工具箱插件**：`plugins/tools/browser_kit/`，一个插件暴露 15 个 action，全部通过页面内 JS 执行，兼容 Playwright（headless）与 QWebEngine（GUI）。
- **页面适配层**：`core/browser_engine.py` 补齐了 `goto/click/fill/evaluate/click/select_option/check/hover/screenshot/scroll_to` 等方法，让原有插件在 GUI 里也能跑。

## 三、用户怎么用

```bash
# 单次任务
python agent_service.py run --no-gateway "打开xx网站，搜索yy，回答第一条结果"

# HTTP 服务（后台常驻）
python agent_service.py serve --port 8765
# 提交任务：POST /task  {"task":"...", "no_gateway":true}
# 查询结果：GET  /task/<task_id>
```

## 四、扩展新组件

1. 在 `plugins/tools/browser_kit/main.py` 增加 `_a_<动作名>` 方法；
2. 在 `run_headless.py` 的 `SYSTEM_PROMPT` 增加动作说明，并在动作分发处加分支；
3. 在 `private-state/kit_test_page.html` 加测试元素，用真实浏览器验证；
4. 跑 `python tools/align_guard/align_guard.py check-public --root H:/ooa` 确认无敏感信息。

## 五、验证记录

在 `private-state/kit_test_page.html` 上实测（Playwright 真浏览器）：

- `inspect / fill / select / check / click / table / extract / iframe / wait / screenshot / scroll` 11 个 action 全部成功。
- 自然语言端到端：
  - "用 iframe 动作读取框架文字" → 3 步收敛，正确回答"iframe 内容 / 点我"。
  - "用 login 动作登录并回答 msg" → 4 步收敛，正确回答"登录:王经理"。
