# quiz-strategy Specification

## Purpose
TBD - created by archiving change add-quiz-strategy. Update Purpose after archive.
## Requirements
### Requirement: Quiz strategy MUST emit one structured practice card per period

系统 MUST 提供 `quiz` 教学策略，用于为单个 period 生成快速理解检查练习。每个 quiz fragment MUST 表示一个 period 内练习卡；当 quiz 策略被分配到某个 period 且内容适合出题时，系统 MUST 输出一个 quiz fragment；当内容不适合出题时，系统 MAY 输出空结果。

#### Scenario: Quiz 策略生成 period 练习卡
- **WHEN** `quiz` 策略被分配到一个包含可检查理解点的 period
- **THEN** 系统输出一个 `strategy_name` 为 `quiz` 的 `StrategyFragment`
- **AND** 该 fragment 映射为一个 period 内练习卡

#### Scenario: Quiz 策略跳过不适合出题的 period
- **WHEN** `quiz` 策略被分配到一个内容过少、纯过渡或不适合快速检查的 period
- **THEN** 系统允许该策略返回空 fragment 列表

### Requirement: Quiz card MUST contain bounded independently answerable questions

每个 quiz 练习卡 MUST 包含 1 到 4 个小问。每个小问 MUST 能独立作答并独立展示反馈。第一版每个小问 MUST 使用单选题形态；系统 MUST 允许 LLM 根据 period 内容自主决定小问之间的组织方式，而不得强制固定递进模板。

#### Scenario: Quiz 小问数量受控
- **WHEN** quiz 策略为一个 period 生成练习卡
- **THEN** 该练习卡包含不少于 1 个且不多于 4 个小问

#### Scenario: Quiz 小问独立作答
- **WHEN** 用户在 quiz 练习卡中回答任意一个小问
- **THEN** 系统可以只针对该小问展示作答结果和反馈
- **AND** 其他小问的作答状态不依赖该小问

#### Scenario: Quiz 第一版仅支持单选题
- **WHEN** quiz 策略生成任意小问
- **THEN** 该小问必须提供单选选项
- **AND** 该小问必须只有一个正确选项

### Requirement: Quiz structured payload MUST preserve answer feedback data

quiz fragment MUST 在结构化载荷中保存可机器读取的题干、选项、正确答案、提示和解析。系统 MUST 使用带 `kind` 判别的结构化载荷表达 quiz 数据，且 `kind` MUST 为 `quiz`。

#### Scenario: Quiz fragment 携带结构化载荷
- **WHEN** quiz 策略生成一个练习卡 fragment
- **THEN** 该 fragment 的 `structured_payload.kind` 为 `quiz`
- **AND** 结构化载荷包含每个小问的题干、选项、正确答案、提示和解析

#### Scenario: Quiz 反馈不依赖 Markdown 解析
- **WHEN** viewer 渲染 quiz 练习卡并展示作答反馈
- **THEN** viewer 必须直接消费 quiz 结构化载荷
- **AND** viewer 不得从 Markdown `content` 中反向解析正确答案或解析

### Requirement: Quiz answers MUST NOT enter article composition

quiz 的正确答案、提示和解析 MUST NOT 进入主正文 composition 输入。系统 MUST 保证用户在阅读主正文时不会因为 LLM-B 融合结果提前看到 quiz 的正确答案或解析。

#### Scenario: Quiz 答案不出现在正文融合输入
- **WHEN** 系统准备调用 period 内正文 composition
- **THEN** quiz fragment 中的正确答案、提示和解析不得出现在传给 LLM-B 的输入中

#### Scenario: Quiz 答案通过交互反馈展示
- **WHEN** 用户在 quiz 练习卡中作答或请求查看反馈
- **THEN** 系统通过 quiz 交互组件展示正确答案、提示或解析
- **AND** 该展示不依赖正文 section 已经包含这些内容

### Requirement: Quiz fragments MUST keep citation provenance

quiz fragment MUST 继续分配稳定的 `cite_id`，并 MUST 保留其实际参考的字幕与 PPT provenance。viewer MUST 能让用户从 quiz 练习卡查看题目依据的来源信息。

#### Scenario: Quiz fragment 拥有 cite id
- **WHEN** quiz fragment 进入 assembly 后续链路
- **THEN** 系统为该 fragment 分配稳定的 `cite_id`

#### Scenario: Quiz 练习卡展示来源依据
- **WHEN** 用户查看 quiz 练习卡的来源依据
- **THEN** viewer 展示该 quiz fragment 对应的字幕来源和 PPT 来源
- **AND** 来源信息来自 fragment 的 provenance 字段

