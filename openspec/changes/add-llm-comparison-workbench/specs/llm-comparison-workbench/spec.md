## ADDED Requirements

### Requirement: CLI MUST list reproducible targets from learning material artifacts

系统 MUST 提供开发调试用 CLI，用于从 `learning_material.json` 中列出可复现的 LLM 调用目标。该列表 MUST 以 artifact 的业务对象作为入口，而不是要求开发者直接知道 trace 文件路径。

#### Scenario: 列出 period 级融合目标
- **WHEN** 开发者执行对比工具的 list 命令并传入有效 `learning_material.json`
- **THEN** CLI 必须列出可用于 `within_period_composition` 复现的 period 目标
- **AND** 每个目标必须至少包含 `operation_name`、`period_id`、可用 fragment 数量、已有 section 数量和 trace 匹配状态

#### Scenario: artifact 不存在或格式不合法
- **WHEN** 开发者传入不存在的 artifact 路径或无法解析为 `LearningMaterial` 的 JSON 文件
- **THEN** CLI 必须返回非零退出码
- **AND** CLI 必须输出可读错误信息，不得创建 compare run 结果目录

### Requirement: Tool MUST resolve matching trace from artifact-selected target

系统 MUST 在开发者通过 artifact 选中目标后，继续查询 `.cache/llm_debug/<operation_name>/` 中匹配的历史 trace。trace 匹配 MUST 基于 operation 和目标身份字段，首版 `within_period_composition` MUST 支持按 `period_id` 匹配。

#### Scenario: 找到唯一匹配 trace
- **WHEN** 开发者选择 `within_period_composition` 的某个 `period_id`
- **AND** trace 目录中存在一条 `metadata.cache_input_payload.period_id` 与目标一致的 trace
- **THEN** 工具必须把该 trace 作为复现来源
- **AND** 运行报告必须记录 trace 文件路径、原始 provider/model 和 trace 最终状态

#### Scenario: 找到多条匹配 trace
- **WHEN** trace 目录中存在多条匹配同一 operation 和目标身份的 trace
- **THEN** 工具必须默认选择最新的一条 trace
- **AND** 工具必须在结果中记录匹配候选数量
- **AND** CLI 必须支持通过显式 trace 路径或 trace 标识指定要使用的 trace

#### Scenario: 找不到匹配 trace
- **WHEN** artifact 中存在目标但 trace 目录没有匹配记录
- **THEN** 工具必须允许降级到 artifact 重建路径
- **AND** 结果必须将复现来源标记为 `artifact_reconstructed`

### Requirement: Reproduction source MUST be explicit

每次对比运行 MUST 明确记录复现输入来源，避免把不同保真度的复现混为一谈。复现来源 MUST 使用稳定枚举：`exact_trace`、`trace_prompt` 或 `artifact_reconstructed`。

#### Scenario: 使用 trace invoke input
- **WHEN** 匹配 trace 中存在可用的 `metadata.invoke_input`
- **THEN** 工具必须优先使用该值作为模型调用输入
- **AND** 结果必须将 `reproduction_source` 标记为 `exact_trace`

#### Scenario: 使用 trace prompt
- **WHEN** 匹配 trace 缺少可用 `metadata.invoke_input` 但存在 `metadata.cache_input_payload.prompt`
- **THEN** 工具必须使用该 prompt 作为模型调用输入
- **AND** 结果必须将 `reproduction_source` 标记为 `trace_prompt`

#### Scenario: 从 artifact 重建输入
- **WHEN** 没有可用 trace 或开发者显式要求从 artifact 重建
- **THEN** 工具必须使用 artifact 中的业务对象按当前代码重建输入
- **AND** 结果必须将 `reproduction_source` 标记为 `artifact_reconstructed`

### Requirement: Workbench MUST run multiple model candidates without modifying main configuration

对比工具 MUST 支持在同一复现输入上运行多个 provider/model 候选。候选模型路由 MUST 仅在本次 CLI 进程内生效，不得写入 `.env`，不得改变 System A 主流程 operation 的默认配置。

#### Scenario: 多模型候选执行
- **WHEN** 开发者传入两个或更多候选模型
- **THEN** 工具必须对每个候选模型使用同一复现输入执行同一 operation
- **AND** 工具必须分别保存每个候选的结构化结果、错误信息或调用失败状态

#### Scenario: 候选模型失败
- **WHEN** 某个候选模型调用失败、超时或返回无法通过 schema 校验的结果
- **THEN** 工具必须保存该候选的失败记录
- **AND** 其他候选模型的执行结果不得被丢弃

### Requirement: Workbench MUST support within-period composition comparison in the first version

首版对比工具 MUST 支持 `within_period_composition` 复现和对比。该 operation 的 baseline MUST 来自 artifact 中目标 period 已有的 `sections`，输入 MUST 优先来自 trace；缺少 trace 时 MUST 能从该 period 的可组合 fragments 重建 prompt。

#### Scenario: 使用 artifact 选择融合目标并运行对比
- **WHEN** 开发者指定 artifact、`operation_name=within_period_composition` 和 `period_id`
- **THEN** 工具必须定位该 period 的 baseline sections
- **AND** 工具必须定位该 period 的 composable fragments 或 trace 输入
- **AND** 工具必须执行候选模型对比并保存结果

#### Scenario: period 没有可组合 fragment
- **WHEN** 开发者选择的 period 不存在可用于 LLM 融合的 fragment
- **THEN** 工具必须返回非零退出码或跳过该目标并报告原因
- **AND** 工具不得发起无意义的模型调用

### Requirement: Compare runs MUST be isolated from canonical artifacts and main flow

对比工具 MUST 将所有运行结果写入独立 compare run 目录，不得修改 canonical artifact、历史 trace、现有 LLM cache bucket、viewer 数据或 System A 主图状态。

#### Scenario: 对比结果独立落盘
- **WHEN** 对比运行完成或部分候选失败
- **THEN** 工具必须在 `artifacts/llm_compare_runs/<run_id>/` 或开发者指定输出目录中保存运行结果
- **AND** 结果目录必须包含请求参数、复现输入、trace 匹配信息、baseline、候选输出和报告文件

#### Scenario: 不修改主流程产物
- **WHEN** 对比工具运行
- **THEN** 输入 artifact 的内容不得被修改
- **AND** System A 主图不得被执行
- **AND** viewer 或 webapp API 行为不得发生变化

### Requirement: Compare report MUST be usable by humans and scripts

对比运行 MUST 同时输出机器可读 JSON 与人类可读 Markdown 报告。报告 MUST 能帮助开发者判断本次对比的输入来源、候选模型、baseline 和每个候选的主要结果。

#### Scenario: 生成报告
- **WHEN** 对比运行结束
- **THEN** 工具必须生成 `report.md`
- **AND** 工具必须生成包含完整结构化信息的 JSON 文件
- **AND** 报告必须包含 `operation_name`、目标身份、复现来源、候选模型列表、baseline 摘要、候选输出摘要和失败摘要
