# cite-companion-faq Specification

## Purpose
定义 FAQ 策略结构化问答载荷与 viewer cite companion 的展示契约，确保单个 FAQ cite 可以直接渲染为可交互问答，同时保留兼容 Markdown 链路。

## Requirements
### Requirement: Cite companion SHALL render structured FAQ content for FAQ sources
系统在用户点击正文中的单个 cite token 时，若对应来源是 FAQ 且带有受支持的结构化载荷，必须优先渲染交互式 FAQ companion，而不是仅显示原始 Markdown 来源文本。该交互路径 MUST 直接消费结构化 FAQ 载荷。

#### Scenario: FAQ cite 打开交互式问答
- **WHEN** 用户点击一个对应 FAQ 来源的 cite token
- **THEN** 系统显示该 cite 对应的 FAQ 问题文本
- **AND** 系统提供显式交互以展开或收起答案
- **AND** 系统不要求前端从 Markdown 文本中推断问题与答案边界

#### Scenario: 非 FAQ cite 保持原有来源详情展示
- **WHEN** 用户点击一个不带 FAQ 结构化载荷的 cite token
- **THEN** 系统继续显示现有的来源详情 Markdown 视图
- **AND** 该行为与本次变更前保持兼容

### Requirement: FAQ strategy SHALL emit one structured question-answer pair per fragment
FAQ 策略必须以“一个 fragment 对应一个问答”的粒度输出结果。每个 FAQ fragment MUST 包含可机器读取的 `question` 与 `answer` 字段，并能够映射到唯一 cite 标识。

#### Scenario: FAQ 片段输出单个问答
- **WHEN** FAQ 策略为某个 period 生成一条 FAQ 结果
- **THEN** 该结果只包含一个问题和对应答案
- **AND** 后续系统为该 fragment 分配唯一的 `cite_id`

#### Scenario: 多个 FAQ 问答输出为多个 fragment
- **WHEN** FAQ 策略识别出多个值得解释的学生问题
- **THEN** 系统输出多个 FAQ fragment
- **AND** 每个 fragment 独立拥有自己的结构化问答载荷与 cite 标识

### Requirement: System SHALL synthesize FAQ markdown content from structured payload
系统必须基于 FAQ 的结构化问答载荷自动生成标准化 `content` 文本，用于兼容现有融合、调试和回退展示链路；FAQ 的兼容文本 MUST 由逻辑代码合成，LLM 不得再以自由 Markdown 形式直接决定 FAQ 的最终 `content`。

#### Scenario: FAQ 兼容文本由程序生成
- **WHEN** 系统接收到 FAQ 的 `question` 与 `answer` 结构化结果
- **THEN** 系统自动合成对应的 Markdown `content`
- **AND** 合成结果可被现有基于 `content` 的通用链路继续消费

#### Scenario: FAQ 交互渲染失败时回退到兼容文本
- **WHEN** FAQ 结构化 companion 在 viewer 中不可用或不被支持
- **THEN** 系统仍可使用已合成的 `content` 作为 FAQ 的回退展示文本
- **AND** 用户仍能通过 cite 查看该 FAQ 的基本内容
