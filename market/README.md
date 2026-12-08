# 🛒 智办 插件市场服务端

基于 **Python 标准库**（`http.server`）实现的插件市场服务端，零额外依赖。
任何人可运行本服务托管插件，用户可在浏览器「🛒 市场」窗口或 `core/plugin_manager.py` 中浏览/搜索/安装插件。

## 快速开始

### 1. 启动市场服务端

```bash
python -m market.cli serve --port 8765
# 或
python market/server.py --port 8765 --token <你的管理令牌>
```

启动后：
- 浏览器访问 `http://localhost:8765` 查看插件列表页
- 数据默认存储在 `market/data/`（`metadata.json` + `packages/*.zip`）

### 2. 打包并发布插件

```bash
# 打包插件目录（生成 plugins/tools/click_tool_v1.0.0.zip）
python -m market.cli build plugins/tools/click_tool -o out

# 发布到市场（zip 或目录均可）
python -m market.cli publish out/click_tool_v1.0.0.zip --url http://localhost:8765
python -m market.cli publish plugins/tools/fill_tool --url http://localhost:8765  # 目录自动打包
```

### 3. 管理市场

```bash
python -m market.cli list    --url http://localhost:8765   # 插件列表
python -m market.cli search  python --url http://localhost:8765
python -m market.cli top     --limit 10 --url http://localhost:8765
python -m market.cli delete  click_tool --url http://localhost:8765
```

### 4. 应用内使用

在 `config.json` 中把 `market_url` 改为 `http://localhost:8765`，
然后在浏览器「🛒 市场」窗口中搜索/安装插件，或直接调用：

```python
from core.plugin_manager import PluginManager
pm = PluginManager(plugins_dir="./plugins", config_dir="./config",
                   market_url="http://localhost:8765")
pm.install_plugin("click_tool")   # 自动下载、解压、加载
```

## API 规范

| 方法 | 路径 | 说明 |
|---|---|---|
| GET | `/api/plugins` | 插件列表 |
| GET | `/api/plugins/{id}` | 插件详情（最新版） |
| GET | `/api/plugins/{id}/versions` | 版本列表 |
| GET | `/api/plugins/{id}/download` | 下载最新版 zip |
| GET | `/api/plugins/{id}/{version}` | 指定版本详情 |
| GET | `/api/plugins/{id}/{version}/download` | 下载指定版本 zip |
| GET | `/api/plugins/{id}/{version}/icon` | 插件图标 |
| GET | `/api/search?q=&type=&category=&page=&per_page=` | 搜索 |
| GET | `/api/categories` | 分类（插件类型） |
| GET | `/api/top?limit=` | 热门插件 |
| POST | `/api/plugins` | 发布插件（body 为 zip 原始字节） |
| POST | `/api/plugins/{id}/rate` | 评分 `{"rating": 4.5}` |
| DELETE | `/api/plugins/{id}` | 删除插件 |

## 插件包格式

```
<name>_v<version>.zip
├── plugin.json          # 清单文件（必须，含 name/version/type/entry_point 等）
├── main.py              # 插件代码
├── README.md            # 说明（可选）
├── icon.png             # 图标（可选）
├── requirements.txt     # 依赖（可选）
└── resources/           # 资源文件（可选）
```

## 开发说明

- `market/store.py` — 存储层：元数据持久化（`metadata.json`）、zip 包管理、版本/搜索/评分/下载计数
- `market/server.py` — HTTP 服务：REST API + HTML 首页
- `market/builder.py` — 插件打包器（目录 → 市场 zip）
- `market/cli.py` — 命令行入口（serve/build/publish/list/delete/search/top）

安全提醒：本服务端未实现鉴权，仅适合内网/个人使用；公网部署请自行加反向代理与鉴权。
