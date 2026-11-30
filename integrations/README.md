# OOA 开源项目集成层

## 核心原则

**不把开源项目源码 clone 进 OOA 仓库。** 理由：
1. 许可证冲突（MIT/Apache 可闭源商用，AGPL/自定义许可不可）
2. 依赖地狱（每个项目几百个包，版本互相冲突——已踩过 openai 2.16/3.60 的坑）
3. 升级困难（上游更新无法同步）

正确做法：**注册表 + 适配器 + 服务对接**。外部项目独立部署，OOA 通过统一接口调用。

## 许可证分级（2026-11-30 核实）

| 级别 | 项目 | 许可 | 处理方式 |
|---|---|---|---|
| ✅ 可商用集成 | QwenPaw / Langflow / AiToEarn / AIWriteX / xhs_ai_publisher / postiz-cheap / Easel / LiveTalking | MIT / Apache-2.0 | 可纳入，须保留版权声明 |
| ⚠️ 受限 | FastGPT / Mautic | NOASSERTION | 仅远程 API 调用，或买商业授权 |
| ❌ 排除 | n8n / Dify | Fair-code / 自定义 | 禁止用于对外多租户，已用 Langflow + 自研后台替代 |

**商用模式闸门**：`IntegrationRegistry(commercial_mode=True)` 会拒绝注册受限项目，调用时也会二次校验。

## 文件结构

```
integrations/
├── catalog.json          # 12 个项目清单（许可证/星标/用途/集成方式）
├── base.py               # 适配器基类 + 商用安全闸门
├── registry.py           # 注册中心（注册/调用/健康检查/统计）
├── service_adapters.py   # HTTP 服务适配器（AIWriteX / postiz-cheap）
└── README.md
```

## 用法

```python
from integrations.registry import IntegrationRegistry
from integrations.service_adapters import AIWriteXAdapter

reg = IntegrationRegistry(commercial_mode=True)   # 对外卖钱模式
reg.register(AIWriteXAdapter("aiwritex", {"base_url": "http://127.0.0.1:8766"}))

reg.summary()          # 目录统计
reg.health_all()       # 全部集成健康检查
reg.invoke("aiwritex", "generate", topic="...")   # 统一调用
```

## 下一步

1. 按需部署外部服务（AIWriteX / postiz-cheap / AiToEarn 各有 Docker 或 Python 启动方式）
2. 为 QwenPaw（备选大脑）、Langflow（工作流）、AiToEarn（多平台分发）补适配器
3. 多租户后台通过注册中心的开关控制每个租户可用哪些集成
4. 每次调用走 DeepSeek 网关计量，按租户计费
