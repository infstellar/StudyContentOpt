## Why

当前 period section plan 生成 prompt 把原始资料解释层、PPT 逐页解说、课件参考和原始字幕一起传给 planner，导致规划层混入面向用户展示的解释内容，也与后续可引用字幕 / PPT 清单重复。这个问题会增加 token 成本，并让 base section plan 更容易退化成材料复述，而不是稳定表达 period 内的学习主线锚点。

## What Changes

- 收紧 period section planner 的输入契约：planner 只接收 period 元信息、period summary、chunk 摘要、结构化规划要求和带内容的可引用来源证据清单。
- 从 section planning prompt 中移除原始资料解释层 companion 内容，避免用户展示层反向影响 base section plan。
- 从 section planning prompt 中移除普通“课件参考”块和原始字幕拼接文本，避免与后续可引用字幕 / PPT 列表重复。
- 拆出 planner 专用的 `SectionPlanningContext`，不再复用偏策略生成语义的 `SinglePeriodStrategyContext` 作为 section planner 输入。
- 保留可引用字幕 / PPT 列表作为合法 provenance 边界，并在清单内携带字幕文本与 PPT 轻量内容；不再额外传一份同语义的自由文本上下文。
- 更新相关测试，确保 planner prompt 不包含原始资料解释层、PPT 逐页解说、课件参考和原始字幕拼接块，同时仍能看到合法 `subtitle_id` / `slide_id` 候选及其证据内容。

## Capabilities

### New Capabilities
- `period-section-plan-context`: 定义 period section planner 可接收的最小必要上下文、禁止输入和可引用 provenance 边界。

### Modified Capabilities
- `raw-material-explanation-layer`: 明确原始资料解释层不仅不得回流到正文策略生成，也不得作为 base section planning 的输入上下文。

## Impact

- 影响 `src/study_content_opt/system_a/graphs/assembly/prompts.py` 中的 section planning prompt 渲染逻辑。
- 影响 `src/study_content_opt/system_a/graphs/assembly/nodes.py` 中原始资料解释层 lookup 与 planner prompt 调用链。
- 影响 `src/study_content_opt/system_a/graphs/assembly/context_builders.py` 与相关模型定义，需要新增 planner 专用上下文构造方式。
- 需要补充或调整 `tests/test_assembly_nodes.py` 中对 section planner prompt 内容和来源校验的覆盖。
- 不改变最终 `PeriodSectionPlan`、`PlannedSection`、viewer DTO 或学习材料 JSON 的结构化产物格式。
