# formula-rendering-compatibility Specification

## Purpose
TBD - created by archiving change fix-right-panel-formula-rendering. Update Purpose after archive.
## Requirements
### Requirement: 学习材料内容必须输出为可渲染的数学正文
系统 MUST 在学习材料正文进入 viewer 之前清理非法控制字符，并将满足保守判定条件的纯公式 fenced block 改写为 MathJax 可渲染的展示公式定界格式 `\[ ... \]`。该判定仅适用于语言标签为空、`markdown`、`tex` 或 `latex`，且正文包含 TeX 命令、不包含 cite 标记、不包含自然语言中文字符、也不包含新的代码围栏的 fenced block。

#### Scenario: 纯公式 fenced block 被改写为展示公式
- **WHEN** section 正文中包含仅由 TeX 公式组成、且满足保守判定条件的 fenced block
- **THEN** 系统必须在输出到 viewer 前将该 fenced block 改写为 `\[ ... \]` 展示公式，而不是保留为代码块

#### Scenario: 普通代码块保持原样
- **WHEN** section 正文中包含 `python` 等代码示例，或 fenced block 内含自然语言说明、cite 标记、非公式字符
- **THEN** 系统必须保留该代码块原始语义，不得将其改写为数学展示块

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

### Requirement: 新生成内容必须被约束为数学定界格式
系统 MUST 在生成学习材料正文的相关 prompt 中明确要求：涉及公式时使用 MathJax 数学定界符，不得将公式写入 fenced code block；如果模型输出仍违反该要求，系统 MUST 在 assembly 阶段对最终正文执行确定性规范化后再落库。

#### Scenario: Prompt 对公式输出格式施加约束
- **WHEN** 系统生成包含数学公式的 section 内容
- **THEN** 相关 prompt 必须明确要求使用 MathJax 定界符并禁止 fenced code block 形式的公式

#### Scenario: 模型回退到错误格式时仍被修正
- **WHEN** 模型输出的最终 section 内容仍然包含满足判定条件的纯公式 fenced block
- **THEN** 系统必须在入库前将其规范化为 MathJax 可渲染的展示公式格式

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

### Requirement: Slide 文本输出必须与正文共享公式兼容清洗
系统 MUST 在构造 viewer `slides[]` 数据时，对 `vlm_summary` 和 `extracted_text` 复用与正文一致的 Markdown 兼容清洗规则，移除非法控制字符，并把满足保守判定条件的纯公式 fenced block 改写为 MathJax 可渲染的展示公式定界格式。

#### Scenario: Slide 摘要在 API 输出前被兼容清洗
- **WHEN** 某个 slide 的 `vlm_summary` 包含非法控制字符，或包含满足纯公式判定条件的 fenced block
- **THEN** viewer material 详情接口返回的 `periods[].slides[].vlm_summary` 必须已经是清洗后的兼容 Markdown 文本

#### Scenario: OCR 提取文本在回退展示时仍可渲染公式
- **WHEN** 某个 slide 没有可用 `vlm_summary`，前端将回退使用 `extracted_text`，且该字段包含满足纯公式判定条件的 fenced block
- **THEN** viewer material 详情接口返回的 `periods[].slides[].extracted_text` 必须已经被改写为可被 MathJax 识别的兼容 Markdown 文本

### Requirement: Slides 面板与 slide 预览必须渲染公式文本
viewer 前端 MUST 让右侧 `Slides` 面板卡片摘要和 slide 预览弹层中的说明文本走 Markdown + MathJax 渲染链，并沿用与正文一致的窄范围公式兼容策略；不满足纯公式判定条件的内容必须继续按普通文本或普通 Markdown 语义展示。

#### Scenario: Slides 面板卡片显示可排版公式
- **WHEN** 当前 period 的某个 slide 摘要文本中包含 MathJax 定界符，或包含经过兼容清洗后的展示公式
- **THEN** 右侧 `Slides` 面板对应卡片必须显示为已排版公式，而不是原始反斜杠定界符或代码块文本

#### Scenario: 预览弹层与侧栏使用一致的公式展示规则
- **WHEN** 用户从 `Slides` 面板打开某个 slide 的预览弹层
- **THEN** 弹层中的摘要文本必须与侧栏卡片遵循同一份文本选择与公式渲染规则，不得出现一处可渲染、一处仍显示原始源码的情况

#### Scenario: 非公式 slide 摘要保持原有语义
- **WHEN** slide 摘要或提取文本只包含普通叙述文字、代码示例或不满足纯公式判定条件的 fenced block
- **THEN** 前端必须继续按普通文本或普通 Markdown 语义展示，不得误转换为展示公式
