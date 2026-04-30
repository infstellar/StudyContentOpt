## Context

当前 `invoke_structured_output_with_cache()` 已经是项目里所有结构化 LLM/VLM 调用的统一入口。它负责路由解析、缓存命中、OpenAI streaming structured fallback、Gemini 本地 JSON 修复、Gemini 二次 structured 尝试，以及带图请求的 fallback 路由切换。也正因为所有复杂分支都集中在这里，一旦出现“结构化解析失败但原始返回其实有值”“主路由失败后 fallback 才成功”“本地修复到底消费了哪份原始负载”这类问题，现有日志和缓存都不够用。

现状里落盘的缓存文件只保存归一化后的 `request` 和最终结构化 `response`，主要服务于复用和稳定性，而不是排障。对于 debug 来说，开发者真正需要的是一次高层调用内部发生的完整尝试链路：原始 `invoke_input`、每次真实 provider 请求的原始返回值或失败异常负载、采用了哪条恢复路径、最终为什么返回当前结果。本次设计要在不改变既有缓存语义的前提下，为 provider 层补一套可控、可检索的原始调用 trace。

## Goals / Non-Goals

**Goals:**
- 在 provider 层为真实 LLM/VLM 调用增加可开关的原始调试记录能力，记录原始请求、原始返回值/失败负载和关键调用元数据。
- 让一条 `invoke_structured_output_with_cache()` 高层调用可以输出一份完整 trace，按顺序串联主调用、fallback、OpenAI 流式兼容和 Gemini 修复等多次尝试。
- 保持现有缓存命中、结构化返回值、路由解析和业务调用接口不变，使该能力主要作为调试增强而不是行为改写。
- 保证调试文件稳定可读、可 JSON 序列化，并能处理 `BaseMessage`、`BaseModel`、异常对象、bytes 等非常规类型。

**Non-Goals:**
- 不构建新的 Web UI 或 CLI 查看器；本次仅提供稳定落盘的 JSON trace。
- 不把调试 trace 混入现有缓存文件结构，也不改变缓存键协议。
- 不记录纯缓存命中的伪“原始请求/响应”；只有真实 provider 调用和真实恢复尝试才产生 trace 内容。
- 不在本次变更里引入通用敏感信息脱敏框架；本次仅保证不主动把 API key 等客户端配置写入 trace。

## Decisions

### 决策一：采用“每次高层调用一份 trace 文件”的聚合模型

推荐方案是在 `invoke_structured_output_with_cache()` 开始时创建一次调试会话对象，在函数内部不断追加有序事件，等最终成功返回或最终抛错前统一写出一份 JSON trace。这样一份文件就能同时包含：
- 本次调用的顶层元数据，例如 `operation_name`、`model_role`、`cache_key`、`invocation_id`
- 各条路由上的真实尝试
- OpenAI streaming fallback 的输入与输出文本
- Gemini 本地修复、原始 `invoke()` 修复、第二次 structured 尝试等恢复事件
- 最终返回结果或最终失败摘要

之所以不采用“每次尝试单独写一个文件”，是因为本次需求的核心是排查一次调用内部发生了什么。把主路由失败、fallback 成功、修复路径命中拆成多个散落文件，会增加人工拼接上下文的成本，也更难和单次业务调用对应起来。

备选方案：
- 每次 provider 尝试单独写一个 JSON。优点是实现直观；缺点是一次调用会分裂成多个文件，排障时需要人工关联。
- 直接把原始请求/返回塞进现有 cache JSON。优点是少一套目录；缺点是会污染缓存职责，也会让缓存文件体积不可控。

### 决策二：调试记录默认开启，并固定写入 `.cache/llm_debug/` 独立子目录

推荐新增独立配置项，例如：
- `llm_debug_recording_enabled: bool = True`
- `llm_debug_recording_subdir: str = "llm_debug"`

这里改为默认开启，原因是本次需求的目标就是把“真实请求和原始返回”沉淀成日常可用的排障资产，而不是只在少数临时排查时才存在。对当前项目来说，LLM provider 兼容层、Gemini 本地修复和多路由 fallback 都仍在频繁演进，如果默认关闭，最容易在真正出问题时发现现场信息已经丢失。

落盘目录明确约定为：
- 根目录：`settings.cache_dir / settings.llm_debug_recording_subdir`
- 默认实际路径：`.cache/llm_debug/`
- 按操作名分组后的路径：`.cache/llm_debug/<operation_name>/`

例如 `within_period_composition` 的某次 trace 会落在 `.cache/llm_debug/within_period_composition/<trace_id>.json`。之所以仍保留配置项，是为了允许在 CI 或磁盘受限环境中显式关闭，或在未来调整子目录名称；但默认行为必须是自动记录。

备选方案：
- 默认关闭。优点是更保守；缺点是最需要排障证据时往往来不及补采样。
- 写入 `artifacts/` 运行结果目录。优点是对单次实验更直观；缺点是 provider 层没有稳定的 run-dir 上下文，且该能力也服务于非实验脚本和单测。

### 决策三：trace 以“事件数组 + 最终摘要”表达多阶段恢复链路

为了覆盖主调用、fallback 和修复路径，trace 需要区分“事件”而不是只记录一组 request/response。推荐结构为：
- 顶层 `metadata`
- `events[]`
- `final_outcome`

