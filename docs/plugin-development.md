# 插件开发指南

Open Office Agent 采用**一切皆插件**架构：浏览器、工具、技能、LLM 适配、UI 扩展全部是插件。
写一个插件只需 3 个文件，无需改主程序，重启（或热加载）即生效。

## 插件目录结构

```
plugins/
├── tools/          # 工具插件（Agent 可调用的动作）
│   └── my_tool/
│       ├── plugin.json
│       └── main.py
├── skills/         # 技能包（组合多个工具完成复杂任务）
├── llm/            # LLM 适配器
└── ui/             # UI 扩展
```

## 最小工具插件示例

### 1. `plugin.json` — 插件元数据

```json
{
    "name": "my_tool",
    "version": "1.0.0",
    "type": "tool",
    "description": "我的工具：把文本保存到文件",
    "entry_point": "main.py:MyTool"
}
```

| 字段 | 说明 |
|---|---|
| `name` | 插件唯一 ID（小写下划线） |
| `type` | `tool` / `skill` / `llm` / `ui` |
| `description` | 会写入 Agent 提示词，务必写清楚能力与适用场景 |
| `entry_point` | `文件路径:类名` |

### 2. `main.py` — 插件实现

```python
from sdk.plugin_base import ToolPlugin


class MyTool(ToolPlugin):
    """示例工具：把文本保存到文件"""

    def get_name(self) -> str:
        return "my_tool"

    def get_version(self) -> str:
        return "1.0.0"

    def get_description(self) -> str:
        return ("把文本保存到本地文件。参数: file_path(路径), content(内容)。"
                "适合 Agent 需要落盘结果时调用。")

    def execute(self, page, **kwargs):
        file_path = kwargs.get("file_path", "")
        content = kwargs.get("content", "")
        if not file_path:
            return {"success": False, "error": "缺少 file_path"}
        with open(file_path, "w", encoding="utf-8") as f:
            f.write(content)
        return {"success": True, "message": f"已保存到 {file_path}", "path": file_path}
```

### 3. 放置并加载

```bash
# 放入 plugins/tools/my_tool/
# 方式一：重启应用自动发现
# 方式二：运行时热加载
```

```python
from core.plugin_manager import PluginManager

pm = PluginManager()
pm.load_plugin("plugins/tools/my_tool")
```

## 插件基类一览

`SDK 源码`：`sdk/plugin_base.py`

| 基类 | 用途 | 关键方法 |
|---|---|---|
| `BasePlugin` | 所有插件基类 | `get_name()` `get_version()` `get_description()` `configure(config)` |
| `ToolPlugin` | 工具（Agent 动作） | `execute(page, **kwargs)` |
| `LLMAdapterPlugin` | LLM 适配 | `chat(messages)` `is_available()` |
| `SkillPlugin` | 技能包 | `run(page, **kwargs)` |
| `UIExtensionPlugin` | UI 扩展 | `create_widget(parent)` |

## 工具命名与注册

工具名由类名自动推导：`type(tool).__name__.lower().replace("tool", "")`
（如 `FileSystemTool` → `filesystem`）。Agent 启动时注册全部工具并注入提示词。

## 数据与权限

- **配置注入**：`self.config` 在 `configure()` 后可用（偏好/凭据/用户目录等由主程序注入）
- **文件沙箱**：默认仅可写工作目录，敏感操作需显式授权
- **用户隔离**：多用户时每个用户的目录、凭据、记忆相互隔离

## 技能包示例

技能包组合多个工具完成复杂流程：

```python
from sdk.plugin_base import SkillPlugin


class BaiduSearchSkill(SkillPlugin):
    def get_name(self):
        return "skill_baidu_search"

    def run(self, page, **kwargs):
        # 组合 search_tool + file_system 等
        ...
```

## 发布到插件市场

```bash
# 1. 打包插件目录为 zip（根目录含 plugin.json + main.py）
# 2. 上传（本地默认开放模式；线上需管理令牌）
curl -X POST http://127.0.0.1:8765/api/plugins \
     -H "Content-Type: application/zip" \
     -H "X-Filename: my_tool.zip" \
     -H "X-Author: yourname" \
     --data-binary @my_tool.zip
```

上传后进入**待审核**状态，管理员审核通过后对市场可见。

## 调试技巧

- 日志：`loguru`（`logger.info / debug / success`）
- 插件加载失败时查看主程序日志中的 `PluginManager` 报错
- 用 `--check` 模式跑 `installer/setup_environment.py` 确认依赖环境

## 完整示例参考

内置 45+ 插件即是最好教材：

- `plugins/tools/` — 41 个工具（`file_system`、`search_tool`、`knowledge_tool`…）
- `plugins/skills/` — 3 个技能包
- `plugins/llm/` — llm_adapter 多 Provider 适配

详见 [内置插件清单](plugins.md)。
