## Why

当前 within-period composition 在 LLM-B 返回空 section、解析失败或校验失败时，会回退到机械映射并继续产出学习材料。这会让最终结果看似成功，但实际没有完成“多策略片段结构性组合”的核心质量要求，且空 LLM 结果可能进入缓存后反复复现。

本变更要求 LLM-B 组合必须真实通过业务校验后才接受；如果组合失败，系统应显式失败并暴露问题，而不是用机械映射掩盖质量缺陷。

## What Changes

- **BREAKING**：within-period 片段不再允许在 LLM-B 组合失败、返回空 sections、返回空正文 sections 或引用校验失败时退回机械映射作为成功输出。
- 当存在需要 LLM 组合的 composable fragments 时，系统必须要求 LLM-B 返回至少一个可用 section，并通过 cite、content、provenance 等业务校验后才进入最终 sections。
- 移除“组合结果压缩过猛就回退”的长度比例阈值机制；LLM-B 结果不再因为输出长度低于输入长度比例而被拒绝或触发回退。
- 机械映射仅保留给明确不需要 LLM 组合的路径，例如 before_all、after_all，或被业务规则判定为必须机械保留的 preserved fragments。
- 对 composition 失败的 period，系统必须记录清晰的 validation issue 和日志，并使本次生成进入失败/不可接受状态。
- 结构化缓存不得保存 LLM-B 的空 sections 或其他业务无效响应；已有无效缓存命中时必须删除或忽略。

## Capabilities

### New Capabilities

- `llm-composition-acceptance`: 定义 LLM-B 组合结果的接受条件、失败语义、缓存约束，以及机械映射允许使用的边界。

### Modified Capabilities

<!-- 无现有 spec 覆盖 assembly composition 的接受契约，因此本变更新增 capability。 -->

## Impact

- 影响 `src/study_content_opt/system_a/graphs/assembly/composition.py` 的 LLM-B 组合、回退与校验逻辑。
- 影响 `src/study_content_opt/system_a/graphs/assembly/nodes.py` 中 composition 失败向 GraphState、validation issues 和最终产物状态的传播方式。
- 影响 `src/study_content_opt/providers/llm_cache.py` 对业务无效结构化响应的缓存读写行为。
- 需要更新 assembly 和 LLM cache 相关测试，覆盖空 sections、空正文、引用校验失败、LLM parser failure、移除压缩阈值门控、preserved fragments 与 before_all/after_all 的边界。
