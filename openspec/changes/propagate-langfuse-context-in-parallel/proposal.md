## Why

当前系统 A 已通过 Langfuse CallbackHandler 采集主 LangGraph trace，但 `execute_strategies`、`compose_fragments` 等节点会把 period 级 LLM 调用放入线程池执行。线程池 worker 没有稳定继承主线程中的 LangChain/Langfuse callback 上下文，导致 Langfuse UI 只能看到节点级 span，看不到这些节点内部的真实 LLM generation。

这个问题已经影响对策略执行和片段组合阶段的成本、耗时与失败定位；先做低侵入上下文传播修复，可以在不改业务节点签名的前提下恢复并发 LLM 调用的 trace 层级。

## What Changes

- 修改统一并发工具 `run_parallel()`，在提交 worker 前为每个 task 单独复制当前 `contextvars` 上下文，并在对应上下文中执行任务。
- 保持现有并发语义：返回结果顺序仍与输入 task 顺序一致，`max_workers <= 1` 或单任务时仍走串行路径。
- 增加并发工具回归测试，验证 worker 能读取主线程设置的 contextvar，且并发结果顺序不变。
- 通过 assembly/slide processing 相关回归测试确认策略执行、片段组合和 slide 处理的并发行为未退化。
- 不在本变更中改造 `invoke_structured_output_with_cache()` 的显式 RunnableConfig 传递，也不设计缓存命中、streaming fallback 或 Gemini repair 的完整 trace 表达。

## Capabilities

### New Capabilities

- `parallel-tracing-context`: 约束项目统一并发执行工具必须传播当前观测上下文，让 LangChain/Langfuse 等基于 `contextvars` 的 tracing 能覆盖 worker 线程中的模型调用。

### Modified Capabilities

- 无。

## Impact

- 影响代码：`src/study_content_opt/providers/parallel.py`。
- 影响测试：新增或扩展 provider 并发工具测试，并运行 assembly/slide processing 中依赖 `run_parallel()` 的回归测试。
- 不影响外部 API、模型请求参数、缓存 key、产物 JSON 协议或前端行为。
- 不新增依赖；使用 Python 标准库 `contextvars`。
