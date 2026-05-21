## Context

provider 层已经通过 `llm_debug_recording_enabled` 默认写出 `.cache/llm_debug/<operation_name>/<invocation_id>.json`，trace 内包含调用级 metadata、每次真实 provider 尝试的 `request_payload`、原始返回或异常负载，以及最终结果摘要。

当前缺口是日志与 trace 文件之间没有直接连接。以 LLM-B composition 空 sections 为例，日志会记录语义校验失败、period composition failed 和最终拒绝渲染，但排查人员必须手动在 debug 目录中寻找对应 JSON。由于同一 operation 可能并行产生多份 trace，靠时间戳猜测不可靠。

## Goals / Non-Goals

**Goals:**
- 在真实调用相关失败日志里输出本次高层调用的 `debug_trace_path`。
- 覆盖业务语义校验失败场景，例如 LLM-B 返回 `{"sections": []}`。
- 保持现有 debug trace 文件内容和落盘目录不变。
- 保持关闭 debug recording 时的行为不变，不额外写文件，日志字段可为空或缺失。

**Non-Goals:**
- 不调整 LLM-B 空输出时是否重试、是否 fallback 或是否机械降级。
- 不改变缓存 key、缓存文件结构或 cache hit 行为。
- 不把 trace 路径写入最终学习材料产物或前端 API。

## Decisions

1. 在 provider 层集中注入 `debug_trace_path`。

   `invoke_structured_output_with_cache()` 创建 trace session 时已经知道最终 JSON 路径，因此由 `llm_cache.py` 在相关日志里统一携带该路径。这样 assembly、segmentation、slide processing 等调用方无需感知 debug trace 的目录结构。

   备选方案是把 trace path 通过异常向上抛给 assembly 层再记录，但这会污染业务异常类型，并迫使每个调用方处理 provider 调试细节。

2. 优先覆盖语义校验失败日志。

   `_validate_structured_response()` 是 provider 成功返回后进入业务 validator 的统一入口。这里最接近“原始请求可用、原始返回也可用，但业务不可接受”的失败点，因此日志必须带 `debug_trace_path`。这正好覆盖 LLM-B 空 sections 的场景。

3. route failure 日志同步带 trace path。

   真实 route 抛异常、OpenAI/Gemini 修复路径失败、视觉 fallback 切换等日志也属于需要定位原始请求的场景。只要 trace session 存在，这些关键 provider 层日志都应输出同一个 `debug_trace_path`。

4. 路径字段指向完整 trace JSON，而不是拆分 request-only JSON。

   当前 trace JSON 已包含原始请求、原始返回、异常负载和最终摘要。复用该文件能避免新增文件格式和写入时序，同时让排查者看到完整调用链。

## Risks / Trade-offs

- [Risk] 语义校验失败时日志先于 trace 最终落盘出现，排查人员立刻打开文件可能短暂不存在。→ 该路径是最终写入路径；异常收尾会在同一调用中写出 trace，测试覆盖失败路径最终落盘。
- [Risk] debug recording 关闭时没有路径可输出。→ 这是显式配置选择，日志仍保留原错误信息，不改变调用行为。
- [Risk] 日志中暴露本地 `.cache` 路径。→ 现有日志已经输出 cache_path、output_dir 等本地路径，本次保持同一可观测性级别。

## Migration Plan

无需数据迁移。部署后新发生的真实调用失败日志会带 `debug_trace_path`；历史日志不会回填。

回滚时移除新增日志字段即可，不影响 debug trace 文件读取。

## Open Questions

暂无。