其中 `events[]` 里的每一项至少包括：
- `stage`：如 `structured_invoke`、`openai_streaming_fallback`、`google_raw_invoke_repair`、`google_second_structured_attempt`
- `route_index` / `route_count`
- `provider` / `model` / `credential_source`
- `request_payload`
- `raw_response_payload` 或 `error_payload`
- `status`：`success` / `error` / `recovered`
- `duration_ms`

这样既能表达“同一次高层调用内部有多次真实请求”，也能把恢复逻辑的证据留下来。顶层 `final_outcome` 再补充最终结构化结果、命中的恢复策略以及最终 trace 文件路径，方便后续快速定位。

备选方案：
- 只记录第一条原始请求和最终结构化结果。优点是简单；缺点是最关键的中间失败与修复证据反而缺失。
- 为不同恢复策略定义完全不同的 trace 文件格式。优点是局部表达更细；缺点是消费和测试成本高。

### 决策四：使用专门的 JSON-safe 序列化层保留“尽量原始”的有效信息

原始 payload 里会出现多种对象：字符串 prompt、`BaseMessage` 列表、`BaseModel`、`AIMessage`、异常对象、bytes，以及 OpenAI / Gemini SDK 的返回对象。直接 `json.dumps()` 不可行，单纯 `repr()` 又太难用于比对。

推荐增加 provider 层内部的调试序列化帮助函数，规则包括：
- `str` / `int` / `float` / `bool` / `None` 保持原值
- `dict` / `list` / `tuple` 递归保留
- `BaseModel` 使用 `model_dump(mode="json")`
- `BaseMessage` 输出类型、角色、content 和关键附加字段
- `bytes` 输出长度与摘要，而不是直接写原始二进制
- 异常对象输出 `type`、`message`、可恢复字段（如 `llm_output`）以及必要上下文
- 未知对象退化为带类型名的字符串表示

这层序列化的目标不是完全无损复制 Python 对象，而是稳定保存对 debug 真正有价值的原始内容，且保证文件一定能写成 JSON。

备选方案：
- 所有未知对象统一 `repr()`。优点是实现最短；缺点是结构不稳定、难断言、难比较。
- 引入外部序列化依赖。优点是功能可能更强；缺点是本次需求不足以支撑额外依赖和长期维护成本。

### 决策五：缓存命中不生成伪 trace，但真实恢复路径必须写入同一 trace

当请求直接命中现有缓存时，本次并没有发生新的 provider 原始请求，也就没有新的“原始返回值”可记录。因此推荐在 cache hit 时不生成调试 trace，只保留现有日志。相反，只要实际发生了网络调用或真实恢复尝试，就必须把该事件写进当前 trace，包括：
- 初次 `with_structured_output(...).invoke(...)`
- OpenAI `responses.create(..., stream=True)` 兼容回退
- Gemini 原始 `raw_model.invoke(...)` 修复尝试
- Gemini 第二次 structured 调用
- 主路由失败后切到 fallback 路由的下一次真实请求

这样可以避免“缓存命中却看起来像又发了一次原始请求”的误导，同时保证真正复杂的排障路径都有证据。

备选方案：
- cache hit 也生成一个只含缓存摘要的 trace。优点是调用计数更完整；缺点是和本需求“记录原始请求/返回值”不完全一致，且容易混淆真实调用与缓存复用。

## Risks / Trade-offs

- [原始调试 trace 体积较大，尤其多模态输入可能包含图片内容] → 默认写入独立目录 `.cache/llm_debug/`，并保留显式关闭开关，避免和现有缓存目录混淆。
- [恢复路径较多，若接入点漏记会导致 trace 不完整] → 以统一的 trace helper 包装各条 provider 分支，在主调用、OpenAI fallback、Gemini 修复和路由 fallback 处都使用同一记录接口。
- [部分 SDK 对象难以稳定 JSON 序列化] → 为常见对象提供显式序列化规则，对未知对象回退到类型名 + 字符串表示，保证文件始终可写。
- [调试文件记录课程内容和模型返回，存在信息暴露风险] → 仅在显式启用时记录，且不主动写入 API key、客户端实例等配置型敏感信息。

## Migration Plan

1. 在 `AppSettings` 中新增调试记录开关与子目录配置，默认开启，并明确默认目录为 `.cache/llm_debug/`。
2. 在 `providers/llm_cache.py` 中新增 trace helper、序列化层和统一落盘逻辑，并接入真实调用与恢复分支。
3. 为成功、失败、OpenAI streaming fallback、Gemini 修复、多路由 fallback 等场景补充测试，验证 trace 文件结构和关键字段。
4. 启用方式仍可通过环境变量覆盖；默认会自动产出 trace，若在 CI 或受限环境中不需要，可显式关闭。
5. 回滚策略为先关闭配置开关；若需要彻底回退实现，可直接移除新增 helper，不涉及业务协议迁移。

## Open Questions

- 当前没有阻塞实现的开放问题。本次默认采用“开启即写入 `.cache/llm_debug/` 独立 trace、必要时允许显式关闭”的方案，后续若需要再增加体积裁剪或 trace 浏览工具，可以作为后续增量能力单独提出。
