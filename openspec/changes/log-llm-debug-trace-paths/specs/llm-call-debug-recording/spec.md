## ADDED Requirements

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
