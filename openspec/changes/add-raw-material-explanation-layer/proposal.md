## Why

当前 `原始课程资料重述` 在系统中同时扮演“强制策略”“period 首段 section”“cite 来源补充说明”三种角色，导致正文策略、viewer 展示和 period metadata 统计口径互相缠绕。随着 cite companion 需要同时展示原始内容与解释内容，这块能力已经更适合被定义为独立的原始资料解释层，而不应继续伪装成正文策略。

## What Changes

- 将 `原始课程资料重述` 从教学策略链路中硬分层，改为独立的 `原始资料解释层`，不再参与策略编排、正文融合与正文统计。
- 为字幕提供独立的解释单元集合，按 `subtitle_id` 保留原始锚点、解释文本或 omission 信息，供 viewer/cite 使用。
- 保留 slide 的单次 LLM 理解结果作为 canonical slide semantics；下游策略继续消费该结果，viewer 侧把同一份语义结果作为 slide 的解释性展示投影，不新增第二份 slide LLM 输出。
- 调整 cite companion 展示：当正文 fragment 引用了字幕或 slide 原始来源时，viewer 在引用详情中同时展示原始内容与对应解释内容，而不是只显示原始材料。
- 保留 period 开头 companion block，但它只作为原始资料解释层的独立视图存在，不再作为正文核心对象，也不计入输出字数与预测用时。
- 更新 period metadata 口径：`output_text_unit_count` 与 `estimated_duration_seconds` 只统计正文层 section，明确排除原始资料解释层及其派生视图。

## Capabilities

### New Capabilities
- `raw-material-explanation-layer`: 以独立于正文策略的方式组织字幕解释单元、slide 解释投影、cite companion 展示和 period companion 视图。

### Modified Capabilities
- `period-metadata-metrics`: period 输出字数与预测用时的统计口径改为仅覆盖正文层，不再把原始资料解释层计入其中。

## Impact

- 受影响后端模块：`system_a.graphs.assembly` 的策略编排、片段组合、产物模型、period metadata 统计与 viewer DTO 适配。
- 受影响上游语义模块：`system_a.graphs.slide_processing` 产出的 slide semantic understanding 将被明确为 canonical 语义层，而非原始资料解释层的一部分。
- 受影响前端模块：viewer 的 cite companion、period 开头 companion block 与 slide/引用详情展示逻辑。
- 兼容性影响：历史产物可能不含新的原始资料解释层字段，viewer 需要保留只展示原始来源的回退行为。
