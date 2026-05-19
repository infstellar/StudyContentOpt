## Why

项目已经移除 Phoenix 适配层，并完成本地 Langfuse 服务部署；当前主流程缺少统一的 Langfuse tracing 接入，难以在 Langfuse UI 中查看 LangGraph 阶段、LLM 调用、失败重试和耗时分布。

现在接入 Langfuse 可以把后续结构化输出、路由 fallback、缓存命中等调试工作放进同一个观测体系，并避免继续维护 Phoenix 风格的临时适配代码。

## What Changes

- 新增 Langfuse tracing 能力，基于官方 LangChain/LangGraph `CallbackHandler` 接入主 pipeline。
- 在 CLI 主流程执行 `graph.invoke()` 时注入 Langfuse callbacks、trace metadata、tags 和 session 信息。
- 新增轻量 tracing helper，负责延迟初始化 Langfuse、缺失配置时安全降级、短生命周期 CLI 结束前 flush。
- 读取本地 `.env` 中已配置的 Langfuse 环境变量，不在代码或文档中写入真实密钥。
- 更新依赖、示例配置和测试，确保未启用 Langfuse 时现有行为不变。

## Capabilities

### New Capabilities

- `langfuse-tracing`: 通过 Langfuse 采集主 pipeline 的 LangGraph 与 LLM 调用观测数据，并提供安全降级与刷新语义。

### Modified Capabilities

- 无。

## Impact

- 代码：`src/study_content_opt/cli.py`、`src/study_content_opt/config.py`、新增 `src/study_content_opt/langfuse_tracing.py`，以及相关测试。
- 依赖：新增 Python `langfuse` SDK，继续使用现有 LangChain/LangGraph 依赖。
- 配置：复用 `.env` 中已有 Langfuse 环境变量；可增加非敏感开关或示例注释，但不提交真实凭据。
- 运行：CLI 短任务完成或失败时需要 flush/shutdown，避免 trace 因后台队列未发送而丢失。
- 非目标：本变更不引入 OpenTelemetry exporter，不迁移 prompts/datasets，不接入 WebApp 文本润色，也不在第一阶段为用户反馈打分或构建自定义 dashboard。
