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
系统 MUST 在构造 viewer 所需数据时，对历史学习材料中的 `section.content`、`section.content_with_cite`、`fragment.content` 以及引用详情使用的 `preview_text`、`full_text` 执行与正文一致的控制字符清理和纯公式 fenced block 兼容处理。

#### Scenario: 历史 section 正文被兼容输出
- **WHEN** webapp 读取历史 `learning_material.json`，且 `section.content` 或 `section.content_with_cite` 中仍含有纯公式 fenced block 或非法控制字符
- **THEN** API 返回给 viewer 的内容必须已经完成兼容清洗，使右侧阅读栏显示为正常公式和干净正文

#### Scenario: 引用来源详情被兼容输出
- **WHEN** 历史产物的 `fragment.content`、`preview_text` 或 `full_text` 中存在纯公式 fenced block 或非法控制字符
- **THEN** API 返回的引用来源详情必须输出为可正常渲染公式的兼容内容，且不显示控制字符

### Requirement: 新生成内容必须被约束为数学定界格式
系统 MUST 在生成学习材料正文的相关 prompt 中明确要求：涉及公式时使用 MathJax 数学定界符，不得将公式写入 fenced code block；如果模型输出仍违反该要求，系统 MUST 在 assembly 阶段对最终正文执行确定性规范化后再落库。

#### Scenario: Prompt 对公式输出格式施加约束
- **WHEN** 系统生成包含数学公式的 section 内容
- **THEN** 相关 prompt 必须明确要求使用 MathJax 定界符并禁止 fenced code block 形式的公式

#### Scenario: 模型回退到错误格式时仍被修正
- **WHEN** 模型输出的最终 section 内容仍然包含满足判定条件的纯公式 fenced block
- **THEN** 系统必须在入库前将其规范化为 MathJax 可渲染的展示公式格式

### Requirement: 前端必须提供窄范围渲染兜底
viewer 前端 MUST 在渲染 Markdown 时保留一层与后端兼容规则一致的窄范围兜底处理，用于修正未经过后端清洗的旧数据或异常数据；该兜底只可作用于高度确定为纯公式展示块的 fenced block。

#### Scenario: 前端修正未清洗的历史内容
- **WHEN** 前端接收到的正文或引用来源详情仍包含满足纯公式判定条件的 fenced block
- **THEN** 前端必须在 Markdown 渲染前将其改写为 MathJax 可识别的展示公式格式

#### Scenario: 前端不误伤非公式 fenced block
- **WHEN** 前端接收到的 fenced block 不满足纯公式判定条件
- **THEN** 前端必须继续按普通 Markdown 代码块渲染该内容

