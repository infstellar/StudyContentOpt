## ADDED Requirements

### Requirement: Worked example strategy MUST generate step-by-step examples for suitable concepts

系统 MUST 提供 `worked_example` 教学策略，用于为单个 period 中适合举例的新概念、抽象定义、流程、算法、公式或结构关系生成 step-by-step worked example。该策略 MUST 只在示例能帮助学生理解当前 period 主线时输出 fragment；当内容不适合补充示例时，系统 MUST 允许该策略返回空 fragment 列表。

#### Scenario: 策略生成适合新概念的 worked example
- **WHEN** `worked_example` 策略被分配到一个包含新概念、抽象流程、算法步骤、公式含义或结构映射的 period
- **THEN** 系统输出 `strategy_name` 为 `worked_example` 的 `StrategyFragment`
- **AND** 该 fragment 的正文包含一个面向当前概念的 step-by-step 示例

#### Scenario: 策略跳过不适合举例的 period
- **WHEN** `worked_example` 策略被分配到一个纯过渡、信息过少、只有课堂寒暄或已有充分示例的 period
- **THEN** 系统允许该策略返回空 fragment 列表

### Requirement: Worked example fragments MUST participate in article composition

worked example fragment MUST 作为普通正文融合型 fragment 参与 period 内 article composition。系统 MUST NOT 将 worked example 默认保留为 period interactive block，也 MUST NOT 要求 viewer 通过专用交互组件渲染 worked example。

#### Scenario: Worked example 进入正文融合输入
- **WHEN** 一个 period 同时包含 `statement` fragment 和 `worked_example` fragment
- **THEN** 系统把 `worked_example` fragment 作为可融合正文内容传给 period 内 article composition
- **AND** 最终学习材料可以在相关正文 section 中呈现该示例

#### Scenario: Worked example 不生成交互块
- **WHEN** `worked_example` 策略生成 fragment
- **THEN** 系统不得因为该策略名而把该 fragment 标记为 period interactive block
- **AND** viewer 不需要新增 worked example 专用交互 DTO 才能展示该内容

### Requirement: Worked example fragments MUST bind to a base section with example role

当上下文提供 base section plan 时，worked example fragment MUST 绑定到一个合法 section，并 MUST 使用 `example` 贡献角色或等价的机器可读角色标记。系统 MUST 使用该绑定帮助 composer 将示例融合到相关概念、流程或公式解释附近。

#### Scenario: Worked example 绑定合法 section
- **WHEN** `worked_example` 策略在带有 section plan 的 period 中生成 fragment
- **THEN** 该 fragment 包含一个来自当前 period section plan 的 `section_id`
- **AND** 该 fragment 不得引用不存在或不属于当前 period 的 section id

#### Scenario: Worked example 使用 example 贡献角色
- **WHEN** `worked_example` 策略生成 fragment
- **THEN** 该 fragment 的贡献角色为 `example` 或被系统归一化为 `example`
- **AND** section contribution 适配层保留该示例角色

### Requirement: Worked example content MUST follow a compact step-by-step teaching structure

每个 worked example fragment MUST 使用小而具体的示例解释一个核心理解点。示例 MUST 包含具体输入、场景或对象，MUST 以 step-by-step 方式展开，并 MUST 在步骤中说明每一步与抽象概念的对应关系。示例结尾 MUST 回到当前概念，总结该例子展示的可迁移模式。

#### Scenario: Worked example 包含逐步讲解
- **WHEN** `worked_example` 策略生成一个 fragment
- **THEN** 该 fragment 包含一个具体示例对象或场景
- **AND** 该 fragment 以多个步骤解释示例如何运行或如何被分析
- **AND** 每个关键步骤说明其与当前抽象概念、变量、流程或结构的对应关系

#### Scenario: Worked example 回扣抽象概念
- **WHEN** 学生读完 worked example fragment
- **THEN** 该 fragment 的结尾说明这个示例帮助理解的概念模式
- **AND** 该结尾把具体示例重新连接回当前 period 的学习目标或核心概念

### Requirement: Worked example strategy MUST complement statement baseline

worked example 策略 MUST 读取同一 period 的 statement baseline，并 MUST 避免重复 statement 已经覆盖的基础定义、主线推导、段落结构或已有充分示例。系统 MUST 允许 worked example 在无法提供明显互补价值时返回空 fragments。

#### Scenario: Worked example 基于 statement baseline 补充示例
- **WHEN** `worked_example` 策略执行时存在同一 period 的 statement baseline
- **THEN** 策略 prompt 向模型展示该 baseline
- **AND** prompt 要求模型生成互补的示例内容，而不是重写 baseline 中的主线解释

#### Scenario: Baseline 已包含充分示例时返回空结果
- **WHEN** statement baseline 已经为当前概念提供了清楚、具体且逐步的示例
- **THEN** `worked_example` 策略可以返回空 fragment 列表
- **AND** 系统不得为了填充策略产物而强制生成重复示例

### Requirement: Worked example fragments MUST keep citation provenance

worked example fragment MUST 继续使用普通策略 fragment 的 citation provenance 机制。每个 fragment MUST 返回实际参考的 `source_subtitle_ids` 与 `source_slide_ids`，这些 id MUST 来自当前 prompt 提供的可引用字幕和 PPT 列表。

#### Scenario: Worked example fragment 返回来源 id
- **WHEN** `worked_example` 策略生成 fragment
- **THEN** 该 fragment 包含实际参考的字幕来源 id 或 PPT 来源 id
- **AND** 这些来源 id 均来自当前 period 的合法可引用来源列表

#### Scenario: Worked example provenance 进入最终产物
- **WHEN** worked example fragment 进入 assembly 后续链路
- **THEN** 系统为该 fragment 分配稳定 cite id
- **AND** 最终学习材料和 viewer citation source 可以追溯该示例依据的字幕或 PPT 来源
