## Why

当前 quiz fragment 会同时进入普通 `adaptive_period_blocks` 的 `period_supplement` 通道和 viewer 的结构化 `interactive_blocks` 通道，导致同一练习在阅读流中重复出现。这个问题说明 quiz 的数据契约还不够清晰：结构化交互内容不应再被当作普通 markdown 补充块展示。

## What Changes

- **BREAKING**：新生成的 quiz fragment 不再产生普通 `AdaptivePeriodBlock`。
- quiz 继续保留在 `fragments` 中，作为 provenance 和 viewer interactive block 的来源。
- viewer 继续从 quiz fragment 的结构化 payload 构造 `interactive_blocks`。
- 不增加历史产物兼容过滤；旧产物若已经包含 quiz adaptive block，需要重新生成或手动清理。

## Capabilities

### New Capabilities
- `quiz-interactive-block-routing`: 约束结构化 quiz 的唯一阅读流展示通道，确保 quiz 通过 interactive block 呈现，而不是普通 period supplement。

### Modified Capabilities

## Impact

- 影响 System A assembly 中交互型 fragment 到 adaptive block 的转换逻辑。
- 影响相关后端测试中对 quiz fragment adaptive block 产出的预期。
- 不新增前端 API 字段，不改变 viewer interactive block 的 DTO 结构。
