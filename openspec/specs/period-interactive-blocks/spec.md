# period-interactive-blocks Specification

## Purpose
TBD - created by archiving change add-quiz-strategy. Update Purpose after archive.
## Requirements
### Requirement: Strategy fragments MUST declare article composition participation

系统 MUST 为策略片段或策略元数据提供可机器读取的正文融合参与模式。该模式 MUST 至少支持“进入正文融合”和“保留为 period 内交互块”两类行为。未显式声明的现有策略 MUST 保持进入正文融合的默认行为。

#### Scenario: 现有正文策略保持融合行为
- **WHEN** `statement`、`multi_perspective` 或 `rhetorical_question` 等现有正文策略生成 fragment
- **THEN** 系统默认将这些 fragment 视为可进入正文融合

#### Scenario: Quiz 声明为 period 内交互块
- **WHEN** `quiz` 策略生成 fragment
- **THEN** 系统将该 fragment 标记为保留为 period 内交互块
- **AND** 系统不得仅依赖 `strategy_name == "quiz"` 的硬编码分支表达该行为

### Requirement: Article composition MUST only consume composable fragments

系统在执行 period 内正文 composition 时 MUST 只把声明为可进入正文融合的 fragment 传给 LLM-B。声明为 period 内交互块的 fragment MUST 跳过正文 composition，但仍 MUST 保留在学习材料产物和 viewer DTO 中。

#### Scenario: Composition 过滤 quiz fragment
- **WHEN** 同一个 period 同时包含正文策略 fragment 和 quiz fragment
- **THEN** 系统只把正文策略 fragment 传给 LLM-B
- **AND** 系统不把 quiz fragment 传给 LLM-B

#### Scenario: 非融合 fragment 仍保留在产物中
- **WHEN** quiz fragment 跳过正文 composition
- **THEN** 最终学习材料仍保留该 quiz fragment
- **AND** viewer 仍能读取该 quiz fragment 的结构化载荷和 provenance

### Requirement: Viewer period MUST expose interactive blocks

viewer 的 period DTO MUST 提供 period 内交互块列表，用于展示不进入正文融合的交互型策略产物。第一版该列表 MUST 支持 quiz block；接口 MUST 使用可扩展的类型判别字段，以便未来 FAQ 等交互策略迁入。

#### Scenario: Period DTO 包含 quiz interactive block
- **WHEN** 某个 period 拥有 quiz fragment
- **THEN** viewer 返回的该 period 包含一个 quiz interactive block
- **AND** 该 block 包含渲染 quiz 练习卡所需的结构化载荷

#### Scenario: Interactive block 保留 cite 来源关联
- **WHEN** viewer 返回 quiz interactive block
- **THEN** 该 block 保留对应 quiz fragment 的 `cite_id`
- **AND** 前端可以基于该 `cite_id` 获取或展示 citation source 信息

#### Scenario: 没有交互块的 period 保持兼容
- **WHEN** 某个 period 没有任何保留为交互块的策略 fragment
- **THEN** viewer 返回空交互块列表或等价的空值
- **AND** 该 period 的现有 sections 与 slides 展示行为保持不变

### Requirement: Interactive blocks MUST render in the period reading flow

前端 MUST 在 period 阅读流中渲染 quiz interactive block，使 quiz 成为用户可见的练习卡，而不是只能通过 cite 弹窗发现。quiz block 的渲染 MUST 不破坏现有 Markdown section、slide 侧栏和 citation source 交互。

#### Scenario: Quiz 练习卡出现在 period 阅读流
- **WHEN** 前端渲染包含 quiz interactive block 的 period
- **THEN** 用户可以在该 period 的阅读流中看到 quiz 练习卡
- **AND** 用户无需先点击正文 cite token 才能发现该练习卡

#### Scenario: Quiz 卡片不影响现有正文展示
- **WHEN** 前端渲染同时包含 sections 和 quiz interactive block 的 period
- **THEN** 现有 Markdown section 继续正常展示
- **AND** quiz 练习卡作为独立交互块展示

