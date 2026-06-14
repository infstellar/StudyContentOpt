## ADDED Requirements

### Requirement: Section plan 之后必须生成 emphasis budget review

系统 MUST 在 `PeriodSectionPlan` 生成完成之后、single-period 策略执行之前，为每个 period 生成 `PeriodSectionEmphasisPlan`。该 review MUST 逐个覆盖当前 period 的 planned sections，并且 MUST NOT 新增、删除、合并或重排 section。

#### Scenario: 每个 planned section 都有 review 结果

- **WHEN** 某个 period 的 `PeriodSectionPlan` 包含多个 planned sections
- **THEN** 系统必须为每个 planned section 生成一条 emphasis review
- **AND** 每条 review 必须引用已有的 `period_id` 和 `section_id`

#### Scenario: Review 不改变 section plan 边界

- **WHEN** LLM review 判断某个 section 只是顺手提及或低信息内容
- **THEN** 系统不得在 review 阶段删除、合并或重排该 section
- **AND** 系统必须通过展开预算、证据强度或 warning 表达压缩建议

### Requirement: Review 必须输出结构化强调等级和展开预算

每条 section emphasis review MUST 至少包含 `emphasis_level`、`evidence_strength`、`expansion_budget`、`allowed_strategy_names`、`disallowed_strategy_names` 和 `rationale`。系统 MUST 将枚举字段归一化到受控取值，并对未知策略名记录 warning 后忽略。

#### Scenario: 输出字段完整

- **WHEN** `period_section_emphasis_review` LLM 调用返回结构化响应
- **THEN** 系统必须把每个 section 的强调等级、证据强度、展开预算、允许策略、禁止策略和理由归一化为内部模型

#### Scenario: 未知策略名被忽略

- **WHEN** review 响应中的 `allowed_strategy_names` 或 `disallowed_strategy_names` 包含未注册策略名
- **THEN** 系统必须忽略该未知策略名
- **AND** 系统必须在 review warning 或 validation issue 中记录该异常

### Requirement: LLM review 必须作为主判断来源

系统 MUST 使用 LLM review 判断老师对每个 section 的侧重点和展开预算。确定性规则 MUST 只作为高置信兜底，不得以字幕数量、时长或固定阈值替代 LLM 的主判断。

#### Scenario: 老师只是提到某概念时压缩预算

- **WHEN** section 的来源显示老师只短暂提到某概念，且没有后续解释、推导、例题、纠错或重复强调
- **THEN** review 必须能够将该 section 标记为 `low` 或较弱证据
- **AND** review 必须能够分配 `concise`、`one_paragraph` 或 `skip` 展开预算

#### Scenario: 老师反复推进重点时提高预算

- **WHEN** section 的来源显示老师围绕同一主线反复解释、推导、举例、纠错或使用 slide/板书支撑
- **THEN** review 必须能够将该 section 标记为 `normal` 或 `high`
- **AND** review 必须能够允许更完整的策略覆盖和展开预算

#### Scenario: 短但关键的内容不被机械压缩

- **WHEN** section 的字幕较短但包含关键定义、边界条件、考试提醒或解题转折
- **THEN** 系统不得仅因字幕少或时长短而强制降级为低预算
- **AND** LLM review 必须可以基于语义证据给出 `normal` 或更高预算

### Requirement: 确定性兜底必须保守夹断异常预算

系统 MUST 对无合法来源、明确低信息内容、或已有 section plan validation issue 指出的高置信异常执行保守兜底。兜底 MUST 只能降低越界预算或记录 warning，不能把低证据内容提升为高预算。

#### Scenario: 无合法来源 section 被降级

- **WHEN** planned section 没有任何合法字幕来源或 slide 来源
- **THEN** 系统必须将其证据强度限制为 `weak`
- **AND** 系统必须将其展开预算限制在 `concise`、`one_paragraph` 或 `skip`

#### Scenario: 明确低信息内容被夹断

