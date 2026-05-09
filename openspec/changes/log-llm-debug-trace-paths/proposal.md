## Why

当 LLM-B 组合或其它结构化模型调用发生语义校验失败时，系统已经会写出包含原始请求与返回值的 debug trace，但日志没有直接标明该 JSON 文件位置。排查人员需要手动在 `.cache/llm_debug/` 下按时间和 operation 猜测文件，定位成本高且容易找错请求。

## What Changes

- 在真实 provider 调用产生 debug trace 时，把 trace JSON 路径纳入相关日志上下文。
- 对结构化响应业务语义校验失败的日志，明确输出 `debug_trace_path`，方便直接打开原始请求和原始返回。
- 对真实路由失败、fallback 切换等 provider 层警告日志同步补充 `debug_trace_path`，保证同一次高层调用能从任一关键失败日志定位 trace。
- 不改变 trace 文件内容格式、缓存命中行为或最终业务异常类型。

## Capabilities

### New Capabilities

### Modified Capabilities
- `llm-call-debug-recording`: 调试记录能力新增“关键失败日志必须指向对应 debug trace JSON 路径”的可观测性要求。

## Impact

- 影响 `src/study_content_opt/providers/llm_cache.py` 的 provider 层日志字段。
- 影响 LLM cache/debug 相关测试，新增语义校验失败日志包含 trace 路径的覆盖。
- 不影响外部 API、产物 JSON 协议或模型调用参数。
