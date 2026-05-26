## ADDED Requirements

### Requirement: section planner 必须谨慎使用讲授时长信号
系统 MUST 在 period section planning 阶段将老师讲授时长视为辅助证据，而不是 base section 数量的硬规则。section 数量 MUST 优先反映老师真正推进的教学重点、概念密度、推理步骤、例题复杂度、纠错澄清和明确强调。系统 MUST 明确约束 planner 不得仅因某段字幕持续时间较长就增加 base section。

#### Scenario: 长时间高信息内容可拆成多个 section
- **WHEN** 某个 period 中一段长时间内容包含多个独立教学动作，例如定义、推导、例题和纠错
- **THEN** section planner 必须允许将这些教学动作拆成多个 base sections
- **AND** 每个 base section 必须对应清晰的学习锚点

#### Scenario: 长时间低信息内容不得机械拆分
- **WHEN** 某段内容耗时较长但主要来自重复表达、课堂互动、行政事务、等待、闲聊或低信息密度表达
- **THEN** section planner 不得仅因耗时较长就增加 base section
- **AND** 该内容必须被合并到合适的相邻学习锚点，或在后续链路中作为非主线内容处理

### Requirement: section boundary rationale 必须解释强调与拆分依据
系统 MUST 要求每个 base section 的 `boundary_rationale` 说明该 section 成为独立学习锚点的依据。若 section 拆分受到老师长时间讲授或明确强调的影响，`boundary_rationale` MUST 说明对应的教学动作或内容密度依据。若长时间内容没有拆分，`boundary_rationale` MUST 能表达它仍属于同一学习动作、重复说明或低信息内容。

#### Scenario: 拆分依据包含教学动作
- **WHEN** planner 将一个长时间 period 拆成多个 base sections
- **THEN** 每个 section 的 `boundary_rationale` 必须说明其独立教学动作、学习目标或内容密度依据

#### Scenario: 未拆分长时间内容时给出解释
- **WHEN** planner 未将某段长时间内容拆成多个 base sections
- **THEN** 对应 section 的 `boundary_rationale` 必须能解释该内容为什么仍适合作为单一学习锚点

### Requirement: section plan 必须提供轻量异常提示
系统 MUST 对 section plan 产出执行非阻断 validation，并在发现可能影响重点分配质量的情况时记录 validation issue。validation MUST 不自动新增、删除、合并或重排 base sections。

#### Scenario: section plan 可能过粗
- **WHEN** 一个 period 字幕较多或持续时间较长，但 planner 只产出一个 base section
- **THEN** 系统必须记录非阻断 validation issue，提示该 section plan 可能忽略了老师重点分配

#### Scenario: 单个 section 覆盖范围过大
- **WHEN** 一个 base section 覆盖当前 period 中过大比例的合法字幕来源
- **THEN** 系统必须记录非阻断 validation issue，提示该 section 可能把多个学习重点压在一起

#### Scenario: section 缺少来源依据
- **WHEN** 一个 base section 没有任何合法 `source_subtitle_ids` 或 `source_slide_ids`
- **THEN** 系统必须记录非阻断 validation issue，提示该 section 的规划依据不足

#### Scenario: 低信息内容独立成主线 section
- **WHEN** 系统能通过 chunk 覆盖关系判断某个 base section 主要对应行政事务、课堂闲聊或转场内容
- **THEN** 系统必须记录非阻断 validation issue，提示该 section 可能不应作为 base section
