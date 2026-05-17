## ADDED Requirements

### Requirement: 结构化 LLM prompt 必须包含最小 JSON 示例
系统 MUST 为所有使用结构化输出 schema 的 LLM/VLM prompt 提供最小 JSON 示例。示例 MUST 展示目标 schema 的顶层字段和关键嵌套字段，并且 MUST 与该 prompt 实际传入的结构化 schema 语义一致。

#### Scenario: Period 摘要 prompt 展示 summary 外壳
- **WHEN** 系统构造 `period_summary` 的结构化 prompt
- **THEN** prompt 必须包含只带 `summary` 顶层字段的 JSON 对象示例
- **AND** prompt 必须明确禁止只返回裸摘要文本

#### Scenario: Quiz prompt 展示题目嵌套结构
- **WHEN** 系统构造 quiz 策略结构化 prompt
- **THEN** prompt 必须包含 `fragments`、`questions`、`question_id`、`prompt`、`options`、`option_id`、`text`、`correct_option_id` 等关键字段示例
- **AND** prompt 不得鼓励使用 `question`、`type`、`correct_answer` 等与内部 schema 不匹配的替代字段

#### Scenario: 列表型 schema 展示顶层列表字段外壳
- **WHEN** 某个结构化 schema 的顶层字段是列表，例如 `fragments`、`sections`、`period_assignments`、`subtitle_coverages`、`alignments`
- **THEN** 对应 prompt 的示例必须展示该列表字段的对象外壳，而不是只展示裸数组

### Requirement: 结构化输出示例必须带统一免责声明
系统 MUST 在每个结构化输出示例附近明确说明：示例只用于说明 JSON 外壳、字段名和嵌套形态；真实输出必须基于当前输入；模型不得沿用示例主题、内容、来源 id、题目答案或其它示例数据。

#### Scenario: 示例主题不得污染真实输出
- **WHEN** prompt 中使用微积分或其它假数据作为结构化输出示例
- **THEN** prompt 必须明确要求模型不要沿用示例主题、内容、来源 id 或答案
- **AND** prompt 必须要求真实输出基于当前 period、slide、字幕或用户问题等实际输入

#### Scenario: 来源 id 示例不得被当作真实 provenance
- **WHEN** 示例中包含 `source_subtitle_ids`、`source_slide_ids`、`subtitle_id`、`slide_id` 或其它来源字段
- **THEN** prompt 必须明确这些 id 仅为格式示例
- **AND** 真实输出仍必须从当前 prompt 提供的可引用来源列表中选择合法 id

### Requirement: 允许空结果的结构化 prompt 必须展示空结果形态
如果某个结构化输出允许返回空列表或无匹配结果，系统 MUST 在 prompt 中明确展示合法的空结果 JSON 形态，避免模型返回自然语言说明。

#### Scenario: 不适合生成策略片段时返回空 fragments
- **WHEN** 某个策略 prompt 允许模型判断当前内容不适合生成片段
- **THEN** prompt 必须展示 `{"fragments": []}` 或等价的合法空结果对象
- **AND** prompt 不得要求模型用自然语言解释为什么不适合

#### Scenario: Slide 无匹配 period 时返回空 alignments
- **WHEN** slide alignment prompt 允许某页 slide 不匹配任何 period
- **THEN** prompt 必须展示 `{"alignments": []}` 或等价的合法空结果对象

### Requirement: 结构化输出示例必须由独立模块集中维护并通过共享 helper 渲染
系统 MUST 使用独立于 schema 文件和具体 prompt 函数的共享模块维护结构化输出示例，避免每个 prompt 长期维护独立且措辞不一致的示例块。共享机制 MUST 支持统一免责声明、最小 JSON 示例和可选空结果说明。

#### Scenario: Prompt 复用共享示例渲染
- **WHEN** 开发者为一个新的结构化 prompt 添加格式示例
- **THEN** 应通过共享示例渲染机制生成示例块，而不是复制一段手写免责声明和 JSON 示例

#### Scenario: 示例定义不放入 schema 文件
- **WHEN** 开发者维护结构化输出示例
- **THEN** 示例负载和示例文案必须放在独立 prompt 基础设施模块中
- **AND** Pydantic schema 文件只负责结构化校验契约，不承载 prompt 示例内容

#### Scenario: 已有手写示例迁移到共享机制
- **WHEN** 已有 prompt 中存在 `period_summary` 或 quiz 等手写结构化输出示例
- **THEN** 实现时必须把这些示例迁移到共享机制或与共享机制保持同等的集中维护能力

### Requirement: 结构化输出示例行为必须与 provider 无关
系统 MUST 对 OpenAI、Gemini 以及其它结构化输出 provider 使用同一套 prompt 示例约束。结构化示例用于说明 schema 形状，不得按 provider 分支决定是否添加。

#### Scenario: OpenAI 与 Gemini 看到同一套示例约束
- **WHEN** 同一个 operation 通过 OpenAI 路由或 Gemini 路由执行
- **THEN** 构造出的 prompt 必须包含同一套结构化输出示例和免责声明
- **AND** 系统不得只因为当前 provider 是 OpenAI 就省略示例块

### Requirement: 结构化 prompt 示例必须有回归测试覆盖
系统 MUST 为结构化输出示例提供回归测试。测试 MUST 至少验证代表性 prompt 中包含目标顶层字段、关键易错字段和免责声明；对共享 helper，测试 MUST 覆盖免责声明、示例渲染和空结果说明。

#### Scenario: 代表性 prompt 缺少示例时测试失败
- **WHEN** 某个高风险结构化 prompt 删除了 JSON 示例或关键字段锚点
- **THEN** 对应测试必须失败，提示 prompt 不再明确约束结构化输出格式

#### Scenario: 共享 helper 缺少免责声明时测试失败
- **WHEN** 共享结构化输出示例 helper 不再输出“示例只用于说明格式，不得复用示例内容”的约束
- **THEN** helper 测试必须失败
