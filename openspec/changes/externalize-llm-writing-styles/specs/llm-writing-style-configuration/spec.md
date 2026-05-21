## ADDED Requirements

### Requirement: 外部文风配置文件

系统 SHALL 支持通过 `SCO_LLM_WRITING_STYLE_PROMPTS_FILE` 指定 YAML 文风配置文件，并从中读取默认、provider、model 和 operation 级文风提示。

#### Scenario: 加载 YAML 文风配置

- **WHEN** `SCO_LLM_WRITING_STYLE_PROMPTS_FILE` 指向存在且结构合法的 YAML 文件
- **THEN** 系统 MUST 在配置初始化阶段读取该文件，并在后续 LLM prompt 构造前可解析其中的文风提示

#### Scenario: 未配置 YAML 文件

- **WHEN** `SCO_LLM_WRITING_STYLE_PROMPTS_FILE` 未设置
- **THEN** 系统 MUST 保持旧的 `SCO_LLM_WRITING_STYLE_PROMPT` 行为

#### Scenario: YAML 文件不可读取或结构非法

- **WHEN** `SCO_LLM_WRITING_STYLE_PROMPTS_FILE` 指向不存在、无法解析或结构不符合要求的文件
- **THEN** 系统 MUST 在配置初始化或首次解析时给出包含文件路径和错误原因的明确异常

### Requirement: 文风提示匹配优先级

系统 SHALL 基于最终模型路由结果解析文风提示，并按从具体到通用的顺序匹配 operation、provider 和 model。operation 级配置 MUST 是可选覆盖层，系统 MUST NOT 要求配置文件列出所有 operation。

#### Scenario: 命中 operation 和具体模型

- **WHEN** 当前调用的 operation 为 `within_period_composition`，最终路由为 `provider=openai` 且 `model=gpt-5.5`
- **THEN** 系统 MUST 优先使用 `operations.within_period_composition.openai:gpt-5.5` 中的文风提示

#### Scenario: 命中 operation 和 provider

- **WHEN** 当前调用存在 `operations.<operation_name>.<provider>` 配置，但不存在 `operations.<operation_name>.<provider>:<model>` 配置
- **THEN** 系统 MUST 使用 operation 下 provider 级文风提示

#### Scenario: 命中 provider 默认

- **WHEN** 当前调用未命中 operation 和 model 级配置，但存在 `providers.<provider>` 配置
- **THEN** 系统 MUST 使用 provider 级文风提示

#### Scenario: 显式空字符串关闭文风

- **WHEN** 最优匹配项存在且值为空字符串
- **THEN** 系统 MUST 将文风提示解析为空，并且 MUST NOT 继续回退到更通用配置或旧环境变量

#### Scenario: 完全未命中时使用旧字段

- **WHEN** YAML 文件存在但当前调用没有任何匹配项，且 `SCO_LLM_WRITING_STYLE_PROMPT` 非空
- **THEN** 系统 MUST 使用 `SCO_LLM_WRITING_STYLE_PROMPT` 作为兼容回退

#### Scenario: 未配置 operation 仍可使用 provider 文风

- **WHEN** 当前调用的 operation 未出现在 `operations` 配置中，但最终路由的 provider 存在 provider 级文风
- **THEN** 系统 MUST 使用 provider 级文风提示，而不是要求该 operation 具备独立配置

### Requirement: Prompt 构造与模型路由解耦

系统 SHALL 在调用 prompt 模板前解析文风提示，prompt 模板 MUST 只接收最终文风字符串，不得硬编码 provider 或 model 判断。

#### Scenario: Gemini 路由显式禁用文风

- **WHEN** 当前 operation 最终路由为 `google_genai`，并且 YAML 中 `providers.google_genai` 配置为空字符串
- **THEN** 系统 A 组装阶段生成的 LLM prompt MUST 不包含 `## 文风要求` 块

#### Scenario: OpenAI 路由使用文风

- **WHEN** 当前 operation 最终路由为 `openai`，并且 YAML 中存在 OpenAI 匹配文风
- **THEN** 系统 A 组装阶段生成的 LLM prompt MUST 包含 `## 文风要求` 块和匹配到的提示内容

### Requirement: 缓存和调试可观测性

系统 SHALL 将实际使用的文风提示信息纳入 LLM 调用的缓存输入和调试记录。

#### Scenario: 文风变化影响缓存签名

- **WHEN** 同一 operation、同一模型路由和同一业务输入使用了不同的文风提示
- **THEN** LLM 缓存 MUST 将它们视为不同请求，避免命中旧文风结果

#### Scenario: 调试记录包含匹配来源

- **WHEN** 系统记录一次 LLM debug trace
- **THEN** debug payload MUST 包含文风匹配来源、文风长度或 hash，以及实际是否注入文风提示
