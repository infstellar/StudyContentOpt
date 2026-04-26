## Context

System A 的 assembly 阶段会先生成策略片段，再由 LLM-B 对同一个 period 内的片段做结构性组合。当前实现为了保证产物不中断，在 LLM-B 返回空 sections、解析失败或组合结果不符合预期时，会回退到机械映射，把每个 fragment 直接转换成 section。

这个策略适合早期可用性兜底，但与当前质量要求冲突：用户需要确认最终学习材料确实经过 LLM-B 组合，而不是在失败时悄悄退化为 fragment 拼接。与此同时，结构化缓存层已经支持业务级 `response_validator`，可以把结构合法但业务无效的响应排除在缓存之外。

## Goals / Non-Goals

**Goals:**

- 对需要 LLM-B 组合的 composable fragments 建立硬性接受门槛：LLM-B 输出必须非空、正文可用、cite 合法、校验通过。
- 移除 within-period composable fragments 的机械映射成功兜底；失败时应显式记录 issue 并使生成不可接受。
- 移除基于输入/输出长度比例的过度压缩阈值门控；压缩程度不再作为独立拒绝条件。
- 保留明确允许机械映射的路径，包括 before_all、after_all，以及被业务规则单独标记为 preserved 的片段。
- 防止空 sections 和其他业务无效 LLM-B 响应写入或复用结构化缓存。
- 给调用链提供可测试的失败信号，避免只在日志中出现 warning。

**Non-Goals:**

- 不改变 LLM-B prompt 的写作风格和融合目标。
- 不引入新的 LLM provider 或重试策略。
- 不重构整个 GraphState 错误模型，只在 composition 失败传播上做必要扩展。
- 不删除 preserved fragments 的机械保留能力。

## Decisions

1. 以业务校验器作为缓存前置门槛。

   `compose_within_period_fragments_with_llm()` 调用 `invoke_structured_output_with_cache()` 时传入 composition 专用 validator。validator 至少检查 `sections` 中存在非空正文，并可扩展检查 section 内容、cite 约束和业务规则。这样无效响应在写缓存前被拒绝，已有坏缓存命中时也会被缓存层判定无效并删除。

   备选方案是在 composition 返回后再判断空 sections。该方案仍可能让空结果先进入缓存，因此不采用。

2. 将 composable fragments 的 LLM-B 失败升级为 composition failure。

   当存在 composable fragments 且 LLM-B 结果未通过接受门槛时，函数不再构造这些片段的机械 sections。它应返回显式失败信号，或抛出可由 `compose_fragments()` 捕获并写入 `validation_issues` 的领域异常。上层必须能把这次生成标记为不可接受。

   备选方案是继续返回空 sections 并依赖 validation issues。该方案容易让最终材料部分缺失但仍被当作成功产物，因此不采用。

3. 机械映射边界保持显式白名单。

   `build_mechanical_sections()` 仍用于 before_all、after_all 和 preserved fragments。within-period 的 composable fragments 不属于机械映射白名单。这样可以兼顾原始资料保留诉求和组合质量硬约束。

   备选方案是完全删除机械映射。该方案会影响全局策略和 preserved fragments 的既有语义，变更面过大，因此不采用。

4. 校验失败需要结构化记录。

   composition failure 应写入 period_id、fragment_count、失败阶段、错误类型和简短原因。`validation_issues.json` 应包含可读问题，日志应包含便于定位缓存和 provider 的结构化字段。

   备选方案是只抛异常。该方案对自动化运行排查不友好，因此不采用。

5. 删除压缩阈值门控。

   现有 `_is_composition_too_compressed()` 和 `_MIN_COMPOSITION_LENGTH_RATIO` 表达的是“输出长度低于输入长度比例则回退”的旧策略。新契约下，LLM-B 组合结果的接受条件应集中在结构、正文可用性和 cite/provenance 校验上。输出更短可能是合理融合，不应自动判定失败；同时本变更已经禁止机械回退，因此该阈值机制不再有正确的目标行为。

   备选方案是把压缩阈值改成失败而非回退。该方案仍然会用长度比替代质量判断，容易误杀有效的结构性整合，因此不采用。

## Risks / Trade-offs

- 生成成功率下降 → 这是本变更的预期代价；通过清晰失败原因和坏缓存清理降低重跑成本。
- LLM provider 偶发空返回导致整次任务失败 → 保留 provider/cache 层既有重试和 fallback route，但最终不允许机械映射伪装成功。
- LLM-B 可能输出过短但结构合法的内容 → 不再通过长度阈值自动拒绝，后续质量问题应通过更明确的内容覆盖或引用覆盖校验处理。
- preserved fragments 与 composable fragments 混合时输出不完整 → 若 composable 部分失败，应整体标记当前 period composition 不可接受，避免只输出 preserved 部分造成误判。
- 现有测试依赖机械回退 → 需要更新测试预期，把“回退成功”改为“失败被显式暴露”。

## Migration Plan

1. 增加 LLM-B composition 接受校验器，并接入缓存层 `response_validator`。
2. 引入 composition failure 表达方式，更新 `compose_within_period_fragments_with_llm()` 与 `compose_fragments()` 的失败传播。
3. 移除 composable fragments 的机械映射回退分支，保留 before_all、after_all、preserved fragments 的机械映射。
4. 删除或废弃过度压缩长度阈值相关函数、常量、日志和测试。
5. 更新测试覆盖空 sections、空正文、parser failure、cite 校验失败、坏缓存删除、压缩阈值移除、preserved fragments 边界。
6. 对历史坏缓存无需迁移；首次命中时由 validator 删除或忽略。
