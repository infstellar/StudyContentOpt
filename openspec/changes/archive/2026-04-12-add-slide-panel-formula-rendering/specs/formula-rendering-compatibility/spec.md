## ADDED Requirements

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
