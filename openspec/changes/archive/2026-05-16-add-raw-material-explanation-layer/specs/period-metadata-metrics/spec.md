## MODIFIED Requirements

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
