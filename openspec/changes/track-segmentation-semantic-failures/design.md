## Context

当前项目已经有两类与 LLM 调用相关的排障材料：

1. provider 层的 `.cache/llm_debug/<operation_name>/*.json`，适合排查一次真实调用内部发生了什么；
2. segmentation 节点日志与最近新增的业务级重试 warning，适合即时观察单次运行。

但这两者都不适合回答“最近几天这个问题有多频繁、主要集中在哪类失败、最终恢复率是多少”这类趋势问题。`llm_debug` 过于重，且面向单次调用；普通日志又不稳定，难以离线分析。我们需要一条更轻量、面向事件统计的记录链路，把每次语义失败都沉淀成可搜索、可汇总的结构化样本。

## Goals / Non-Goals

**Goals:**
- 记录 segmentation 中每一次语义校验失败事件，只要失败发生过就记一条，包括重试过程中出现但最终恢复的失败。
- 让事件记录足以支撑几天后的离线分析，至少能看到失败次数、恢复率、错误类型分布、操作分布和课程上下文分布。
- 尽量复用现有 debug trace 和配置体系，但避免把完整原始 payload 再复制一份。
- 保持运行时改动局限在 segmentation 相关路径，不改变现有 period/chunk 结果协议。
- 预留未来扩展到其它 LLM/VLM 调用失败记录的空间，但不在本次变更中真正接入其它调用点。

**Non-Goals:**
- 不在本次变更里建设 Web 看板或长期监控平台。
- 不把每次失败的完整 prompt、原始模型返回和大体积 trace 再写一份副本。
- 不在本次变更里直接实现新的 prompt 优化、模型切换或启发式修复策略。
- 不要求跨所有 LLM 调用统一接入；本次仅覆盖 segmentation 语义失败场景。

## Decisions

### 决策一：采用“每次失败一条轻量事件文件”，而不是在现有 `llm_debug` 上二次解析

推荐为每次语义失败单独落一条 JSON 事件，路径类似：

- `.cache/llm_failure_events/segmentation/YYYY-MM-DD/<event-id>.json`

其中 `event-id` 可由纳秒时间戳、进程号、操作名和尝试序号组成。这样做的原因是：

- 单事件文件天然适合“只要发生就记下来”，不依赖进程内共享追加器；
- 写入可以沿用原子替换策略，避免并发下 JSONL 追加互相覆盖；
- 后续汇总脚本只需扫描日期目录即可；
- 和 `llm_debug` 的职责分离明确，前者看趋势，后者看单次原始细节；
- 顶层目录使用更通用的 `llm_failure_events`，并在其下按调用域分命名空间，后续如果要接入 `assembly`、`slide_processing` 或其它 provider 级失败事件，不需要迁移已有 segmentation 数据。

备选方案：
- 直接解析 `.cache/llm_debug` 生成统计。优点是无需新增记录；缺点是体积大、字段重、重试失败不一定有统一可统计口径。
- 使用按日 JSONL 账本。优点是便于 grep；缺点是并发追加更脆弱，需要额外锁策略。

### 决策二：事件内容只保留“分析足够”的上下文，并尽量引用现有 trace

每条事件建议至少记录：

- `occurred_at`
- `operation_name`：`period_segmentation` / `chunk_segmentation`
- `attempt` 与 `total_attempts`
- `final_outcome`：`recovered` / `terminal_failure`
- `error_type` 与归一化后的 `error_code`
- `error_message`
- `provider` / `model` / `credential_source`
- `failure_scope`：例如 `segmentation`
- `failure_kind`：例如 `semantic_validation`
- `course_cache_key`、`transcript_path`
- `period_id`（chunk 场景）
- `subtitle_count`、`candidate_count`
- `segmentation_invocation_id` 或可关联的 trace 标识（若 provider 层容易拿到）

这里刻意不重复保存完整 prompt 和原始结构化响应，因为这些内容已经更适合放在 `llm_debug`。事件账本的目的，是让我们几天后先能量化问题，再按需回查对应 trace。`failure_scope` / `failure_kind` 这类字段则是为未来其它调用失败接入预留的统一维度，首版虽然只会写出 `segmentation` + `semantic_validation`，但不把 schema 设计死成只认 segmentation。

备选方案：
- 完整复制 prompt/response。优点是单文件自足；缺点是磁盘体积和敏感内容暴露风险都会明显上升。
- 只记录错误文案。优点是实现最轻；缺点是无法按课程、period、模型或字幕规模定位模式。

### 决策三：从 segmentation 层显式传入课程上下文，而不是只在底层记录操作名

现有 `segment_periods_with_llm()` / `segment_single_period_chunks_with_llm()` 只收到字幕、候选边界和配置，拿不到课程级识别信息。为了让后续分析能回答“是不是某门课或某类 transcript 特别容易出问题”，建议在 `nodes.py` 到 `llm_segmentation.py` 之间增加一个轻量上下文对象，至少包含：

