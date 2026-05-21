## ADDED Requirements

### Requirement: 最终 section 必须保存 section 级字幕与 PPT 来源范围

系统 MUST 在最终 `ComposedSection` 中保存 `source_subtitle_ids` 与 `source_slide_ids`，用于表达该 section 的原始资料覆盖范围。对于 planned-section composition 路径，这两个字段 MUST 来自对应 `PlannedSection` 的来源范围；对于非 planned-section 或历史兼容路径，字段可以为空列表或由已有 fragment provenance 聚合得到。

#### Scenario: planned section 来源范围进入最终 section

- **WHEN** section composer 根据一个 `PlannedSection` 生成最终 section
- **THEN** 最终 section 必须保留该 planned section 的 `source_subtitle_ids`
- **AND** 最终 section 必须保留该 planned section 的 `source_slide_ids`

#### Scenario: 空 contribution section 仍保留来源范围

- **WHEN** planned section 没有任何 contribution
- **THEN** 系统生成的占位正文 section 仍必须包含 planned section 的 `source_subtitle_ids` 与 `source_slide_ids`
- **AND** 这些字段不得因为 `source_fragment_ids` 为空而丢失

#### Scenario: section 来源范围保留显式 id 列表

- **WHEN** planned section 的字幕来源不是连续区间
- **THEN** 最终 section 必须保留完整的 `source_subtitle_ids` 列表
- **AND** 系统不得只保存首尾 id 或推断出的连续范围

### Requirement: section 级来源范围不得改变 fragment cite 语义

系统 MUST 继续使用 fragment 级 `cite_id` 表达正文引用关系。section 上的 `source_subtitle_ids` 与 `source_slide_ids` MUST 被解释为 section 覆盖范围，不得替代 `citation_spans`、`source_fragment_ids` 或 `citation_sources` 的 fragment 级来源语义。

#### Scenario: 正文 cite 仍解析到 fragment

- **WHEN** 用户点击 section 正文中的 cite token
- **THEN** viewer 必须继续展示该 cite 对应 fragment 的来源详情
- **AND** 不得自动把整个 section 的 `source_subtitle_ids` 当作该 cite 的来源

#### Scenario: 无 cite section 仍可保留来源范围

- **WHEN** section 没有任何 `citation_spans` 或 `source_fragment_ids`
- **THEN** section 仍可以通过 `source_subtitle_ids` 与 `source_slide_ids` 表达原始资料覆盖范围
- **AND** 下游系统必须能区分“无正文 cite”和“无 section 来源范围”
