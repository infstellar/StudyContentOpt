# llm-call-debug-recording Specification

## Purpose
TBD - created by archiving change add-raw-llm-call-recording. Update Purpose after archive.
## Requirements
### Requirement: 系统必须默认启用原始 LLM 调试记录，并支持按配置关闭
系统 MUST 提供独立配置项控制 provider 层原始 LLM/VLM 调试记录是否启用，以及调试文件的输出子目录。该能力 MUST 默认启用，并把调试 trace 写入 `.cache/llm_debug/` 或其等价的配置化目录；当该能力被显式关闭时，系统 MUST 保持当前调用行为不变，不得额外写入原始请求/返回值调试文件。

#### Scenario: 默认配置下真实调用会写入 `.cache/llm_debug/`
- **WHEN** `invoke_structured_output_with_cache()` 在默认配置下执行真实模型调用
- **THEN** 系统必须在 `.cache/llm_debug/<operation_name>/` 下写入对应的调试 trace 文件

#### Scenario: 调试记录显式关闭时不产生原始调用 trace
- **WHEN** `invoke_structured_output_with_cache()` 执行真实模型调用且调试记录开关被显式关闭
- **THEN** 系统不得额外写入包含原始请求或原始返回值的调试 trace 文件

### Requirement: 每次高层调用必须输出一份包含完整尝试链路的调试 trace
当调试记录开启且一次 `invoke_structured_output_with_cache()` 内部发生了真实 provider 调用时，系统 MUST 为这次高层调用写出恰好一份调试 trace。该 trace MUST 以有序方式记录本次调用内的真实尝试事件，并包含调用级元数据与最终结果摘要。

#### Scenario: 单路由成功调用生成单份 trace
- **WHEN** 一次结构化调用在首条路由上成功返回
- **THEN** 系统必须写出一份 trace，并在其中记录本次高层调用的元数据、至少一个成功事件和最终返回摘要

#### Scenario: 主路由失败后 fallback 成功仍生成同一份 trace
- **WHEN** 一次高层调用先在主路由失败，随后在 fallback 路由成功
- **THEN** 系统必须把主路由失败事件和 fallback 成功事件按顺序写入同一份 trace，而不是拆分成多个彼此独立的调试文件

### Requirement: 调试 trace 必须记录原始请求、原始返回值或失败负载及关键元数据
系统 MUST 在每个真实尝试事件中记录用于发起调用的原始请求载荷、原始 provider 返回值或失败异常负载，以及足以定位问题的元数据。元数据 MUST 至少包括 `operation_name`、`model_role`、`provider`、`model`、`route_index`、`route_count`、`credential_source`、阶段标识和耗时；对于最终结果，trace MUST 记录本次调用最终是成功、失败还是通过恢复路径返回。

#### Scenario: 结构化调用成功时记录原始请求和原始返回
- **WHEN** `with_structured_output(...).invoke(...)` 成功返回一个可被 schema 校验的结果
- **THEN** 对应 trace 事件必须保存本次原始 `invoke_input`、原始模型返回值和该事件的关键元数据

#### Scenario: 调用失败时记录异常与可恢复负载
- **WHEN** 结构化调用抛出异常，且异常对象中包含 `llm_output` 或等价可恢复原始负载
- **THEN** 对应 trace 事件必须记录异常类型、错误消息和该原始负载，而不得只留下最终失败结论

### Requirement: OpenAI streaming fallback 与 Gemini 修复路径必须留下可追踪事件
系统 MUST 在 OpenAI streaming structured fallback、Gemini 原始 `invoke()` 修复、Gemini 第二次 structured 尝试等恢复路径发生时，为每一次真实恢复尝试记录独立事件，并在 trace 中明确标记其阶段名称、输入和输出。若某条恢复路径产出了最终返回结果，trace MUST 明确标记该结果来自恢复路径。

#### Scenario: OpenAI streaming fallback 被记录为独立事件
- **WHEN** 原生 structured 调用失败后，系统改走 OpenAI `responses.create(..., stream=True)` 兼容路径并成功恢复
- **THEN** trace 中必须存在一条独立的 streaming fallback 事件，记录其输入、收集到的原始输出文本以及“本次结果来自 streaming fallback”的结论

#### Scenario: Gemini 原始修复路径被记录为独立事件
- **WHEN** Gemini 首次 structured 调用失败后，系统通过原始 `raw_model.invoke()` 或第二次 structured 尝试恢复出可用结果
- **THEN** trace 中必须记录对应恢复事件的原始输入、原始返回值和恢复阶段标识，并在最终摘要中标明命中的恢复策略

### Requirement: 调试 trace 必须是稳定可写的 JSON 文档
系统 MUST 把调试 trace 写成稳定、可直接读取的 JSON 文档。对于 `BaseModel`、`BaseMessage`、异常对象、bytes 或其他非原生 JSON 类型，系统 MUST 采用稳定的调试序列化规则，保证文件可写、结构可读，且不得因为单个原始对象不可直接序列化而导致整个 trace 丢失。

#### Scenario: 非 JSON 原生对象仍能被稳定写入 trace
- **WHEN** 原始请求或原始返回值中包含 `BaseMessage`、`BaseModel`、异常对象或 bytes
- **THEN** 系统必须将这些对象转换为稳定的 JSON 友好表示后写入 trace，并保证整份 trace 文件成功落盘

#### Scenario: cache hit 不伪造原始调用事件
- **WHEN** 一次请求直接命中现有缓存而未发生新的 provider 调用
- **THEN** 系统不得为了调试 trace 伪造新的原始请求/返回事件

### Requirement: 关键 LLM 调用失败日志必须指向调试 trace
当调试记录开启且一次真实 provider 调用已经创建 debug trace session 时，系统 MUST 在 provider 层关键失败日志中输出对应 trace JSON 文件路径。该路径 MUST 指向包含原始请求、原始返回或异常负载的完整 trace 文件，字段名 MUST 稳定为 `debug_trace_path`。

#### Scenario: 业务语义校验失败日志包含 trace 路径
- **WHEN** `invoke_structured_output_with_cache()` 的真实模型调用返回了可被 schema 解析但无法通过 `response_validator` 的结果
- **THEN** 系统 MUST 在 “Structured response failed semantic validation” 日志中记录 `debug_trace_path`
- **AND** 该路径对应的 trace JSON MUST 包含本次调用的原始请求和原始返回

#### Scenario: provider 路由失败日志包含 trace 路径
- **WHEN** `invoke_structured_output_with_cache()` 的某条真实 provider 路由抛出异常
- **THEN** 系统 MUST 在 route failure 警告日志中记录 `debug_trace_path`

#### Scenario: 关闭调试记录时不强制输出 trace 路径
- **WHEN** LLM debug recording 被显式关闭
- **THEN** 系统 MUST 保持现有调用和日志行为，不得为了输出路径而额外创建 trace 文件

