## 1. 日志路径注入

- [x] 1.1 为 LLM debug trace session 增加稳定的 trace path 读取 helper。
- [x] 1.2 在语义校验失败日志中输出 `debug_trace_path`。
- [x] 1.3 在真实 provider route failure 与视觉 fallback 切换日志中输出 `debug_trace_path`。

## 2. 回归测试

- [x] 2.1 增加语义校验失败时日志包含 `debug_trace_path` 且路径指向 trace JSON 的测试。
- [x] 2.2 增加真实 provider route failure 日志包含 `debug_trace_path` 的测试或扩展现有 fallback 测试。
- [x] 2.3 运行 LLM cache 相关 pytest，确认 debug trace 与缓存行为未回退。
