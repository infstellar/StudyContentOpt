## Why

当前同一 period 内多个教学策略会各自基于原始上下文生成内容，导致非陈述策略容易重复陈述策略已经覆盖的定义、推导和主线解释。需要先把 `statement` 固定为每个 period 的基础正文，再让其他策略围绕该基础正文生成互补内容，降低重复并让策略职责更清晰。

## What Changes

- 将 `statement` 作为所有 period 必须执行的 baseline 策略，不再依赖 LLM-A 是否选择。
- 调整 single-period 策略执行流程：先并行执行所有 period 的 `statement`，再让其他策略读取同一 period 的 statement 片段后并行执行。
- 扩展策略上下文与 prompt 渲染，让非 `statement` 策略能看到 statement 已覆盖内容，并明确要求补充当前策略独有价值、避免重写主线。
- 保持 FAQ、Quiz 等非正文融合策略的交互块行为不变；保持 LLM-B / section composer 的最终整合和轻度去重职责不变。
- 不在第一版实现其他策略之间的累积上下文或固定串行依赖。

## Capabilities

### New Capabilities
- `statement-strategy-baseline`: 定义 `statement` 作为每个 period 的基础正文策略，以及其他策略读取 statement baseline 后生成互补内容的执行契约。

### Modified Capabilities

## Impact

- 影响 `src/study_content_opt/system_a/graphs/assembly/orchestration.py` 中策略计划清洗或强制补齐逻辑。
- 影响 `src/study_content_opt/system_a/graphs/assembly/nodes.py` 中 single-period 策略执行顺序、并行任务拆分、失败处理和结果归并。
- 影响 `src/study_content_opt/system_a/graphs/assembly/models.py` 中策略上下文模型。
- 影响 `src/study_content_opt/system_a/graphs/assembly/prompts.py` 中普通策略、FAQ 和 Quiz prompt 的上下文渲染与避免重复约束。
- 影响 assembly 相关单元测试，主要覆盖 statement 强制执行、baseline 注入、非 statement 策略仍并行和核心策略失败行为。
- 不新增外部依赖，不改变前端 DTO，不改变 viewer API。
