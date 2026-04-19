## MODIFIED Requirements

### Requirement: 历史产物与引用来源必须被兼容清洗
系统 MUST 在构造 viewer 所需数据时，对历史学习材料中的 `section.content`、`section.content_with_cite`、`fragment.content` 以及引用详情使用的 `preview_text`、`full_text` 执行与正文一致的控制字符清理和纯公式 fenced block 兼容处理。系统 MUST 同时把 cite 证据面板中会直接展示的 provenance 文本字段纳入同一清洗范围，包括字幕原文 / explanation，以及 slide 的 `extracted_text`、`vlm_summary` 与 `formula_notes` 或其等价展示字段。

#### Scenario: 历史 section 正文被兼容输出
- **WHEN** webapp 读取历史 `learning_material.json`，且 `section.content` 或 `section.content_with_cite` 中仍含有纯公式 fenced block 或非法控制字符
- **THEN** API 返回给 viewer 的内容必须已经完成兼容清洗，使右侧阅读栏显示为正常公式和干净正文

#### Scenario: 引用来源详情被兼容输出
- **WHEN** 历史产物的 `fragment.content`、`preview_text` 或 `full_text` 中存在纯公式 fenced block 或非法控制字符
- **THEN** API 返回的引用来源详情必须输出为可正常渲染公式的兼容内容，且不显示控制字符

#### Scenario: cite 证据项文本在 API 输出前被兼容清洗
- **WHEN** cite 证据面板中使用的字幕 explanation、slide `extracted_text`、`vlm_summary` 或 `formula_notes` 包含纯公式 fenced block 或非法控制字符
- **THEN** API 返回给 viewer 的这些字段必须已经完成兼容清洗
- **AND** 前端不得再直接暴露未经清洗的原始源码字符串

### Requirement: 前端必须提供窄范围渲染兜底
viewer 前端 MUST 在渲染 Markdown 时保留一层与后端兼容规则一致的窄范围兜底处理，用于修正未经过后端清洗的旧数据或异常数据；该兜底只可作用于高度确定为纯公式展示块的 fenced block。该规则 MUST 同时覆盖正文、引用来源详情以及 cite 证据面板中按 Markdown 呈现的证据项文本。

#### Scenario: 前端修正未清洗的历史内容
- **WHEN** 前端接收到的正文或引用来源详情仍包含满足纯公式判定条件的 fenced block
- **THEN** 前端必须在 Markdown 渲染前将其改写为 MathJax 可识别的展示公式格式

#### Scenario: 前端修正 cite 证据项中的异常公式文本
- **WHEN** 前端接收到的某个 cite 证据项文本仍包含满足纯公式判定条件的 fenced block
- **THEN** 该证据项在 viewer 中必须显示为已排版公式，而不是原始代码块文本

#### Scenario: 前端不误伤非公式 fenced block
- **WHEN** 前端接收到的 fenced block 不满足纯公式判定条件
- **THEN** 前端必须继续按普通 Markdown 代码块渲染该内容
