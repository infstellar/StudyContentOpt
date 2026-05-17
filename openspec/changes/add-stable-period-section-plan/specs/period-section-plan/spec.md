## ADDED Requirements

### Requirement: 系统必须为每个 period 生成稳定的 base section plan
系统 MUST 在普通策略填充与 section composition 之前，为每个 period 生成稳定的 base section plan。base section plan MUST 表达该 period 的默认学习主线，并至少包含稳定的 `section_id`、`period_id`、`order`、`title`、`learning_goal`、`section_role`、来源范围和划分依据。base section MUST 被视为 period 内的学习目标锚点，而不是字幕、slide 或策略 fragment 的机械切分。

#### Scenario: period 先生成 section plan 再执行 section 填充
- **WHEN** assembly 阶段处理一个包含可用字幕或 slide 语义的 period
- **THEN** 系统必须先为该 period 生成 base section plan
- **AND** 后续普通策略填充必须能够读取该 period 的 base section plan

#### Scenario: base section plan 表达学习主线而不是原始边界
- **WHEN** 一个 period 包含多个字幕、多个 slide 或多个策略适用点
- **THEN** section planner 必须按学习目标、推理步骤或解题阶段划分 base sections
- **AND** 系统不得要求 base section 与单条字幕、单页 slide 或单个策略 fragment 一一对应

#### Scenario: 第一版 section planner 不要求读取 slide 原始图片
- **WHEN** section planner 为 period 生成 base section plan
- **THEN** planner 必须能够只基于字幕、period summary、`content_core`、原始资料解释层和 canonical slide semantics 工作
- **AND** 系统不得要求 planner 直接读取 slide 原始图片才能完成 section 划分

#### Scenario: section 数量由学习目标过程决定
- **WHEN** section planner 判断一个 period 需要多少 base sections
- **THEN** planner 必须把 section 视为完成 period 学习目标过程中的可解释锚点
- **AND** 系统不得仅按 period 时长、字幕数或 slide 数强制设置固定上限或下限
- **AND** planner 必须在 `boundary_rationale` 中说明为什么这些锚点足以承载该 period 的学习过程

### Requirement: base section 必须使用粗粒度受控结构角色
系统 MUST 为每个 base section 提供受控的 `section_role`，用于表达该 section 在学习主线中的主要教学动作。`section_role` MUST 使用粗粒度枚举，至少覆盖导入定位、主体讲解、推理推导、方法流程、例题应用、澄清辨析和总结综合。系统 MUST 将 `section_role` 与自然语言标题分离：`section_role` 用于机器读取和下游逻辑，`title` 或 `topic_label` 用于面向用户展示。系统 MAY 提供 `facets` 表达视觉直觉、分类、边界条件、作图规范等次级特征，但下游主流程不得依赖自由文本标题推断唯一结构语义。

#### Scenario: section role 与展示标题分离
- **WHEN** section planner 产出一个讲解公式推导的 section
- **THEN** 该 section 必须提供稳定的粗粒度结构角色，例如 `reasoning`
- **AND** 该 section 可以同时提供自然语言标题，例如“合成公式推导验证”

#### Scenario: 细分特征不膨胀为主角色
- **WHEN** section planner 产出一个讲解作图规范和线型检查的 section
- **THEN** 该 section 的 `section_role` 可以是 `procedure`
- **AND** 该 section 可以通过 `topic_label` 表达“线型整理与成图规范”
- **AND** 该 section 可以通过 `facets` 标记 `drawing_rule` 或 `quality_check`

#### Scenario: 下游读取受控角色
- **WHEN** viewer、策略执行器或个性化层读取 base section
- **THEN** 它们必须能够通过 `section_role` 判断该 section 的结构功能
- **AND** 它们不得依赖自由文本标题推断唯一结构语义

### Requirement: 普通策略必须按 section 选择性产出 contributions
系统 MUST 允许普通 single-period 策略读取当前 period 的 base section plan，并按需为一个或多个 base section 产出 section-scoped contributions。策略 MUST 能够选择不填充某些 section；系统不得要求每个策略为每个 section 都产出内容。

#### Scenario: 反问策略只填充需要追问的 section
- **WHEN** `rhetorical_question` 策略判断某个 base section 已经足够清楚
- **THEN** 该策略可以不为该 section 产出 contribution
- **AND** 该 section 仍可由其他策略或主线内容正常组合成最终 section

#### Scenario: 策略 contribution 绑定 section id
- **WHEN** 普通策略为某个 base section 产出补充内容
- **THEN** contribution 必须包含目标 `section_id`
- **AND** contribution 必须保留策略名、内容角色和结构化 provenance

### Requirement: section composer 必须在 base section 边界内组合内容
系统 MUST 以单个 base section 为单位执行最终组合与润色。section composer MUST 读取一个 base section 及其关联 contributions，输出对应的最终 `ComposedSection`。section composer MUST NOT 在组合阶段新增、删除、合并或重排 base sections。

#### Scenario: composer 不重新切分 period
- **WHEN** 一个 period 的 base section plan 包含 4 个 base sections
- **THEN** section composition 必须按这 4 个 base sections 分别组合
- **AND** composer 不得把整个 period 压缩成 1 个最终 section

#### Scenario: 无法归属的 contribution 不被强塞进 section
- **WHEN** 某个 contribution 与任何 base section 的学习目标或来源范围都不匹配
- **THEN** 系统不得把它强行组合进任意 base section
- **AND** 系统必须将其记录为 adaptive block 候选或 validation issue

### Requirement: 历史产物缺失 section plan 时必须保持兼容
系统 MUST 对缺失 base section plan 的历史 `learning_material.json` 保持兼容。viewer 与 BFF MUST 继续使用现有 `sections[]` 渲染主阅读流，不得因为缺少 section plan 字段而中断页面或接口。

#### Scenario: viewer 打开旧产物
- **WHEN** viewer 读取一个只包含现有 `sections[]` 而不包含 base section plan 的产物
- **THEN** viewer 必须继续渲染 period 阅读流
- **AND** viewer 不得要求旧产物补齐 section plan 才能打开
