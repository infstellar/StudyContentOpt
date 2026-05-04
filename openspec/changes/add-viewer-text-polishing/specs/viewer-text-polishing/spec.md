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

### Requirement: Viewer MUST start polishing only from explicit user intent
viewer MUST 只在存在明确用户意图时启动润色。明确用户意图 MUST 来自单个目标的润色操作，或用户开启的全局润色阅读模式。系统 MUST 不基于页面加载、材料打开或自动判断“AI 味”来主动润色文本。

#### Scenario: 单目标按钮触发润色
- **WHEN** 用户点击某个 section 或已打开 fragment/source 的润色入口
- **THEN** 前端必须只为该目标发起润色请求
- **AND** 前端不得同时为其他未请求目标发起润色请求

#### Scenario: 全局润色阅读模式懒加载可见文本
- **WHEN** 用户开启全局润色阅读模式
- **THEN** 前端必须仅对当前可见 section 和用户主动打开的 fragment/source 懒加载润色
- **AND** 前端不得为未进入视野或未展开的文本主动发起润色请求

#### Scenario: 全局润色阅读模式默认关闭且仅会话生效
- **WHEN** 用户首次打开 viewer 页面
- **THEN** 全局润色阅读模式必须处于关闭状态
- **AND** 用户开启该模式后，首版实现不得把该选择持久化为跨页面会话的默认偏好

#### Scenario: 页面加载不自动润色
- **WHEN** 用户打开某个学习材料但尚未点击润色入口，也未开启全局润色阅读模式
- **THEN** 前端不得向后端发送文本润色请求

#### Scenario: 全局模式限制并发请求
- **WHEN** 全局润色阅读模式因滚动或展开内容触发多个候选目标
- **THEN** 前端必须限制同时进行的润色请求数量
- **AND** 前端必须避免对同一 `target_type`、`target_id` 和 `source_hash` 重复发起并行请求

### Requirement: Viewer MUST skip polishing for empty and too-short text
系统 MUST 对空文本、过短文本和明显不值得润色的提示语跳过润色。前端 MUST 对这类目标隐藏或禁用润色入口；后端 MUST 在请求校验中拒绝空文本或低于最小可润色长度阈值的文本。

#### Scenario: 短文本不显示润色入口
- **WHEN** 某个 section 或 fragment/source 的展示文字低于最小可润色长度阈值
- **THEN** 前端不得显示该目标的润色入口
- **AND** 全局润色阅读模式不得为该目标发起润色请求

#### Scenario: 后端拒绝空文本或过短文本
- **WHEN** 后端收到空文本或低于最小可润色长度阈值的润色请求
- **THEN** 后端必须返回可回退原文展示的失败状态
- **AND** 后端不得为该请求调用润色模型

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
web 后端 MUST 在独立缓存子目录中缓存成功的润色结果，缓存 key MUST 至少包含目标类型、目标 ID、原始文字 hash、润色模型标识和 prompt 版本。原文、模型或 prompt 版本变化时，系统 MUST 重新生成润色结果。

#### Scenario: 相同配置命中缓存
- **WHEN** 同一目标以相同原文 hash、相同模型和相同 prompt 版本再次请求润色
- **THEN** 后端必须优先返回缓存中的润色文本
- **AND** 响应必须能表明本次结果是否来自缓存

#### Scenario: 原文变化后不复用旧缓存
- **WHEN** 同一目标的原始文字 hash 与缓存记录不一致
- **THEN** 后端不得返回旧润色结果
- **AND** 系统必须重新调用模型或返回新的失败状态

#### Scenario: 润色缓存与结构化 LLM 缓存分离
- **WHEN** 后端写入成功的文本润色结果
- **THEN** 系统必须把该结果写入 viewer 文本润色专用缓存目录
- **AND** 该缓存不得混入结构化 LLM 调用缓存目录

### Requirement: Polished text MUST be treated as reading-only text in MVP
首版润色文本 MUST 仅用于阅读显示。系统 MUST 不把原始 `citation_spans` 直接套用到润色文本上；来源详情、证据面板和精确 cite 高亮 MUST 继续以原始文本和原始结构字段为准。

#### Scenario: 润色版不复用原始 citation spans
- **WHEN** 前端显示某个 section 的润色版
- **THEN** 前端不得使用原始 `citation_spans` 在润色文本上绘制精确字符区间高亮
- **AND** 用户需要查看来源时，系统必须仍能基于原始 section / fragment 数据展示来源详情

#### Scenario: 结构化交互内容不被润色覆盖
- **WHEN** 用户查看 quiz 或 FAQ 的结构化交互内容
- **THEN** 系统不得用自由文本润色结果覆盖题目选项、正确答案、反馈逻辑或 FAQ 结构化字段

#### Scenario: 润色版不参与用户提问上下文
- **WHEN** 用户在查看润色版文本时提交问题
- **THEN** 系统必须继续使用原始 section 或 fragment/source 文本作为提问上下文
- **AND** 系统不得把润色文本写入学习者画像或证据上下文
