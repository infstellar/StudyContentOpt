## ADDED Requirements

### Requirement: 系统必须为 period section planner 提供最小必要输入上下文
系统 MUST 为 period section planner 提供最小必要输入上下文。该上下文 MUST 通过 planner 专用的 `SectionPlanningContext` 或等价结构表达，并至少包含当前 period 的元信息、period summary、chunk 摘要以及受限的可引用 subtitle / slide 证据清单；系统 MUST 允许 planner 在不读取原始资料解释层、PPT 逐页解说、原始字幕拼接文本或其他面向用户展示内容的前提下完成 base section plan 规划。

#### Scenario: planner 仅依赖最小必要上下文
- **WHEN** 系统为某个 period 生成 base section plan
- **THEN** planner 必须能够只基于 period 元信息、period summary、chunk 摘要和可引用来源证据清单完成规划
- **AND** planner 不得依赖原始资料解释层 companion、PPT 逐页解说或原始字幕拼接文本才能输出合法结果

#### Scenario: 可引用来源证据清单仍然可见
- **WHEN** planner 为某个 section 选择来源范围
- **THEN** 系统必须向 planner 提供当前 period 的合法 `subtitle_id` 与 `slide_id` 清单，并在清单内携带字幕文本与 PPT 轻量内容
- **AND** planner 只能在这些清单内选择 `source_subtitle_ids` 与 `source_slide_ids`

#### Scenario: planner 使用专用上下文对象
- **WHEN** 系统构造 section planner 输入
- **THEN** 系统必须使用 `SectionPlanningContext` 或等价 planner 专用结构
- **AND** 系统不得把 `SinglePeriodStrategyContext` 作为 planner 的默认输入对象

### Requirement: 系统不得把面向用户展示的解释性内容作为 section planner 输入
系统 MUST NOT 把原始资料解释层 companion、PPT 逐页解说、普通课件参考块或原始字幕拼接文本作为 base section planner 的必要输入。系统 MAY 在调试或人工排查场景下单独查看这些内容，但这些内容 MUST NOT 进入默认 section planning prompt，也 MUST NOT 作为 planner 的语义前提。

#### Scenario: section planning prompt 不包含展示层重复内容
- **WHEN** 系统构造 section planning prompt
- **THEN** prompt 中不得出现原始资料解释层 companion 的正文、PPT 逐页解说块、课件参考块或原始字幕拼接文本
- **AND** prompt 仍然可以保留结构化的可引用来源证据清单

#### Scenario: 展示层内容只服务展示链路
- **WHEN** viewer 或 cite 详情需要显示原始资料解释内容
- **THEN** 系统可以继续使用原始资料解释层和原始字幕 / PPT 展示数据
- **AND** 这些内容不得因此被要求回流到 section planner
