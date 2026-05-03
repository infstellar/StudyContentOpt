## ADDED Requirements

### Requirement: Viewer MUST expose an on-demand text polishing capability
系统 MUST 提供 viewer 侧按需文本润色能力，由前端在用户请求时发起，web 后端执行模型调用并返回润色后的文字。该能力 MUST 与 System A 生成图解耦，不得要求重新生成学习材料产物。

#### Scenario: 用户请求润色当前 section
- **WHEN** 用户在 viewer 中对某个 section 触发润色
- **THEN** 前端必须向 web 后端发送包含目标类型、目标 ID、原始文字和原文 hash 的润色请求
- **AND** 后端必须返回该 section 的润色文字或可展示的失败状态

#### Scenario: 润色能力不触发 System A 重新生成
- **WHEN** 用户在 viewer 中触发文本润色
- **THEN** 系统不得启动 System A / LangGraph 生成流程
- **AND** 系统不得修改已有 `learning_material.json`

### Requirement: System MUST limit polishing targets to visible section and opened fragment text
系统 MUST 将首版润色目标限定为用户可见的 section 正文，以及用户主动点开后查看的 fragment/source 文本。系统 MUST 不批量润色整门课程，也不得润色未被用户打开的 fragment/source 文本。

#### Scenario: 只润色主阅读区 section
- **WHEN** 用户请求润色主阅读区某个 section
- **THEN** 系统只处理该 section 当前展示的文字
- **AND** 系统不得自动润色同一 period 的其他 section

#### Scenario: 只润色点开的 fragment/source
- **WHEN** 用户点开某个 cite/source 详情并请求润色
- **THEN** 系统只处理该详情中当前展示的 fragment/source 文字
- **AND** 系统不得自动润色其他未打开的 fragment/source

### Requirement: Polishing MUST preserve source data immutability
系统 MUST 把润色结果作为 viewer 展示层 overlay 管理，不得写回原始学习材料产物，也不得修改原始 section、fragment、metadata、citation spans 或 structured payload。前端 MUST 能在原文和润色版之间切换。

#### Scenario: 润色结果不写回原始材料
- **WHEN** 后端成功生成某个目标的润色文本
- **THEN** 系统必须保持原始学习材料文件内容不变
- **AND** viewer 后续重新加载材料时仍能获得未被润色覆盖的原始字段

#### Scenario: 前端切换原文和润色版
- **WHEN** 某个目标已经存在润色结果
- **THEN** 前端必须提供方式让用户查看原文或润色版
- **AND** 切换展示版本时不得改变原始 material DTO 对象中的字段值

### Requirement: Backend MUST execute polishing through configurable model routing
web 后端 MUST 通过独立的文本润色 operation 执行模型调用，使润色模型可以独立于主生成模型配置。该 operation MUST 支持复用现有 provider 路由能力，包括 OpenAI-compatible 上游和 fallback 路由。

#### Scenario: 使用独立 operation 解析润色模型
- **WHEN** 后端处理文本润色请求
- **THEN** 系统必须使用独立 operation 名称解析 provider、model、base_url 和凭证来源
- **AND** 该解析不得影响 segmentation、composition 或其他 System A operation 的模型选择

#### Scenario: 润色模型失败时回退原文展示
- **WHEN** 后端润色模型调用失败或返回不可用结果
- **THEN** 后端必须向前端返回失败状态或错误信息
- **AND** 前端必须继续展示原文，不得阻断阅读页面

### Requirement: Backend MUST cache polishing results by source text and polishing configuration
web 后端 MUST 缓存成功的润色结果，缓存 key MUST 至少包含目标类型、目标 ID、原始文字 hash、润色模型标识和 prompt 版本。原文、模型或 prompt 版本变化时，系统 MUST 重新生成润色结果。

#### Scenario: 相同配置命中缓存
- **WHEN** 同一目标以相同原文 hash、相同模型和相同 prompt 版本再次请求润色
- **THEN** 后端必须优先返回缓存中的润色文本
- **AND** 响应必须能表明本次结果是否来自缓存

#### Scenario: 原文变化后不复用旧缓存
- **WHEN** 同一目标的原始文字 hash 与缓存记录不一致
- **THEN** 后端不得返回旧润色结果
- **AND** 系统必须重新调用模型或返回新的失败状态

### Requirement: Polished text MUST be treated as reading-only text in MVP
首版润色文本 MUST 仅用于阅读显示。系统 MUST 不把原始 `citation_spans` 直接套用到润色文本上；来源详情、证据面板和精确 cite 高亮 MUST 继续以原始文本和原始结构字段为准。

#### Scenario: 润色版不复用原始 citation spans
- **WHEN** 前端显示某个 section 的润色版
- **THEN** 前端不得使用原始 `citation_spans` 在润色文本上绘制精确字符区间高亮
- **AND** 用户需要查看来源时，系统必须仍能基于原始 section / fragment 数据展示来源详情

#### Scenario: 结构化交互内容不被润色覆盖
- **WHEN** 用户查看 quiz 或 FAQ 的结构化交互内容
- **THEN** 系统不得用自由文本润色结果覆盖题目选项、正确答案、反馈逻辑或 FAQ 结构化字段
