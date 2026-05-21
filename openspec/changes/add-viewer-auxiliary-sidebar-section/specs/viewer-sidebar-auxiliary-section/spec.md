## ADDED Requirements

### Requirement: viewer MUST render an auxiliary sidebar section separate from periods
系统 MUST 在左侧栏的 `Periods` 之后渲染一个独立的辅助侧栏区。该区域 MUST 不属于 `periods` 列表，不得复用 period card 的语义。辅助侧栏区 MUST 使用用户可见标题“附加内容”（或等价本地化文案），并支持一个或多个入口；入口展示顺序 MUST 与后端返回顺序一致。

#### Scenario: 材料包含辅助入口
- **WHEN** 当前材料包含至少一个辅助入口数据
- **THEN** viewer MUST 在 `Periods` 下方显示独立的辅助侧栏区
- **AND** 辅助侧栏区 MUST 使用与 period 列表不同的标题或等价语义标签
- **AND** 点击辅助入口时 MUST NOT 改写 `periods[]` 的内容

#### Scenario: 历史材料没有辅助数据
- **WHEN** viewer 读取的历史材料没有任何辅助入口数据
- **THEN** viewer MUST 继续正常打开材料
- **AND** 辅助侧栏区 MUST 显示空状态或等价的占位状态
- **AND** 页面 MUST NOT 因缺失辅助数据而报错

### Requirement: viewer MUST surface administrative subtitles as the first auxiliary entry
系统 MUST 将所有标记为 `administrative` 的字幕条目汇总为名为“行政安排”的辅助入口。该入口 MUST 以 subtitle 为最小展示单元逐条展示，并按 `period` 顺序与字幕开始时间顺序排列。每条条目 MUST 公开原始字幕文本、`subtitle_id`、`period_id`、时间范围以及来源标记；viewer MUST NOT 将这些条目改写为 period 内容或先聚合成更少的卡片。

#### Scenario: 材料包含行政字幕
- **WHEN** 某份材料包含一个或多个 `administrative` 标记字幕
- **THEN** viewer MUST 在“行政安排”入口下展示这些字幕条目
- **AND** 条目 MUST 按 `period` 顺序和时间顺序排列
- **AND** 每条条目 MUST 仍可回指到原始 `subtitle_id`

#### Scenario: 材料没有行政字幕
- **WHEN** 当前材料没有任何 `administrative` 标记字幕
- **THEN** viewer MUST 仍能渲染“行政安排”入口的空状态
- **AND** 页面 MUST NOT 将其它 period 内容错误归入该入口

### Requirement: auxiliary entries MUST preserve reading flow semantics
系统 MUST 将辅助入口视为 material-level 的附加导航数据，不得将其合并进 `periods[]`、`sections[]` 或 `course_overview`。辅助入口的展示 MUST 不影响 period 统计、正文渲染或提问锚点语义；用户在辅助入口与 period 之间切换时，原有阅读流 MUST 保持可恢复。

#### Scenario: 用户在辅助入口和 period 之间切换
- **WHEN** 用户先打开辅助入口，再返回某个 period
- **THEN** viewer MUST 恢复原有 period 阅读流
- **AND** 辅助视图 MUST NOT 修改任何已持久化的阅读材料数据
