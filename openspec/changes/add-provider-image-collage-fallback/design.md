## Context

结构化 LLM/VLM 调用统一经过 `invoke_structured_output_with_cache()`。当前 provider 层已经能统计 `image_count`、估算请求 payload 大小、写入 `.cache/llm_debug/<operation_name>/` trace，并在带图请求主路由失败时按 route chain 进入 fallback 路由。近期 `strategy_execution_vision_statement` 在 `period_005` 中一次携带 35 张 PPT 图片，请求体约 30MB，Gemini 路由返回 500。业务层已经在 prompt 中提供 PPT 摘要、Page 编号、`slide_id` 和可引用 PPT 列表，因此图片主要承担视觉证据增强，不需要 provider 层知道每张图对应的业务 slide。

本变更不新增 LLM 调用层、`operation_name`、策略执行层或 provider 调用入口；它只改变既有 `invoke_structured_output_with_cache()` 内部对超大多图请求的请求变换与恢复路径。因此不需要同步新增 `config/llm_route_chains.yaml` 或 `config/llm_route_chains.example.yaml` 中的 operation。现有 operation，例如 `strategy_execution_vision_statement`，继续使用原路由配置。

本变更不涉及前端页面、用户交互或浏览器可视化流程，不需要浏览器验证。

## Goals / Non-Goals

**Goals:**

- 在 provider 层统一处理多图结构化视觉请求，不要求各业务策略复制图片拼图逻辑。
- 当原始请求 payload 预估超过 25MB 时，首次真实调用前直接发送拼图压缩版本，避免先发一次大概率失败的大请求。
- 当图片数量超过 10 张且原始请求发生可恢复上游失败时，自动将图片拼图压缩后重试一次。
- 将每 4 张原图合成为 1 张 2x2 拼图，并对拼图进行尺寸约束和 JPEG 压缩，降低图片 part 数和请求体大小。
- 在拼图 tile 上标注稳定的 `image_001`、`image_002` 等序号，并向文本输入注入简短说明，帮助模型理解拼图与原始图片顺序的关系。
- 确保原始请求与拼图压缩请求在缓存身份、调试 trace 和日志中可区分。

**Non-Goals:**

- 不在 provider 层识别 `slide_id`、page index、period 或策略上下文。
- 不改变业务 prompt 中已有 PPT 摘要、可引用 PPT 列表或 provenance 约束。
- 不处理远程图片 URL 的下载、缓存或重写；第一版只处理内联 base64 图片。
- 不改变模型 route chain 配置、不新增 operation name。
- 不在第一版做复杂的图片选择、去重、OCR 或重要性排序。

## Decisions

### Decision 1: 在 provider 层做通用请求变换

拼图压缩逻辑放在 `invoke_structured_output_with_cache()` 附近的 provider 层辅助函数中，作用于已经构造好的 `invoke_input`。它只理解 LangChain message / dict content part 中的内联 `image_url` 或 `input_image` 图片，不依赖业务模型。

理由：

- 能覆盖所有结构化视觉调用，包括当前策略执行和未来其它多图调用。
- 与现有 `image_count`、payload size、trace、fallback route 日志处于同一层，便于统一观测和缓存隔离。
- 上层 prompt 已经承担 PPT 页身份说明，provider 不需要引入业务上下文依赖。

替代方案是在 `BaseLLMTeachingStrategy` 中拼图。它能天然拿到 `slide_id`，但只覆盖策略执行路径，会让其它 provider 视觉调用继续暴露在同类风险下，也会把传输层兜底逻辑散落到业务层。

### Decision 2: 使用两类触发条件

第一类是预调用直接变换：当归一化后的原始请求 payload 预估超过 25MB，且存在可处理的内联图片时，跳过原图真实调用，直接发送拼图压缩请求。

第二类是失败后重试：当原始请求图片数量超过 10 张、未触发预调用变换，并且路由失败属于上游/网关/超时/容量等可恢复错误时，生成拼图压缩请求并在同一路由上重试一次。该重试与 route chain fallback 是同一次高层调用内的恢复事件。

理由：

