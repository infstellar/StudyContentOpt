## ADDED Requirements

### Requirement: 并发任务继承观测上下文

系统 SHALL 在通过统一并发工具执行 worker task 时，将提交任务时当前线程中的 `contextvars` 上下文传播到对应 worker。

#### Scenario: worker 读取提交时上下文

- **WHEN** 调用方在当前线程设置了 contextvar，并通过统一并发工具提交多个 task
- **THEN** 每个 worker task MUST 能读取到提交时该 contextvar 的值

#### Scenario: 并发 task 使用独立上下文副本

- **WHEN** 统一并发工具把多个 task 提交给线程池并发执行
- **THEN** 系统 MUST 为每个 task 使用独立的 context 副本，避免多个 worker 共享同一个 Context 对象

### Requirement: 并发工具保持既有执行语义

系统 SHALL 在新增上下文传播能力后保持统一并发工具的既有调用契约。

#### Scenario: 结果顺序保持稳定

- **WHEN** 多个 task 以不同耗时完成
- **THEN** 统一并发工具 MUST 按输入 task 顺序返回结果

#### Scenario: 串行路径保持当前线程执行

- **WHEN** `max_workers <= 1` 或 task 数量不超过 1
- **THEN** 统一并发工具 MUST 在当前线程直接执行 task，并保持当前线程上下文可见

### Requirement: Langfuse generation 可挂回并发节点 trace

系统 SHALL 允许依赖 LangChain/Langfuse callback 上下文的并发模型调用挂回其提交时所在的主 pipeline trace。

#### Scenario: 并发节点内部执行模型调用

- **WHEN** 主 pipeline 已启用 Langfuse tracing，并且 `execute_strategies`、`compose_fragments` 或 slide processing 节点通过统一并发工具执行内部模型调用
- **THEN** worker 中的 LangChain 模型调用 MUST 能访问提交时的 callback 上下文，以便 Langfuse 记录对应 generation
