# assembly-citation-validation Specification

## Purpose
TBD - created by archiving change relax-cite-block-validation. Update Purpose after archive.
## Requirements
### Requirement: Assembly 应放行可被后续合法 cite 覆盖的非段尾 cite block
Assembly 阶段在解析 LLM-B 输出时 SHALL 允许 Markdown block 不以 `[cite:...]` 结尾，只要该 block 的文本仍处于后续合法 cite marker 的覆盖范围内。系统 MUST NOT 因这类 block 级格式问题设置 `composition_failed`，但 MAY 记录非阻断 validation issue 或 warning 以便观察输出质量。

#### Scenario: 公式引导句和公式块由后续 cite 覆盖
- **WHEN** LLM-B section 包含公式引导句、独立公式块，并在后续解释段末尾提供合法 cite
- **THEN** Assembly 必须生成 composed section
- **AND** Assembly 不得把该 period 标记为 composition failed

#### Scenario: 普通 Markdown block 未以 cite 结尾但后续存在合法 cite
- **WHEN** LLM-B section 中某个普通 Markdown block 未以 `[cite:...]` 结尾，且后续文本包含合法 cite marker
- **THEN** Assembly 必须允许该 section 继续通过来源解析
- **AND** Assembly 可以记录非阻断问题，但不得因此拒绝渲染学习材料

### Requirement: Assembly 必须继续阻断非法或不可追踪 cite 输出
Assembly 阶段 SHALL 继续拒绝会破坏 provenance 可信度的 LLM-B 输出。未知 cite id、没有任何可用 cite 的非空 section、以及最后一个 cite marker 之后仍包含正文文本的情况 MUST 触发 composition failure。

#### Scenario: LLM-B 输出未知 cite id
- **WHEN** LLM-B section 引用了输入片段中不存在的 cite id
- **THEN** Assembly 必须将该 period 标记为 citation validation failure
- **AND** Assembly 必须在 validation issues 中记录未知 cite id

#### Scenario: LLM-B 输出没有任何可用 cite
- **WHEN** LLM-B section 包含正文但没有任何合法 cite marker
- **THEN** Assembly 必须拒绝该 section
- **AND** Assembly 必须避免生成无来源 composed section

#### Scenario: 最后一个 cite 之后存在未覆盖正文
- **WHEN** LLM-B section 在最后一个 cite marker 之后继续输出非空正文
- **THEN** Assembly 必须将这部分视为未被来源覆盖
- **AND** Assembly 必须触发 citation validation failure

### Requirement: Citation span 数据结构必须保持兼容
Assembly 阶段 SHALL 保持现有 `ComposedSection` 与 `CitationSpan` 输出结构兼容。放行非段尾 cite block 后，系统 MUST 继续按现有 cite 覆盖语义生成 citation spans，不得要求前端 viewer 或历史产物读取逻辑做协议迁移。

#### Scenario: 放行后的 section 仍生成 citation spans
- **WHEN** LLM-B section 因非段尾 cite block 被放行
- **THEN** 输出的 composed section 必须保留 `content_with_cite`
- **AND** 输出的 composed section 必须包含由合法 cite marker 推导出的 `citation_spans`
- **AND** viewer 读取该 section 时不需要新的字段或协议版本

