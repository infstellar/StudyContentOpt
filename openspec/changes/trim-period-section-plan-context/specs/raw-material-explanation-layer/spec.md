## MODIFIED Requirements

### Requirement: 系统必须将原始资料解释层与正文策略层硬分离
系统 MUST 将原始资料解释相关数据建模为独立的原始资料解释层，而不能继续把它作为必选教学策略、正文融合输入或正文 section 核心对象的一部分。正文策略层 MUST 继续以原始字幕与 canonical slide semantics 为生成依据；原始资料解释层 MUST 通过稳定的 `period_id`、`subtitle_id` 与 `slide_id` 与原始来源建立关联，但不得反向作为正文生成输入，也不得作为 base section planning 的必要输入。

#### Scenario: 同一 period 同时存在正文层与解释层
- **WHEN** 某个 period 同时生成正文 section 和原始资料解释内容
- **THEN** 系统必须把两者写入不同的语义通道
- **AND** 正文融合链路不得把原始资料解释层当作普通策略片段再次编排

#### Scenario: 正文策略继续直接消费原始来源
- **WHEN** 正文策略为某个 period 生成 fragment
- **THEN** 系统必须继续以原始字幕与 canonical slide semantics 作为输入依据
- **AND** 系统不得要求正文策略读取字幕解释单元作为额外生成前置条件

#### Scenario: section planner 不得把解释层当作必需输入
- **WHEN** 系统为某个 period 生成 base section plan
- **THEN** 系统不得把原始资料解释层作为 section planner 的必要输入
- **AND** planner 仍然可以通过字幕和 slide 的结构化可引用证据清单完成规划
