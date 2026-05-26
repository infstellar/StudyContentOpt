## Why

当前 section planner 已经把 base section 定义为 period 内的学习主线锚点，但它对“老师真正强调了什么”的判断还不够明确。真实课堂中，老师花费时间多有时意味着重点、推导复杂或例题展开，也可能只是重复、互动、行政事务或低信息密度拖长；因此需要让 planner 更谨慎地使用时长信号。

## What Changes

- 增强 period section planning prompt，明确 section 数量应优先反映老师推进的教学重点、概念密度、推理步骤、例题复杂度和明确强调，而不是机械按时长切分。
- 要求 planner 把“老师花费时间较多”视为弱信号：长时间内容需要检查是否包含多个学习动作；若主要来自重复、闲聊、行政安排、等待或简单互动，不应因此增加 section。
- 要求每个 base section 的 `boundary_rationale` 简要说明划分依据，包括为什么拆分，或为什么没有因为时长较长而拆分。
- 增加轻量 validation issue，用于提示 section plan 可能过粗、来源依据不足或把低信息内容独立成 base section。
- 不引入复杂 emphasis score、不自动重切 section、不改变最终 viewer API。

## Capabilities

### New Capabilities
- `section-planning-emphasis`: 约束 section planner 如何使用老师强调、讲授时长和低信息课堂内容来分配 base sections，并定义相关轻量校验。

### Modified Capabilities

## Impact

- 影响 `src/study_content_opt/system_a/graphs/assembly/prompts.py` 中的 period section planning prompt。
- 影响 `src/study_content_opt/system_a/graphs/assembly/nodes.py` 中 section plan 规范化和 validation issue 逻辑。
- 影响 assembly 相关单元测试，主要覆盖 prompt 约束和 validation issue。
- 不新增外部依赖，不改变前端 DTO，不改变已生成学习材料的兼容行为。
