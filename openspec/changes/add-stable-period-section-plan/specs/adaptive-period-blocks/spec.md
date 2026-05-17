## ADDED Requirements

### Requirement: 系统必须支持非破坏性的 adaptive period blocks
系统 MUST 支持 adaptive period blocks，用于承载个性化澄清、补充说明、额外练习、前置知识补丁和跨 section 总结等不适合改写 base section plan 的内容。adaptive block MUST 独立于 base section plan 建模，不得默认新增、删除或修改 base sections。

#### Scenario: 个性化澄清挂载到已有 section
- **WHEN** 个性化层需要为某个已有 base section 补充澄清说明
- **THEN** 系统必须能够创建 `inside_section` adaptive block
- **AND** base section plan 的 section 列表和顺序必须保持不变

#### Scenario: period 级补充不强行归入 section
- **WHEN** 个性化层生成的内容是跨 section 总结或前置知识补丁
- **THEN** 系统必须能够创建 period 级 adaptive block
- **AND** 系统不得强制把该内容塞入某个不匹配的 base section

### Requirement: adaptive block 必须声明挂载位置和用途
每个 adaptive block MUST 声明 `placement`、`purpose` 和相关锚点字段。`inside_section` block MUST 指向 `anchor_section_id`；`between_sections` block MUST 指向相邻或插入位置；`period_supplement` block MUST 指向 `period_id`；`derived_section` block MUST 声明其 derived 属性和与 base section 的关系。

#### Scenario: section 内补充声明 section 锚点
- **WHEN** 系统创建一个 `inside_section` adaptive block
- **THEN** 该 block 必须包含有效的 `anchor_section_id`
- **AND** viewer 必须能够把它展示在对应 section 的扩展区域

#### Scenario: section 间过渡说明声明插入位置
- **WHEN** 系统创建一个 `between_sections` adaptive block
- **THEN** 该 block 必须声明插入位置或相邻 section 关系
- **AND** viewer 必须能够把它渲染在正确的两个 section 之间

### Requirement: derived section 必须作为显式例外处理
系统 MAY 支持 derived section，但 derived section MUST 被视为 adaptive block 的一种显式例外，而不是 base section plan 的静默改写。derived section MUST 标记为 derived，并说明其来源、用途和与 base section 的关系。

#### Scenario: 新学习目标形成 derived section
- **WHEN** 个性化层生成的内容已经形成独立学习目标且不适合挂载到已有 section
- **THEN** 系统可以创建 `derived_section` adaptive block
- **AND** 该 block 必须标记为 derived，且不得伪装成 base section

#### Scenario: derived section 不污染 base section plan
- **WHEN** 下游系统读取 period 的 base section plan
- **THEN** derived section 不得被混入 base section 列表
- **AND** 下游必须能够区分 base section 与 derived section

### Requirement: viewer 必须兼容展示 adaptive blocks
viewer MUST 能够根据 adaptive block 的 placement 将内容展示在 section 内、section 之间或 period 补充区。若产物缺失 adaptive blocks，viewer MUST 保持现有阅读流行为。

#### Scenario: 展示包含 adaptive blocks 的新产物
- **WHEN** viewer 读取的 period 包含 `inside_section`、`between_sections` 或 `period_supplement` adaptive blocks
- **THEN** viewer 必须在对应位置展示这些 blocks
- **AND** 现有 section 操作、cite 弹窗、slide 侧栏和阅读流必须继续可用

#### Scenario: 历史产物没有 adaptive blocks
- **WHEN** viewer 读取的历史产物不包含 adaptive block 字段
- **THEN** viewer 必须按现有方式渲染 sections
- **AND** 页面不得因缺失 adaptive block 字段而报错
