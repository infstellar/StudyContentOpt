## ADDED Requirements

### Requirement: statement 必须作为每个 period 的 baseline 策略
系统 MUST 将 `statement` 作为每个 period 的基础正文策略执行。策略计划归一化后，每个 period 的 single-period 策略列表 MUST 包含 `statement`，且 `statement` MUST 在该 period 的其他 single-period 策略之前执行。

#### Scenario: LLM-A 未选择 statement
- **WHEN** LLM-A 为某个 period 返回的策略列表不包含 `statement`
- **THEN** 系统必须在策略计划归一化阶段为该 period 补齐 `statement`
- **AND** 补齐后的 `statement` 必须排在该 period 的其他 single-period 策略之前

#### Scenario: LLM-A 已选择 statement
- **WHEN** LLM-A 为某个 period 返回的策略列表已经包含 `statement`
- **THEN** 系统必须保留单个 `statement`
- **AND** 系统必须将该 `statement` 排在该 period 的其他 single-period 策略之前

### Requirement: 非 statement 策略必须读取同 period 的 statement baseline
系统 MUST 在执行非 `statement` single-period 策略前，将同一 period 已生成的 `statement` 片段作为 baseline 上下文提供给该策略。baseline 上下文 MUST 只来自同一 period，不得混入其他 period 或其他策略的片段。

#### Scenario: 非 statement 策略获得 baseline
- **WHEN** 某个 period 的 `statement` 已生成一个或多个片段
- **THEN** 该 period 后续非 `statement` single-period 策略的上下文必须包含这些 statement 片段
- **AND** prompt 必须把这些片段标识为已覆盖的基础正文或主线内容

#### Scenario: statement 返回空片段
- **WHEN** 某个 period 的 `statement` 成功执行但返回空 fragments
- **THEN** 该 period 的其他策略仍可执行
- **AND** prompt 必须清楚表示当前没有可用的 statement baseline，而不得混用其他来源作为 baseline

### Requirement: 非 statement 策略必须生成互补内容并避免重复主线
系统 MUST 在非 `statement` 策略 prompt 中要求模型以 statement baseline 为已覆盖内容，生成符合当前策略职责的互补内容。非 `statement` 策略 MUST 可以简短承接必要概念，但 MUST NOT 重写 statement 已覆盖的定义、推导、段落结构或主线解释。

#### Scenario: 直观解释策略围绕 baseline 补充图景
- **WHEN** `intuitive_explanation` 在有 statement baseline 的 period 上执行
- **THEN** prompt 必须要求其补充直观图景、变量角色、物理意义、几何意义或合理类比
- **AND** prompt 必须要求其避免重复 statement 已经给出的基础定义和主线推导

#### Scenario: 问答和练习策略围绕 baseline 设计检查
- **WHEN** `faq` 或 `quiz` 在有 statement baseline 的 period 上执行
- **THEN** prompt 必须要求其围绕 baseline 中已覆盖的主线内容设计澄清、误区辨析或理解检查
- **AND** prompt 必须要求其避免把答案或解析写成 statement 正文的重复版本

#### Scenario: 无明显互补价值时允许空结果
- **WHEN** 非 `statement` 策略判断当前 period 在 statement baseline 之外没有明显互补价值
- **THEN** 该策略必须允许返回空 fragments
- **AND** 系统不得把空结果视为策略执行失败

### Requirement: 非 statement 策略之间第一版必须保持并行独立
系统 MUST 在第一版中只建立 `statement -> 其他策略` 的依赖关系。非 `statement` single-period 策略之间 MUST NOT 依赖彼此的输出；它们 MUST 在读取 statement baseline 后继续按现有并行能力执行。

#### Scenario: 多个非 statement 策略同时存在
- **WHEN** 同一 period 同时包含 `intuitive_explanation`、`multi_perspective`、`rhetorical_question`、`faq` 或 `quiz` 等多个非 `statement` 策略
- **THEN** 系统必须让这些策略读取同一份 statement baseline
- **AND** 系统不得要求其中一个非 `statement` 策略等待另一个非 `statement` 策略完成后才能执行

#### Scenario: 后续累积上下文不在第一版范围内
- **WHEN** 非 `statement` 策略已经生成结果
- **THEN** 系统不得在本变更中把这些结果注入其他非 `statement` 策略的执行上下文
- **AND** 若未来需要策略间累积上下文，必须通过独立变更定义新的执行契约
