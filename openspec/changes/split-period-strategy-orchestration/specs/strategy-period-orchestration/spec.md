## ADDED Requirements

### Requirement: 系统必须逐 period 编排 single-period 策略例外
系统 MUST 以单个 period 为单位调用策略编排器判断 `single_period` 策略例外。每次 period 级编排 MUST 只要求模型返回当前 period 的默认策略排除项和 optional 策略启用项，不得要求模型在同一次响应中判断其他 period 的策略计划。

#### Scenario: 每个 period 独立调用编排器
- **WHEN** 内容内核包含多个 period 且存在可自动执行的 `single_period` 策略
- **THEN** 系统为每个 period 构造独立的 period 级策略编排输入
- **AND** 每次编排输入只包含当前 period 的编排上下文和 single-period 策略目录

#### Scenario: period 编排输出不得跨 period 生效
- **WHEN** period 级编排响应包含不属于当前 period 的 period id
- **THEN** 系统忽略该跨 period 输出
- **AND** 该输出不得改变其他 period 的策略计划

### Requirement: period 级策略编排必须沿用现有并发配置
系统 MUST 允许 period 级策略编排并发执行，并且 MUST 沿用现有 LLM 最大并发配置控制并发数，不得新增专用于策略编排的并发开关。并发 worker MUST 只返回自身 period 的编排响应，最终策略计划 MUST 由主线程统一归一化和合并。

#### Scenario: period 编排使用现有最大并发配置
- **WHEN** 内容内核包含多个 period 且 `llm_max_parallel_calls` 大于 1
- **THEN** 系统使用现有统一并发工具执行 period 级策略编排任务
- **AND** 最大并发数来自 `llm_max_parallel_calls`

#### Scenario: 并发 worker 不直接修改共享策略计划
- **WHEN** period 级策略编排任务并发执行
- **THEN** 每个 worker 只返回当前 period 的结构化编排响应
- **AND** 系统在主线程统一合并响应并生成策略计划

### Requirement: period 编排必须保留默认全分配和保守例外语义
系统 MUST 先由代码为每个 period 构造默认策略计划，再应用 period 级编排器返回的有效排除项和有效 optional 启用项。无效、无理由、未知 period、未知策略、作用域不匹配或违反强制基线规则的输出 MUST 被保守忽略。

#### Scenario: 没有有效排除项时保留默认计划
- **WHEN** 某个 period 的编排响应没有返回有效排除项
- **THEN** 该 period 保留所有默认启用且可自动执行的 `single_period` 策略

#### Scenario: 有效 optional 启用项加入当前 period
- **WHEN** 某个 period 的编排响应为默认关闭的 optional `single_period` 策略返回有效启用项和非空原因
- **THEN** 系统把该 optional 策略加入当前 period 的策略计划
- **AND** 系统保留该启用原因用于诊断

#### Scenario: 无效排除项不影响默认计划
- **WHEN** 某个 period 的编排响应尝试排除强制基线策略或返回空白原因
- **THEN** 系统忽略该排除项
- **AND** 对应策略仍保留在该 period 的策略计划中

### Requirement: 系统必须独立编排 all-periods 策略
系统 MUST 将 `all_periods` 策略判断从 period 级编排中拆出。全局策略编排 MUST 使用整课上下文和全局策略目录，并且只返回 `global_strategy_names`。

#### Scenario: 全局策略只由全局编排决定
- **WHEN** 策略注册表包含 `all_periods` 策略
- **THEN** 系统使用独立的全局策略编排调用判断是否执行这些策略
- **AND** period 级编排响应不得决定 `global_strategy_names`

#### Scenario: 没有全局策略时跳过全局 LLM 调用
- **WHEN** 策略注册表没有任何 `all_periods` 策略
- **THEN** 系统不得为了全局策略编排调用 LLM
- **AND** `global_strategy_names` 为空列表

### Requirement: 策略编排必须使用拆分后的 operation_name
系统 MUST 使用 `period_strategy_orchestration` 作为 period 级策略编排的 LLM operation_name，并使用 `global_strategy_orchestration` 作为全局策略编排的 LLM operation_name。两个 operation MUST 在 `config/llm_route_chains.yaml` 与 `config/llm_route_chains.example.yaml` 中登记，并默认路由到 OpenAI `gpt-5.5`。旧 `strategy_orchestration` 路由项 MUST 从两个路由配置文件中删除，不得保留历史兼容路由或注释。

#### Scenario: period 级编排使用专用 operation
- **WHEN** 系统为某个 period 调用策略编排 LLM
- **THEN** 该调用的 operation_name 是 `period_strategy_orchestration`
- **AND** 路由配置将该 operation 指向 OpenAI `gpt-5.5`

#### Scenario: 全局编排使用专用 operation
- **WHEN** 系统调用全局策略编排 LLM
- **THEN** 该调用的 operation_name 是 `global_strategy_orchestration`
- **AND** 路由配置将该 operation 指向 OpenAI `gpt-5.5`

#### Scenario: 旧路由项被彻底删除
- **WHEN** 检查 `config/llm_route_chains.yaml` 与 `config/llm_route_chains.example.yaml`
- **THEN** 两个配置文件都不包含 `strategy_orchestration` 路由项
- **AND** 两个配置文件都不保留旧 `strategy_orchestration` 的历史兼容注释

### Requirement: 策略计划输出必须保持下游兼容
系统 MUST 将拆分后的 period 级编排结果和全局编排结果汇总为现有策略计划结构，使下游策略执行节点无需改变核心消费方式。

#### Scenario: 汇总结果包含 period 和 global 策略字段
- **WHEN** period 级编排和全局编排完成
- **THEN** 系统输出的策略计划包含 `period_strategy_map`
- **AND** 系统输出的策略计划包含 `global_strategy_names`
- **AND** 系统输出的策略计划保留有效的 period 排除与启用诊断信息
