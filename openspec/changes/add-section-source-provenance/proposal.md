## Why

当前 `period_section_plans` 已经为每个 base section 记录了 `source_subtitle_ids` 与 `source_slide_ids`，原始资料解释层也已经按字幕提供了解释单元；但最终 `sections[]` 和 viewer section DTO 没有直接携带 section 级来源范围。若某个 planned section 没有生成正文 contribution，页面只能显示标题和学习目标，无法让用户就地展开查看对应原始字幕与解释。

## What Changes

- 在最终 `ComposedSection` / `ViewerSection` 上透传 `source_subtitle_ids` 与 `source_slide_ids`，表示该 section 的原始资料覆盖范围。
- planned-section composition 路径必须把 `PlannedSection.source_subtitle_ids/source_slide_ids` 写入最终 section，即使该 section 没有任何 contribution。
- viewer/BFF 必须能够基于 section 级 `source_subtitle_ids` 从原始资料解释层组装可展示的字幕原文、时间范围、解释或 omission 信息。
- 前端可以在每个 section 下渲染可折叠的“字幕与解释”来源框；正文 cite 仍保持 fragment 级语义，不改成字幕级 cite。
- 历史产物缺少这些新字段时应回退为空列表，不影响现有阅读流。

## Capabilities

### New Capabilities

无。

### Modified Capabilities

- `raw-material-explanation-layer`: viewer 除 cite companion 与 period companion block 外，还必须能按 section 级来源范围展示对应字幕解释。
- `fragment-source-provenance`: 最终 section 需要新增 section 级字幕与 PPT 来源范围字段，同时明确其语义不同于 fragment cite provenance。

## Impact

- 后端模型：`ComposedSection`、webapp `ViewerSection`。
- composition：planned-section 组合路径、基于 cite 构造 section 的路径。
- viewer/BFF：`_build_viewer_section()` 需要透传 section 来源范围，并可构造 section 级字幕解释列表。
- 前端类型与 UI：`ViewerSection` 类型新增字段，并在 section 阅读区增加可折叠来源框。
- 测试：assembly/model 序列化、viewer API、前端渲染回归。
