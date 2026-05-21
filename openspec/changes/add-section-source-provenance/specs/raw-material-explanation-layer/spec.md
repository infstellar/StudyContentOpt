## ADDED Requirements

### Requirement: viewer 必须支持按 section 展示字幕解释

系统 MUST 能够基于最终 section 的 `period_id` 与 `source_subtitle_ids`，从原始资料解释层解析出该 section 覆盖的字幕原文、时间范围、解释文本或 omission 原因，并在 viewer section DTO 中提供给前端展示。该能力 MUST 复用已有 `raw_material_explanation_layer`，不得为 section 来源展示新增第二套字幕解释生成链路。

#### Scenario: section 下展示对应字幕解释

- **WHEN** viewer 读取一个包含 `source_subtitle_ids` 的 section
- **THEN** viewer section DTO 必须能提供这些字幕对应的原文、时间范围和解释信息
- **AND** 字幕解释必须来自同一 `period_id` 的原始资料解释层

#### Scenario: section 没有正文 contribution 仍可查看字幕解释

- **WHEN** 某个 planned section 没有任何 strategy contribution 且正文只包含标题和学习目标
- **THEN** viewer 仍必须能够根据该 section 的 `source_subtitle_ids` 展示对应字幕解释
- **AND** 页面不得把缺少 `source_fragment_ids` 视为无法展示来源解释

#### Scenario: 历史产物缺失 section 来源范围

- **WHEN** viewer 读取的历史 section 没有 `source_subtitle_ids`
- **THEN** viewer 必须把 section 级字幕解释视为空
- **AND** 页面不得因缺少 section 来源范围而报错

### Requirement: section 级 PPT 来源展示必须复用 canonical slide semantics

系统 MUST 将 section 的 `source_slide_ids` 视为该 section 覆盖的 PPT 来源范围。viewer 若展示 section 级 PPT 来源，MUST 复用已有 slide canonical semantics、图片 URL 和提取文本，不得为 section 来源框额外生成第二份 slide 解释。

#### Scenario: section 来源框展示 PPT 基础信息

- **WHEN** section 包含 `source_slide_ids`
- **THEN** viewer 必须能够按这些 id 关联当前 period 中的 slide canonical semantics
- **AND** 展示内容不得依赖新的 slide LLM 解释调用
