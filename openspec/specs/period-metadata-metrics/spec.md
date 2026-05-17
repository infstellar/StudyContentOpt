# period-metadata-metrics Specification

## Purpose
定义 period 级 metadata/metrics 的产出与展示契约，确保真实时长、正文输出文本单位数、预测阅读用时及其统计方法能以稳定字段提供给 viewer 和下游系统。

## Requirements

### Requirement: 系统必须为每个 period 产出可复用的 metadata/metrics
系统 MUST 在最终学习材料产物中为每个 period 提供独立的 metadata/metrics 记录，并通过稳定的 `period_id` 与具体 period 关联。该记录 MUST 至少包含当前 period 的实际时长、输出文本单位数、预测用时以及对应的方法标识；该能力 MUST 允许未来在不破坏既有字段含义的前提下增量扩展更多 period 级指标。

#### Scenario: 最终产物为每个 period 输出独立 metadata 记录
- **WHEN** assembly 阶段成功生成包含多个 period 的 `learning_material.json`
- **THEN** 系统必须在产物中为每个 `period_id` 提供对应的 period metadata/metrics 记录，而不能只提供课程级汇总统计

#### Scenario: period metadata 使用稳定的字段和方法标识
- **WHEN** 下游系统读取某个 period 的 metadata/metrics
- **THEN** 它必须能够同时获得数值字段与用于解释这些数值的统计/估算方法标识

### Requirement: 系统必须输出当前 period 的实际时长
系统 MUST 为每个 period 产出 `actual_duration_seconds` 或其等价字段，用于表达该 period 在原课程中的真实覆盖时长。该值 MUST 基于 period 的时间边界计算，而不得依赖最终 section 文本长度或前端侧估算结果。

#### Scenario: 实际时长来自 period 时间边界
- **WHEN** 某个 period 具有有效的 `start_ts` 和 `end_ts`
- **THEN** 系统必须基于这两个边界计算该 period 的实际时长并写入其 metadata/metrics

#### Scenario: 实际时长与预测用时分离
- **WHEN** 某个 period 同时存在真实时长和基于文本的预测用时
- **THEN** 系统必须把这两个值分别输出，且不得用预测用时覆盖真实时长字段

### Requirement: 系统必须按统一口径统计当前 period 的输出文本单位数
系统 MUST 基于当前 period 的正文层最终 section 统计 `output_text_unit_count` 或其等价字段。该统计 MUST 只包含被定义为正文主线的内容，而 MUST 排除原始资料解释层及其派生 companion 视图，即使这些内容仍显示在同一个 period 页面中。该统计 MUST 使用统一的清洗口径去除 cite 标记和不参与阅读的 Markdown 展示标记，并为中英混排内容提供稳定的一致结果；系统 MUST 同时输出用于解释该统计规则的方法标识。

#### Scenario: 输出文本单位数基于当前 period 的正文 section 聚合
- **WHEN** 某个 period 对应多个正文层 `within_period` section
- **THEN** 系统必须按该 period 的全部正文层最终 section 聚合统计输出文本单位数
- **AND** 不能只取单个 section 或课程全局正文

#### Scenario: 原始资料解释层不计入输出文本单位数
- **WHEN** 某个 period 同时存在正文 section 与原始资料解释层 companion 内容
- **THEN** 系统必须只统计正文层 section 的文本单位数
- **AND** 原始资料解释层及其 period 开头 companion 视图不得增加 `output_text_unit_count`

#### Scenario: 统计结果不应被 cite 标记直接污染
- **WHEN** 最终 section 内容中包含 `[cite:...]` 或其他阅读辅助标记
- **THEN** 系统必须在统计输出文本单位数前按统一规则去除这些不属于阅读正文的标记

### Requirement: 系统必须基于输出文本单位数提供预测用时
系统 MUST 为每个 period 产出 `estimated_duration_seconds` 或其等价字段，用于表达基于当前正文层输出文本单位数推算的阅读用时。该值 MUST 基于统一、可配置的估算方法生成，并通过独立方法标识声明其为估算结果，而不是课程真实时长；原始资料解释层及其派生 companion 视图 MUST NOT 影响该估算结果。

#### Scenario: 预测用时来自统一的估算方法
- **WHEN** 系统已经得到某个 period 的正文层输出文本单位数
- **THEN** 系统必须依据统一的估算规则计算该 period 的预测用时
- **AND** 输出相应的方法标识

#### Scenario: 预测用时在展示和消费时保持估算语义
- **WHEN** viewer 或下游系统读取某个 period 的预测用时
- **THEN** 该字段必须以“预测/估算”语义暴露
- **AND** 不得被命名或展示为课程真实讲解时长

#### Scenario: 原始资料解释层不影响预测用时
- **WHEN** 某个 period 的原始资料解释层内容增多或减少，但正文层 section 保持不变
- **THEN** 该 period 的 `estimated_duration_seconds` 必须保持不变
- **AND** 系统不得把 companion 内容长度折算进阅读时长估算

### Requirement: viewer 必须以独立 Period Metadata 卡片展示当前 period 指标，并兼容历史产物
viewer MUST 在右侧信息区新增独立的 `Period Metadata` 卡片，用于展示当前选中 period 的实际时长、输出文本单位数和预测用时；viewer MUST 保留现有课程级 Metadata 卡片不变。对于缺失 period metadata/metrics 的历史产物，viewer MUST 保持页面可用，不得因缺少新字段而导致接口或页面报错。

#### Scenario: 当前 period 切换后卡片展示对应指标
- **WHEN** 用户在 viewer 中切换当前选中的 period
- **THEN** `Period Metadata` 卡片必须更新为该 period 对应的 metadata/metrics，而课程级 Metadata 卡片继续展示整门课统计

#### Scenario: 历史产物缺失新字段时页面仍可正常打开
- **WHEN** viewer 读取的 `learning_material.json` 不包含新的 period metadata/metrics 字段
- **THEN** 页面必须仍能正常渲染，并以空态、缺省展示或不展示 period 指标的方式兼容该历史产物