- `course_cache_key`
- `transcript_path`
- `period_id`（局部 chunk 切分时）

这样记录逻辑仍然放在 segmentation 层，但所需分析维度来自图状态，而不是依赖底层 provider 推断。

备选方案：
- 不记录课程上下文。优点是改动更小；缺点是几天后只能看到总量，看不出是否集中在某些输入。

### 决策三点五：首版接线保持 segmentation 专用，但 helper 与 schema 采用“通用骨架 + 域特有扩展”的方式

为了满足“现在先不实现其它调用”的边界，本次不把 assembly、slide_processing 或 provider 通用失败全部接入。但建议从一开始就把记录 helper 的接口设计成：

- 通用字段：时间戳、操作名、错误分类、尝试号、模型路由、trace 关联标识
- 域特有上下文字段：由 segmentation 首版提供，例如 `period_id`、`subtitle_count`

这样后续新增其它调用域时，只需要新增自己的上下文字段映射，不用重命名目录、改旧事件 schema 或推翻汇总脚本。

备选方案：
- 先做完全 segmentation 专用的 schema，未来再重构。优点是首版实现更短；缺点是二期很可能要做字段迁移和脚本兼容。

### 决策四：把“重试中的失败”与“最终终止失败”明确区分

用户明确要求“只要发生，重试时错误也算”，所以记录口径必须是“事件级”而不是“任务最终是否失败”。因此每次可重试的语义校验失败都要先写事件，再决定是否继续重试。为了避免后续分析误读，事件里需要同时包含：

- 本次失败发生时的尝试号
- 当前操作的总重试预算
- 最终结果状态

推荐做法是：

- 失败发生时先写一条事件，初始 `final_outcome="pending_retry"`；
- 当该操作后续成功或最终失败时，再在同一事件文件中补全/覆盖为 `recovered` 或 `terminal_failure`；
- 如果实现上更简单，也可以在最终写入时一次性落盘，但前提是要保留中间失败的每次事件。

备选方案：
- 只在最终失败时写一条总结。优点是实现简单；缺点是不符合“重试中的错误也算”。

### 决策五：提供一个离线汇总脚本，输出“几天后决策”真正需要的视角

仅有原始事件还不够，proposal 里建议同步提供一个轻量汇总脚本，例如：

- `scripts/summarize_segmentation_semantic_failures.py`

它至少支持：

- 按日期范围扫描事件目录
- 输出总失败事件数、去重后的调用数、恢复率
- 按 `operation_name` / `error_code` / `model` / `course_cache_key` 聚合 Top N
- 可选输出 CSV 或 Markdown 摘要，方便直接贴进后续讨论

这样几天后我们不需要手工 `rg` 一堆 JSON，再临时统计。

备选方案：
- 暂不提供脚本，只手工 grep JSON。优点是首版更快；缺点是几天后分析成本会重新转嫁给人。

## Risks / Trade-offs

- [风险] 新增事件文件会让 `.cache` 下的小文件数量增加  
  → Mitigation：只记录轻量字段，按日期分目录，并提供后续清理/归档策略。
- [风险] 如果课程上下文没接对，后续统计会缺少最有价值的维度  
  → Mitigation：把 `course_cache_key` / `transcript_path` 明确纳入节点到 LLM 分段层的上下文契约，并写测试覆盖。
- [风险] 若同时记录完整 payload，会造成体积膨胀和重复存储  
  → Mitigation：事件账本只保留轻量上下文，原始排障细节继续依赖 `.cache/llm_debug`。
- [风险] “最终恢复”与“最终失败”语义不清，后续分析可能重复统计  
  → Mitigation：在事件 schema 中明确区分 `attempt_outcome` 与 `final_outcome`，汇总脚本分别统计事件数和调用级恢复率。

## Migration Plan

1. 在配置中增加 segmentation 语义失败记录开关与输出目录配置，默认开启。
2. 先定义带有 `failure_scope` / `failure_kind` 等通用字段的轻量事件 schema，并把目录组织设计成可扩展命名空间。
3. 在 segmentation 节点到 LLM 分段层之间增加轻量上下文对象，把课程与 period 维度传下去。
4. 在 period/chunk 语义校验失败的重试路径中接入事件记录，确保每次失败都会落盘。
5. 增加离线汇总脚本与测试，确认能按几天范围输出统计。
6. 启用后先运行几天收集样本，再根据统计结果决定下一步是改 prompt、补结构修复还是换模型策略。

## Open Questions

- 是否需要在首版就把 provider trace 的 `invocation_id` 显式暴露给 segmentation 事件，方便一跳回查原始 trace？当前建议是“能拿到就记，拿不到也不阻塞首版”。
- 汇总脚本的首版输出格式更偏向终端表格、Markdown 还是 CSV？当前建议优先终端 + Markdown，足够支持讨论。
- 首版汇总脚本是只输出 `segmentation` 命名空间，还是默认支持 `failure_scope` 过滤参数？当前建议把过滤参数先留好，但默认仍只聚合 segmentation。