- 25MB 能覆盖本次约 30MB 的失败样本，比 225MB 这类灾难阈值更实用。
- 图片数超过 10 张但 payload 尚小的情况仍可能因为 provider 多图片 part 限制失败，失败后重试能降低误伤。
- 只重试一次，避免多路由、多修复路径叠加导致调用时间失控。

### Decision 3: 拼图格式采用 2x2、JPEG 和稳定序号标签

每 4 张原图组成一张 2x2 拼图；不足 4 张时保留空白 tile。每个 tile 左上角绘制 `image_001` 形式的标签，序号按原始请求中图片 part 出现顺序分配。拼图输出为 JPEG，使用白底处理透明通道，默认质量建议 80 左右，并限制 tile 最大边长。若压缩后 payload 仍超过 25MB，可在安全下限内降低质量或 tile 尺寸，但不得无限循环。

理由：

- 4 合 1 能把 35 张图片降为 9 张，正好低于 10 张图片阈值。
- 标签不依赖业务上下文，但能让模型理解拼图中的图块顺序。
- JPEG 对 PPT 截图、实物图和图表通常压缩收益明显；白底可避免透明背景在 JPEG 中变黑。

实现时应新增或确认 Pillow 依赖。项目当前有 PyMuPDF 负责 PDF 渲染，但没有通用图像拼接、缩放、文字绘制 API 的显式依赖。Pillow 更适合承担该 provider 层图片处理职责。

### Decision 4: 自动注入简短拼图说明

当请求被拼图压缩后，系统在第一段文本 content 前添加短说明，内容表达：

- 附带图片可能是压缩拼图。
- 每个 tile 的 `image_001`、`image_002` 等标签对应原始图片在请求中的顺序。
- 业务上的 slide/page 身份应继续参考 prompt 中的 PPT 摘要与可引用 PPT 列表。

说明必须简短，避免显著改变业务 prompt 语义。对于无法找到文本 content 的请求，可以新增一个文本 part 放在 content 开头。

### Decision 5: 缓存身份和 trace 必须包含变换状态

拼图压缩后的请求必须作为不同于原始请求的 cache identity。建议在归一化请求中保留实际发送的拼图图片，并额外记录 `image_transform` 元数据，包括版本、触发原因、原始图片数、拼图图片数、质量、tile 尺寸和原始/压缩 payload 估算。

调试 trace 中应保留同一次高层调用的原始失败事件和拼图重试事件。预调用直接变换时，trace metadata 应标记本次真实 provider 调用发送的是 transformed input，并记录原始请求摘要，不需要把原始大请求再作为真实调用事件伪造出来。

理由：

- 避免原始图片请求和拼图请求相互命中缓存。
- 让排查人员能判断一次成功结果来自原图、预压缩还是失败后拼图 retry。
- 后续调整压缩参数时可通过 transform version 让旧缓存自然隔离。

## Risks / Trade-offs

- [风险] 4 合 1 和 JPEG 压缩可能让小字、公式、坐标轴或显微图标尺不可读。→ 设置保守的 tile 尺寸和质量下限，只在大 payload 或失败后触发；业务 prompt 中已有 PPT 摘要作为语义底座。
- [风险] provider 层不知道 `slide_id`，模型可能难以把图块直接映射到 provenance。→ tile 使用 `image_001` 序号，注入说明让模型依赖上层 PPT 摘要和可引用 PPT 列表判断 slide/page 身份。
- [风险] 请求变换可能影响缓存命中率。→ 将变换版本和实际发送请求纳入缓存身份，保证正确性优先于复用率。
- [风险] 图像解码失败或遇到远程 URL。→ 只转换可成功解码的内联 base64 图片；若无法完整转换，应放弃拼图 fallback 并保留原始错误，不产生部分错配请求。
- [风险] 与已有 route fallback、Gemini 修复、OpenAI streaming fallback 交织复杂。→ 拼图 retry 限定为同一路由的一次恢复尝试，并在 trace stage 中明确标记；若仍失败，再按现有路由循环和可恢复规则继续。
- [风险] 新增 Pillow 依赖增加环境安装成本。→ 通过 `uv` 管理依赖并补充单测；若运行环境缺失依赖，应在启动或调用时给出明确错误，而不是静默跳过关键能力。
