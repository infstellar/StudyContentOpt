## ADDED Requirements

### Requirement: Quiz fragment shall not become ordinary adaptive block
系统在组合策略片段时，MUST NOT 将带有结构化 quiz payload 的 fragment 转换为普通 `AdaptivePeriodBlock`。

#### Scenario: Quiz fragment is preserved only for interactive routing
- **WHEN** 一个 `StrategyFragment` 的 `composition_mode` 为 `preserve_as_interactive_block` 且 `structured_payload.kind` 为 `quiz`
- **THEN** assembly 结果中的 `adaptive_period_blocks` MUST NOT 包含由该 fragment 生成的 block

### Requirement: Quiz fragment remains available for viewer interactive block
系统 MUST 保留 quiz fragment 本身，使 viewer 仍可从 fragments 构造 period 内的 quiz `interactive_blocks`。

#### Scenario: Viewer builds quiz interactive block from fragment
- **WHEN** viewer 加载包含结构化 quiz fragment 的学习材料
- **THEN** 对应 period 的 `interactive_blocks` MUST 包含该 quiz 练习卡
- **THEN** 对应 quiz 练习卡 MUST 保留题目、选项、正确答案、提示和解析字段
