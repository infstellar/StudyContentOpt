## ADDED Requirements

### Requirement: 主 pipeline 可写入 Langfuse trace

系统 SHALL 在 `study-content-opt run` 执行系统 A 主 LangGraph 时，通过 Langfuse 官方 LangChain/LangGraph CallbackHandler 写入 trace。

#### Scenario: 启用 Langfuse tracing 后执行主图

- **WHEN** Langfuse tracing 已启用且凭据可由运行环境读取，并且 CLI 即将调用系统 A 主图
- **THEN** 系统 MUST 使用包含 Langfuse CallbackHandler 的 LangChain config 调用 `graph.invoke`

#### Scenario: 未启用 Langfuse tracing

- **WHEN** Langfuse tracing 未启用
- **THEN** 系统 MUST 保持现有主图执行行为，不创建 Langfuse CallbackHandler，也不要求 Langfuse SDK 或凭据存在

### Requirement: Trace 属性可用于定位课程运行

系统 SHALL 为主 pipeline trace 提供稳定、低敏的 trace 属性，用于在 Langfuse UI 中定位一次课程运行。

#### Scenario: 构造 trace metadata

- **WHEN** 系统构造 Langfuse invoke config
- **THEN** metadata MUST 包含运行环境、课程缓存 key、输入文件路径、输出目录、默认文本模型和视觉模型信息

#### Scenario: 构造 trace session 和 tags

- **WHEN** 系统构造 Langfuse invoke config
- **THEN** config MUST 包含以课程缓存 key 为基础的 session 信息，并包含 `study-content-opt`、`system-a`、`cli` 和环境标签

#### Scenario: 避免额外写入敏感内容

- **WHEN** 系统写入 Langfuse metadata 或 tags
- **THEN** 系统 MUST NOT 额外写入 API key、字幕正文、slide 图片内容或完整 prompt

### Requirement: Langfuse 故障不阻断 pipeline

系统 SHALL 在 Langfuse SDK 缺失、凭据缺失、初始化失败或 flush 失败时安全降级，保证主 pipeline 的成功或失败仍由业务处理结果决定。

#### Scenario: Langfuse 初始化失败

- **WHEN** 系统尝试初始化 Langfuse CallbackHandler 时发生异常
- **THEN** 系统 MUST 记录清晰日志并继续使用无 Langfuse callback 的 config 执行主图

#### Scenario: Langfuse flush 失败

- **WHEN** CLI 主流程结束前 flush Langfuse 客户端发生异常
- **THEN** 系统 MUST 记录 warning，并且 MUST NOT 覆盖主 pipeline 的原始退出状态

### Requirement: 短生命周期 CLI 会刷新 Langfuse 队列

系统 SHALL 在 `study-content-opt run` 成功或失败退出前刷新 Langfuse SDK 后台队列，降低 trace 丢失概率。

#### Scenario: 主图执行成功后刷新

- **WHEN** 主图执行成功并返回最终状态
- **THEN** CLI MUST 在退出前调用 Langfuse flush 或 shutdown helper

#### Scenario: 主图执行失败后刷新

- **WHEN** 主图执行抛出业务异常
- **THEN** CLI MUST 在重新抛出该异常前调用 Langfuse flush 或 shutdown helper

### Requirement: 测试覆盖 tracing 开关和降级语义

系统 SHALL 提供自动化测试覆盖 Langfuse tracing 的启用、禁用、失败降级和刷新行为。

#### Scenario: 测试启用后注入 callback

- **WHEN** 测试环境模拟 Langfuse tracing 启用
- **THEN** 测试 MUST 断言 CLI 调用主图时传入了包含 callbacks 的 config

#### Scenario: 测试禁用后保持旧行为

- **WHEN** 测试环境模拟 Langfuse tracing 禁用
- **THEN** 测试 MUST 断言 CLI 不要求 Langfuse SDK 初始化，并且主图仍按原状态执行
