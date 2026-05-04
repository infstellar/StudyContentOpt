## ADDED Requirements

### Requirement: viewer 正文字号必须统一驱动核心阅读内容
viewer MUST 使用单一的正文字号来源驱动核心阅读内容的展示字号。该联动范围 MUST 至少覆盖主阅读区 section 正文、当前 period 的 `Period Summary`，以及 cite pinned modal 中的 fragment / source 来源正文。

#### Scenario: 调整正文字号时 summary 同步变化
- **WHEN** 用户在 viewer 中修改正文字号
- **THEN** 当前 period 的 `Period Summary` 必须与主阅读区 section 正文同步按新的字号展示

#### Scenario: 调整正文字号时 cite 来源正文同步变化
- **WHEN** 用户在 viewer 中修改正文字号
- **AND** 用户打开某个 cite pinned modal
- **THEN** 该 cite 的来源正文必须与主阅读区 section 正文同步按新的字号展示

### Requirement: viewer 正文字号必须覆盖 cite 证据中的解释文本
viewer MUST 让正文字号联动覆盖 cite 证据面板中的解释类阅读文本，包括字幕 explanation，以及 PPT 证据中的解释性文本如 `vlm_summary` 和 `formula_notes`。

#### Scenario: 字幕解释文本随正文字号联动
- **WHEN** 某个 cite 详情包含字幕 explanation
- **AND** 用户调整 viewer 正文字号
- **THEN** 字幕 explanation 必须按新的阅读字号展示

#### Scenario: PPT 解释文本随正文字号联动
- **WHEN** 某个 cite 详情包含 `vlm_summary` 或 `formula_notes`
- **AND** 用户调整 viewer 正文字号
- **THEN** 这些解释性文本必须按新的阅读字号展示

### Requirement: 非阅读元信息元素不得被纳入字号联动范围
viewer MUST NOT 因这次阅读字号联动而放大或缩小操作型与元信息元素，包括按钮、badge、时间戳、页码、标签和 provenance 统计摘要。

#### Scenario: 调整正文字号不改变 cite 元信息密度
- **WHEN** 用户在 viewer 中修改正文字号
- **THEN** cite pinned modal 中的按钮、时间戳、页码与 meta 标签不得被视为阅读正文的一部分参与同一字号联动

#### Scenario: 调整正文字号不引入新的独立控制入口
- **WHEN** 系统提供 viewer 阅读字号控制
- **THEN** 用户必须继续通过现有单一正文字号入口控制联动范围
- **AND** 系统不得新增单独的 summary 字号或 cite 弹层字号配置入口
