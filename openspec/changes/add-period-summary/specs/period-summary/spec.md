## ADDED Requirements

### Requirement: 系统必须为每个 period 生成唯一的 period_summary
系统 MUST 为最终学习材料中的每个 `period_id` 生成且仅生成一条 `period_summary`。该摘要 MUST 作为 period 级固定字段落盘并透传到 viewer DTO，不能仅作为普通策略的可选输出或临时展示文本。

#### Scenario: 每个 period 都有独立摘要
- **WHEN** assembly 阶段成功生成包含多个 period 的 `learning_material.json`
- **THEN** 系统必须为每个 `period_id` 提供对应的 `period_summary`

#### Scenario: 摘要不是普通策略的可选产物
- **WHEN** 某个 period 的普通策略未被启用或执行失败
- **THEN** 系统仍必须为该 period 生成独立的 `period_summary`

### Requirement: period_summary 必须概括内容和教学目标
系统 MUST 生成能够同时概括该 period 核心内容与教学目标的 `period_summary`。该摘要 MUST 为中文自然段，且在去除 Markdown、cite 标记等展示噪声后，正文长度 MUST 介于 50 到 300 字之间。

#### Scenario: 摘要同时覆盖内容与目标
- **WHEN** 系统为某个 period 生成 `period_summary`
- **THEN** 摘要必须同时表达该 period 在讲什么以及这段想达成什么学习目标

#### Scenario: 摘要长度受控
- **WHEN** 系统输出某个 period 的 `period_summary`
- **THEN** 摘要正文长度必须落在 50 到 300 字之间

### Requirement: period_summary 必须由独立的 period 摘要生成流程产出
系统 MUST 为 period 摘要使用独立的生成流程。该流程 MUST 以当前 period 的标题、教学目标、chunk 摘要和必要的 section 线索为输入，且 MUST 为每个 period 固定产出一条摘要；该流程不得被建模为普通教学策略，也不得依赖普通策略的 `input_scope` / `output_placement` 编排。

#### Scenario: 摘要生成与普通策略解耦
- **WHEN** 系统编排普通教学策略
- **THEN** `period_summary` 的生成逻辑不得作为普通策略的一部分被选择性启用或禁用

#### Scenario: 每个 period 固定生成一条摘要
- **WHEN** 一个 period 在最终学习材料中完成装配
- **THEN** 系统必须为该 period 固定生成一条 `period_summary`

### Requirement: viewer 必须展示当前 period_summary 并兼容历史产物
viewer MUST 在当前选中 period 的信息区展示 `period_summary`。对于缺失该字段的历史产物，viewer MUST 保持页面可用，并以空态、缺省展示或隐藏该区域的方式兼容。

#### Scenario: 切换 period 时摘要同步更新
- **WHEN** 用户在 viewer 中切换当前选中的 period
- **THEN** 页面必须同步展示该 period 对应的 `period_summary`

#### Scenario: 历史产物缺失摘要时仍可正常打开
- **WHEN** viewer 读取的 `learning_material.json` 不包含 `period_summary`
- **THEN** 页面必须仍能正常渲染
