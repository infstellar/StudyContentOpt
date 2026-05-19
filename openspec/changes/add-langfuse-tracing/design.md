## Context

项目当前使用 LangGraph 编排系统 A 主流程，并通过 LangChain 模型客户端完成结构化 LLM/VLM 调用。Phoenix 适配代码已经移除，本地 Langfuse Docker 服务与项目 `.env` 中的 Langfuse 凭据已由开发者准备好。

Langfuse 官方 skill 与当前文档推荐在 Python LangChain/LangGraph 项目中使用 `langfuse.langchain.CallbackHandler`，并在 `invoke(..., config={"callbacks": [...]})` 中注入 handler。该方式能复用 LangChain 回调机制自动采集模型名、token usage、generation 类型和 LangGraph 层级，比手写 OpenTelemetry 或手动 span 更贴合当前代码结构。

## Goals / Non-Goals

**Goals:**

- 为 `study-content-opt run` 主 pipeline 添加 Langfuse tracing。
- 在 trace 中保留可过滤的 `session_id`、tags、运行环境、输入文件路径摘要和课程缓存 key。
- 缺少 Langfuse SDK、缺少凭据或 Langfuse 初始化失败时，主流程必须继续执行并输出清晰日志。
- CLI 这类短生命周期进程必须在成功或失败退出前 flush/shutdown Langfuse 客户端。
- 测试覆盖启用、禁用、初始化失败和 flush 行为。

**Non-Goals:**

- 不引入 OpenTelemetry exporter。
- 不恢复 Phoenix 或兼容 Phoenix 配置。
- 不把 prompts、datasets、scores 或用户反馈迁移进 Langfuse。
- 不接入 WebApp 文本润色调用；文本润色不经过系统 A 主图，本变更明确不为它添加 Langfuse tracing。
- 不在第一阶段改造 System B 里的独立 `model.invoke()` 调用；它不经过系统 A 主图，需要后续独立设计。
- 不在仓库中提交真实 Langfuse API key。

## Decisions

### 使用 LangChain/LangGraph CallbackHandler 作为首选接入点

在 `src/study_content_opt/cli.py` 的 `graph.invoke(initial_state)` 处传入 `config`，由新 helper 返回 `{"callbacks": [handler], "metadata": ..., "tags": ..., "run_name": ...}` 或空配置。

选择原因：

- 官方文档推荐 LangChain/LangGraph 使用 `from langfuse.langchain import CallbackHandler`。
- 当前系统 A 的所有子图都挂在同一个 LangGraph 主图下，入口集中。
- CallbackHandler 会自动识别 generation、模型名和 token usage，减少手动记录成本。

备选方案：

- 手写 `@observe` 或 span：可以记录更多自定义业务阶段，但第一阶段更容易重复 LangGraph 已有层级，且更容易误记录敏感输入。
- OpenTelemetry exporter：适合已有 OTEL 管线或跨服务分布式追踪；当前用户明确希望避免 OTEL 路径。

### 新增独立 `langfuse_tracing.py`

新增模块负责延迟导入 Langfuse、检查配置、构建 invoke config 和刷新客户端。CLI 只依赖该模块暴露的少量函数，避免把 Langfuse import、异常处理和 metadata 细节塞进命令入口。

建议接口：

- `build_langfuse_invoke_config(settings, *, transcript, slides, output_dir, course_cache_key, logger) -> dict[str, object]`
- `flush_langfuse_traces(logger) -> None`

模块内必须使用中文 docstring，解释为什么延迟 import：避免在 `.env` 加载前初始化 Langfuse，也让未安装 SDK 的开发环境能安全降级。

### 配置读取以本地 `.env` 为准

用户已经在 `.env` 配好 Langfuse 环境变量。实现侧只需要增加非敏感配置读取和开关，例如：

- `SCO_LANGFUSE_TRACING_ENABLED=true`
- 标准 Langfuse 变量：`LANGFUSE_PUBLIC_KEY`、`LANGFUSE_SECRET_KEY`、`LANGFUSE_HOST` 或 `LANGFUSE_BASE_URL`

由于 `AppSettings` 当前只读取 `SCO_` 前缀变量，是否把标准 Langfuse 变量映射进 `AppSettings` 应以“代码是否需要判断启用状态”为准。最小实现可以只增加 `SCO_LANGFUSE_TRACING_ENABLED`，让 Langfuse SDK 自行读取标准变量。

### Trace 属性采用低敏 metadata

metadata 中只放路径字符串、文件是否存在、课程缓存 key、运行环境、模型名、输出目录等调试信息，不放 transcript 内容、slide 图片内容、API key 或完整 prompt。session 使用 `course_cache_key`，tags 使用 `study-content-opt`、`system-a`、`cli`、`env:<app_env>`。

这样可以让 Langfuse UI 按课程或环境过滤，同时避免把原始课程材料额外复制到 trace metadata。

### Flush 放在 finally 中

CLI 运行是短生命周期脚本，Langfuse SDK 会后台批量发送事件。`run` 命令应在 `try/except/finally` 中执行主图，并在 `finally` 调用 flush/shutdown helper。flush 自身失败只记录 warning，不覆盖原始 pipeline 成功或失败状态。

## Risks / Trade-offs

- LangChain 回调传播不覆盖某些直接 `model.invoke()` 调用 → 第一阶段只覆盖系统 A 主图；文本润色明确不接入，System B 如后续需要观测再单独设计。
- trace 可能包含 prompt/input/output → 使用官方 CallbackHandler 会采集 LangChain 调用信息；本变更不额外把完整业务输入写入 metadata。若后续发现 UI 中信息过多，再引入 Langfuse masking 或采样策略。
- Langfuse 服务不可用导致启动或 flush 报错 → tracing helper 捕获初始化和 flush 异常，只写日志，不阻断主流程。
- 依赖版本变动 → 使用当前官方文档推荐的最新 `langfuse` SDK；测试通过 monkeypatch 隔离 SDK 细节，降低未来升级对业务测试的影响。

## Migration Plan

1. 添加 `langfuse` 依赖并更新锁文件。
2. 新增 `langfuse_tracing.py`，默认在未启用或配置不可用时返回空 invoke config。
3. 修改 CLI 主流程，把 returned config 传入 `graph.invoke()`，并在 finally 中 flush。
4. 增加测试覆盖成功注入 callback、禁用时无 config、初始化失败安全降级和 flush 调用。
5. 运行 targeted pytest/ruff。

回滚策略：移除 `graph.invoke(..., config=...)` 的调用参数和新增 helper import，即可回到无 Langfuse tracing 的行为；依赖可后续清理。

## Open Questions

- 是否需要把 Langfuse trace id 打印到 CLI 输出或日志中，方便从本地运行跳转到 UI？这里的 trace id 指 Langfuse 为每次 trace 分配的唯一标识。官方文档提到可以读取 `CallbackHandler.last_trace_id`，但也提示复用 handler 或并发场景需要谨慎；因此第一阶段先不打印 trace id，改用 session、tags 和运行时间在 UI 中定位。
- 是否需要对 `system_b` 的直接模型调用单独接入 Langfuse？这应在主 pipeline trace 验证可用后再决定。