- **WHEN** planned section 的主要来源被识别为行政事务、闲聊、等待、课堂转场或其他低信息内容
- **THEN** 系统必须禁止展开型策略把该 section 扩写成长篇正文
- **AND** 系统必须记录兜底夹断的 warning

#### Scenario: Validation issue 与高预算冲突时保守处理

- **WHEN** section plan validation issue 已指出某 section 来源不足或低信息
- **AND** LLM review 仍返回 `full` 或不受限的高预算
- **THEN** 系统必须保守降低预算或记录需要人工检查的 warning

### Requirement: 策略执行必须遵守 section emphasis review

single-period 策略执行 MUST 接收当前 period 的 section emphasis review，并且 MUST 只为预算允许且策略允许的 section 生成 contribution。策略 prompt MUST 明确说明低预算 section 的写作限制。

#### Scenario: 禁止策略不生成 contribution

- **WHEN** 某个 section 的 review 将 `worked_example` 放入 `disallowed_strategy_names`
- **THEN** `worked_example` 策略不得为该 section 生成有效 contribution

#### Scenario: Skip 预算不生成主正文 contribution

- **WHEN** 某个 section 的 `expansion_budget` 为 `skip`
- **THEN** single-period 策略不得为该 section 生成主正文 contribution

#### Scenario: One paragraph 预算限制展开型策略

- **WHEN** 某个 section 的 `expansion_budget` 为 `one_paragraph`
- **THEN** 系统必须禁止 worked example、multi-perspective、quiz、长 FAQ 或其他展开型策略为该 section 生成长篇 contribution

### Requirement: Composer 前必须过滤越界 contribution

系统 MUST 在 section contribution 进入 composer 前执行预算过滤。过滤 MUST 丢弃、降级或记录所有违反 `allowed_strategy_names`、`disallowed_strategy_names` 或 `expansion_budget` 的 contribution，避免 composer 被迫保留低价值内容。

#### Scenario: 越界策略产物被过滤

- **WHEN** 某条 contribution 的 `strategy_name` 不在 section review 允许范围内
- **THEN** 系统必须在 composer 前过滤该 contribution 或记录明确的降级处理

#### Scenario: 低预算 section 不被多策略放大

- **WHEN** 某个低证据 section 同时收到多个策略 contribution
- **AND** 该 section 的 `expansion_budget` 为 `concise`、`one_paragraph` 或 `skip`
- **THEN** 系统必须在 composer 前减少或移除越界 contribution
- **AND** 最终 section 正文不得由多个展开型策略共同放大

### Requirement: Review 结果必须作为诊断数据落盘

系统 MUST 在最终 `learning_material.json` 中以可选诊断字段保存 period section emphasis review 结果。历史产物缺少该字段时，读取和 viewer 主阅读流 MUST 保持兼容。

#### Scenario: 新产物包含 review 诊断字段

- **WHEN** assembly 流程成功执行 emphasis review
- **THEN** 最终 `learning_material.json` 必须包含每个 period 的 section emphasis review 结果

#### Scenario: 历史产物缺少 review 字段仍可读取

- **WHEN** 系统读取缺少 section emphasis review 字段的历史 `learning_material.json`
- **THEN** 读取流程和 viewer 主阅读流不得报错
- **AND** 系统必须按旧 section 和 contribution 数据继续展示内容

### Requirement: 回归测试必须覆盖弱证据扩写和重点不足

测试 MUST 覆盖弱证据 section 不被多策略扩写，以及老师反复强调的重点 section 可获得更高预算和合理策略覆盖。

#### Scenario: 弱证据课堂片段不被长篇扩写

- **WHEN** 回归样例包含类似 `courses/64598` 中少量字幕、练习等待或低信息过渡形成的 section
- **THEN** review 和过滤流程必须阻止该 section 被多个展开型策略扩写成长篇正文

#### Scenario: 高价值主线 section 保留充分展开

- **WHEN** 回归样例包含老师反复推进的推导、例题、关键对比或概念主线
- **THEN** review 必须允许该 section 使用正常或完整预算
- **AND** 过滤流程不得误删必要的策略 contribution
