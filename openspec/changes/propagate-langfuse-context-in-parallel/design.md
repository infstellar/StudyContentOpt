## Context

系统 A 的主流程通过 LangGraph 执行，并在 CLI 入口把 Langfuse CallbackHandler 放入 LangChain config。顺序执行的节点可以依赖 LangChain 当前上下文把 generation 挂到主 trace 下，但 assembly 和 slide processing 中的 period/slide 级工作会通过 `providers.parallel.run_parallel()` 放入 `ThreadPoolExecutor`。

`run_parallel()` 是当前同步节点使用并发的统一入口。它会保证返回结果与 task 输入顺序一致，但目前只把 callable 直接提交给线程池，没有传播主线程中的 `contextvars`。LangChain/LangGraph 的 runnable config 和 Langfuse callback 上下文依赖这类上下文机制，因此 worker 线程里的模型调用会脱离父 trace。

## Goals / Non-Goals

**Goals:**

- 让 `run_parallel()` 的 worker task 能读取提交时主线程中的 `contextvars` 上下文。
- 保持 `run_parallel()` 的既有 API、结果顺序和异常传播行为。
- 支持 LangChain/Langfuse callback 上下文覆盖 `execute_strategies`、`compose_fragments`、slide understanding/alignment 等并发任务。
- 用轻量单元测试验证 contextvar 传播和结果顺序。

**Non-Goals:**

- 不改造业务节点的函数签名，不要求调用方显式传递 LangChain config。
- 不在本变更中给 `invoke_structured_output_with_cache()` 增加 `run_name=operation_name`。
- 不设计缓存命中、OpenAI streaming fallback、Gemini local repair 等非标准路径的完整 Langfuse 观测表达。
- 不改变并发度配置、线程池类型、缓存 key 或模型请求参数。

## Decisions

1. 在 `run_parallel()` 内集中传播 `contextvars`。

   每个 task 提交前调用一次 `contextvars.copy_context()`，并在线程池中执行 `context.run(task)`。这样所有现有调用方都自动获得上下文传播能力，不需要 assembly、slide processing 或策略类逐个改签名。

   备选方案是在各业务节点手动传递 LangChain RunnableConfig，但这会让 provider、策略和 composition 层暴露 tracing 细节，改动面更大，也更容易遗漏并发路径。

2. 每个 task 使用独立 Context 副本。

   Python 的 Context 不适合作为同一个对象同时进入多个线程。`run_parallel()` 必须为每个 task 创建独立副本，而不是创建一个共享 context 后复用。

   备选方案是只在 `executor.submit()` 外层复制一次 context；该方案在多 worker 并发执行时有上下文重入风险。

3. 串行路径保持简单直接。

   当 `max_workers <= 1` 或 task 数量不超过 1 时，仍在当前线程直接执行 task。当前线程天然保留上下文，额外 `copy_context()` 没有收益，也会让行为更难理解。

4. 测试优先放在 provider 并发工具层。

   新增专门测试覆盖 contextvar 传播、每个 task 独立读取上下文和结果顺序。assembly 与 slide processing 的现有并发测试继续作为回归验证，避免为了 Langfuse 细节构造沉重的端到端真实模型调用。

## Risks / Trade-offs

- [Risk] context 副本会复制提交时的上下文值，task 启动后主线程对 contextvar 的更新不会反映到 worker。→ 这是 `copy_context()` 的预期语义；并发任务应绑定提交时的 trace 上下文。
- [Risk] 某些 contextvar 值本身引用可变对象，多个 worker 仍可能共享该对象。→ 本变更只负责传播上下文引用，不改变对象线程安全；当前目标是 LangChain/Langfuse callback 上下文可见。
- [Risk] 真实 Langfuse UI 仍可能显示业务 operation 名不足。→ 最小修法只恢复 generation 挂载；operation 级命名属于后续完整修法。
- [Risk] 缓存命中不会产生新的 LLM generation。→ 这是缓存路径的既有行为，不由本变更处理。

## Migration Plan

无需数据迁移。部署后，新的并发模型调用会在提交时继承当前 tracing 上下文。历史 Langfuse trace 不会回填。

回滚时移除 `run_parallel()` 中的 context 复制包装即可，调用方 API 不变。

## Open Questions

暂无。
