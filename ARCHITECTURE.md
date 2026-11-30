# OOA 轻量本地一体化架构（2026-11-30 定稿）

## 一、核心决策：不做重型外部服务部署

**砍掉 AiToEarn 完整部署。** 原因：它是 16 个 Docker 容器（MongoDB 副本集 + Redis + RustFS + AI 服务 + 后端 + 前端 + Nginx），要求终端用户装 Docker、配数据库。这违反商业模式三原则：

1. 用户本地安装就能用 —— 没人愿意为自动化工具装一套数据库集群
2. 少用外部 API —— 它的发布能力依赖官方 aitoearn.cn 服务
3. 低部署成本 —— 16 容器 = 运维噩梦

**替代方案**：OOA 用浏览器自动化登录各平台 Web 端操作，不需要平台 API。这是最初"浏览器即操作系统"的思路，也是差异化卖点。

## 二、用户装了什么

一个安装包 `OOA-Setup-x.x.x.exe`，双击安装，安装器自动完成：
- GUI 主窗口（PyQt6）
- Chromium 内核（Playwright）
- 50 个内置插件（已全绿）
- 本地模型 Ollama（按硬件推荐 1.5b/3b/7b/14b，ModelScope 国内镜像加速）
- 本地 SQLite 数据库（零数据库部署）

用户不需要装 Docker、不需要装数据库、不需要配 API（除非要用云端增强）。

## 三、钱怎么赚（统一网关）

`gateway/llm_gateway.py` 是商业核心：

| 能力 | 实现 |
|---|---|
| Key 不泄露 | DeepSeek Key 只存服务端 config.json，租户只拿 tenant_id |
| 按量计费 | 每次云端调用记 prompt_tokens + completion_tokens，从租户额度扣 |
| 加价续租 | `topup(tenant_id, tokens)` 加额度，价格由你定 |
| 总开关 | `set_all_enabled(False)` 一键停全部；`set_tenant_enabled` 停单个 |
| 本地优先省钱 | 简单任务（点击/填表/读取）走本地 Ollama，0 费用；复杂任务才走 DeepSeek |
| 零外部数据库 | SQLite 本地文件 `data/gateway.db` |

已验证：建租户 → 真实调用扣 41 token → 停用后拒绝调用 → 用量可查。

## 四、平台发布（浏览器自动化）

`gateway/publish_skill.py`：

- 支持小红书/抖音/公众号/快手/B站/视频号 6 个平台 Web 端
- 每个平台独立持久化 profile（`data/browser_profiles/`），一次登录后续复用
- **默认人工确认闸**：`confirm=True` 只填内容不点最终发布（防平台风控）
- 走已验证的 Playwright 直驱路径，不依赖 browser-use 的 daemon（那个在当前环境起不来）

## 五、外部开源项目怎么用

`integrations/` 只做注册表 + 适配器，**不 clone 源码**。12 个项目里 8 个 MIT/Apache 可商用、2 个受限仅 API、2 个排除。外部服务独立部署，不进安装包。

## 六、卖钱时要说清的

1. **本地模型免费但弱**：1.5b 只能做简单任务，复杂任务要 DeepSeek（你的成本）
2. **DeepSeek 条款**：Key 不能共享/暴露，必须是"软件服务"而非"转卖 API"；要承担内容审核、AI 标识、算法备案义务
3. **平台风控**：浏览器自动发布有被限制风险，默认人工确认；别宣传"无人值守批量发"
4. **微信个人号**：不做协议登录/群控（违规），走企业微信官方 API

## 七、当前状态

- ✅ 核心引擎恢复（50 插件全绿）
- ✅ GUI 冒烟通过
- ✅ 真实浏览器闭环（DeepSeek 决策 → 点击 → 结果）
- ✅ 统一网关 + 计量 + 总开关
- ✅ 浏览器发布技能（6 平台）
- ⚠️ 本地模型未装（用户安装包会自动装）
- ⚠️ browser-use daemon 环境未通（已绕开，用 Playwright 直驱）
