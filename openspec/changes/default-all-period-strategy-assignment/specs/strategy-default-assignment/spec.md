## ADDED Requirements

### Requirement: 系统必须默认把默认启用的自动单 period 策略分配到所有 period
系统 MUST 在策略编排归一化阶段，为每个 period 构造默认策略计划，默认包含所有已注册、默认启用且可自动离线执行的 `single_period` 策略。强制基线策略 MUST 保持稳定排序，并且 manual-only、on-demand 或 optional 策略 MUST NOT 因默认全分配而进入离线自动计划。

#### Scenario: 没有排除项时全量分配
- **WHEN** 内容内核包含多个 period，策略注册表包含多个默认启用的自动 `single_period` 策略，且 LLM-A 没有返回有效排除项
- **THEN** 每个 period 的策略计划包含所有默认启用的自动 `single_period` 策略
- **AND** 强制基线策略排在该 period 策略列表的稳定位置

#### Scenario: 手动与 optional 策略不会自动分配
- **WHEN** 策略注册表中存在只能由显式用户动作、on-demand 服务触发或默认关闭的 optional 策略
- **THEN** 默认 period 策略计划不包含该策略

### Requirement: LLM-A 必须只负责声明带理由的排除项
策略编排 prompt 和结构化输出 MUST 表达 LLM-A 的职责是声明不适合执行的 period-strategy 排除项，而不是自由选择要执行的策略。每个排除项 MUST 包含 period id、strategy name 和非空原因。

#### Scenario: LLM-A 排除内容极少的 period 策略
- **WHEN** 某个 period 只有寒暄、过渡或信息量极少，LLM-A 返回该 period 上某个非强制策略的排除项并提供原因
- **THEN** 系统从该 period 的默认策略列表中移除该策略
- **AND** 系统保留该排除原因用于诊断

#### Scenario: LLM-A 没有理由时不得排除
- **WHEN** LLM-A 返回缺少原因或原因为空白的排除项
- **THEN** 系统忽略该排除项
- **AND** 对应策略仍保留在该 period 的策略计划中

### Requirement: 无效排除项必须保守忽略
系统 MUST 对 LLM-A 返回的排除项进行归一化校验。未知 period、未知策略、非 single-period 策略、不可自动执行策略、重复排除项和强制基线策略排除项 MUST 被忽略，并保留默认分配。

#### Scenario: LLM-A 尝试排除强制基线策略
- **WHEN** LLM-A 返回排除 `statement` 或其他强制基线策略的排除项
- **THEN** 系统忽略该排除项
- **AND** 强制基线策略仍出现在每个 period 的策略计划中

#### Scenario: LLM-A 返回未知策略排除项
- **WHEN** LLM-A 返回不存在于策略注册表的 strategy name
- **THEN** 系统忽略该排除项
- **AND** 不影响该 period 的其他默认策略分配

### Requirement: LLM-A 必须只通过带理由的启用项加入 optional 策略
策略编排 prompt 和结构化输出 MUST 表达 optional `single_period` 策略默认不分配。LLM-A 只有在明确认为某个 period 需要 optional 策略时，才能返回 period-strategy 启用项。每个启用项 MUST 包含 period id、strategy name 和非空原因。

#### Scenario: LLM-A 启用 FAQ 澄清常见误区
- **WHEN** `faq` 是默认关闭的 optional `single_period` 策略，且 LLM-A 返回某个 period 上 `faq` 的启用项并提供原因
- **THEN** 系统把 `faq` 加入该 period 的策略计划
- **AND** 系统保留该启用原因用于诊断

#### Scenario: LLM-A 没有理由时不得启用 optional 策略
- **WHEN** LLM-A 返回缺少原因或原因为空白的 optional 策略启用项
- **THEN** 系统忽略该启用项
- **AND** 对应 optional 策略不进入该 period 的策略计划

#### Scenario: LLM-A 尝试通过 inclusion 加入默认启用策略
- **WHEN** LLM-A 返回某个默认启用策略的启用项
- **THEN** 系统忽略该启用项
- **AND** 该策略是否存在仍由默认分配和排除规则决定
