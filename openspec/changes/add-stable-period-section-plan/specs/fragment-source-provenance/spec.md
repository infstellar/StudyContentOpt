## ADDED Requirements

### Requirement: section plan 与 section contribution 必须保留结构化 provenance
系统 MUST 为 base section plan 和 section-scoped contribution 保留结构化 provenance。base section plan 的来源范围 MUST 表达该 section 规划时参考的字幕与 PPT 页面；section contribution 的 provenance MUST 表达该策略内容实际参考的字幕与 PPT 页面。两者都 MUST 使用机器可读字段，而不能仅依赖自然语言正文。

#### Scenario: base section plan 保存规划来源范围
- **WHEN** section planner 为某个 period 生成 base section
- **THEN** 该 base section 必须保存结构化的字幕与 PPT 来源范围
- **AND** 这些来源范围必须能够回指到当前 period 内合法的原始来源

#### Scenario: strategy contribution 保存实际生成来源
- **WHEN** 普通策略为某个 base section 产出 contribution
- **THEN** 该 contribution 必须保存实际使用的字幕与 PPT provenance
- **AND** 系统不得只依赖 contribution 正文描述来推断来源

### Requirement: final section 必须能追踪到 section plan 与 contributions
最终 `ComposedSection` MUST 能够追踪其对应的 base section plan 和参与组合的 section contributions。系统 MUST 保留“final section -> base section -> planning provenance”以及“final section -> contributions -> strategy provenance”的下钻链路。

#### Scenario: final section 回指 base section
- **WHEN** section composer 输出某个最终 section
- **THEN** 该 section 必须能够回指对应的 base section plan 标识
- **AND** 下游系统必须能够读取该 base section 的学习目标、结构角色和规划来源范围

#### Scenario: final section 聚合 contribution 来源
- **WHEN** 最终 section 由多个策略 contributions 组合而成
- **THEN** 系统必须保留参与组合的 contribution 或 fragment 标识
- **AND** cite 来源详情必须能够继续下钻到对应策略 contribution 的字幕与 PPT provenance

### Requirement: adaptive block 必须保留自身 provenance 与锚点关系
adaptive block MUST 保留自身内容来源和锚点关系。若 adaptive block 挂载到已有 section，它 MUST 同时保存内容 provenance 与 `anchor_section_id`；若 adaptive block 是 derived section，它 MUST 保存 derived section 与 base section 或 period 的关系。

#### Scenario: section 内 adaptive block 可追踪来源
- **WHEN** 系统创建一个挂载到 section 内的 adaptive block
- **THEN** 该 block 必须保存自身内容的结构化 provenance
- **AND** 该 block 必须保存目标 `anchor_section_id`

#### Scenario: derived section 可追踪来源和派生关系
- **WHEN** 系统创建一个 derived section adaptive block
- **THEN** 该 block 必须保存自身内容 provenance
- **AND** 该 block 必须保存与 base section 或 period 的派生关系，供下游区分其来源语义
