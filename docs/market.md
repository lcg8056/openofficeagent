# 插件市场

插件市场是一个**零依赖 HTTP 服务**（Python 标准库实现），提供插件搜索、上传、审核、下载统计与评分聚合。
默认随应用本地运行（`127.0.0.1:8765`），`config.json` 中 `market_url` 可指向线上市场。

## 启动

```bash
python market/server.py --port 8765 --token <你的管理令牌>
```

- `--token`：管理令牌（上传直接通过审核 / 审核 / 删除用），**必填**——
  未配置时服务端拒绝启动（fail-closed，D4 安全止血），并给出明确引导
- 也可通过环境变量 `MARKET_ADMIN_TOKEN` 配置

## API 总览

| 方法 | 路径 | 说明 |
|---|---|---|
| GET | `/api/plugins?status=approved` | 插件列表（默认只显示已审核） |
| GET | `/api/plugins/{id}` | 插件详情 |
| GET | `/api/plugins/{id}/versions` | 版本列表 |
| GET | `/api/plugins/{id}/{version}/download` | 下载（计数 +1，未审核 404） |
| GET | `/api/plugins/{id}/{version}/icon` | 插件图标 |
| GET | `/api/plugins/{id}/ratings` | 评分详情（平均 / 人数 / 星级分布） |
| GET | `/api/search?q=&type=&category=&page=&status=` | 搜索 |
| GET | `/api/categories` | 分类 |
| GET | `/api/top?limit=` | 热门榜（下载量/评分） |
| GET | `/api/stats?days=30` | **市场统计**（总量 / 趋势 / 热门榜 / 待审核数） |
| POST | `/api/plugins` | **上传插件**（zip 原始字节或 multipart/file） |
| POST | `/api/plugins/{id}/rate` | 评分 `{"rating": 4.5, "user_id": "u1"}` |
| POST | `/api/plugins/{id}/review` | **审核** `{"status": "approved"}`（需管理令牌） |
| DELETE | `/api/plugins/{id}` | 删除（需管理令牌） |

## 上传插件

```bash
# 方式一：zip 原始字节
curl -X POST http://127.0.0.1:8765/api/plugins \
     -H "Content-Type: application/zip" \
     -H "X-Filename: my_tool.zip" \
     -H "X-Author: yourname" \
     --data-binary @my_tool.zip

# 方式二：multipart/form-data（浏览器上传表单适用）
curl -X POST http://127.0.0.1:8765/api/plugins \
     -F "file=@my_tool.zip"
```

- 新上传默认 `status=pending`（**待审核**），审核通过前不对市场可见、不可下载
- 携带管理令牌 `X-API-Token: xxx` 上传则直达 `approved`
- 响应示例：

```json
{
  "success": true,
  "message": "插件 my_tool v1.0.0 发布成功",
  "status": "pending",
  "plugin": { "id": "my_tool", "version": "1.0.0", "...": "..." }
}
```

## 审核插件

```bash
curl -X POST http://127.0.0.1:8765/api/plugins/my_tool/review \
     -H "Content-Type: application/json" \
     -H "X-API-Token: xxx" \
     -d '{"status": "approved", "reviewer": "admin"}'
```

状态流转：`pending`（待审核）→ `approved`（通过，对外可见）/ `rejected`（拒绝）。

## 下载统计

每次下载自动 `+1`，并按日期记录，聚合接口：

```bash
curl http://127.0.0.1:8765/api/stats?days=30
```

```json
{
  "total_plugins": 12,
  "total_downloads": 3456,
  "total_ratings": 89,
  "avg_rating": 4.3,
  "downloads_trend": [ { "date": "2025-01-01", "downloads": 23 }, "..." ],
  "top_downloads": [ "..." ],
  "top_rated": [ "..." ],
  "pending_count": 2
}
```

## 用户评分聚合

```bash
curl -X POST http://127.0.0.1:8765/api/plugins/my_tool/rate \
     -H "Content-Type: application/json" \
     -d '{"rating": 5, "user_id": "alice"}'
```

- 评分 1–5 分，`user_id` 提供时**按用户去重**（重复评分覆盖旧值）
- 详情接口返回星级分布：

```bash
curl http://127.0.0.1:8765/api/plugins/my_tool/ratings
```

```json
{
  "id": "my_tool",
  "rating": 4.5,
  "rating_count": 12,
  "distribution": { "1": 0, "2": 1, "3": 1, "4": 4, "5": 6 }
}
```

## 客户端集成（智办 内置）

主程序通过 `config.json` 的 `market_url` 连接市场，插件市场界面支持：

- 搜索 / 分类筛选 / 热门榜
- 一键安装 / 卸载
- 查看评分、下载量、审核状态

## 数据目录

```
market/data/
├── metadata.json    # 全部插件元数据（含审核状态、评分、下载统计）
└── packages/        # 插件 zip 包
```
