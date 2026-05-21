## ADDED Requirements

### Requirement: Course-scoped conversations MUST allow multiple independent threads
系统 MUST 以 `material_key + material_fingerprint` 作为课程级会话索引边界。同一课程/材料版本下可以并存多个独立 conversation；每个 conversation MUST 以自身 `conversation_id` 作为线程主键，不能仅凭 `section_id` 唯一化。

#### Scenario: 同一 section 可发起多个独立会话
- **WHEN** 用户从同一个 section 两次点击“新会话”并分别发送第一条问题
- **THEN** 系统创建两个不同的 `conversation_id`
- **AND** 这两个 conversation 都归属于同一 material version
- **AND** 两个 conversation 的 origin anchor 可以相同但线程彼此独立

#### Scenario: 同一课程下可并存多个来源不同的会话
- **WHEN** 用户分别从 section、cite/fragment 和选区发起多个会话
- **THEN** 系统必须允许这些会话同时存在于同一课程会话列表中
- **AND** 任何一个会话的存在都不得阻止用户再创建新的独立 conversation

### Requirement: Course conversation list MUST expose all threads for the current material version
系统 MUST 提供当前课程/材料版本下的 conversation 列表读取能力。列表 MUST 以最近活跃时间排序，并至少暴露 origin anchor、更新时间、消息数量和可用于区分线程的预览信息，供前端左侧栏渲染。

#### Scenario: 打开课程后读取会话列表
- **WHEN** 前端请求当前课程的会话列表
- **THEN** 系统返回该 material version 下的全部 conversation
- **AND** 返回结果按最近活跃时间倒序排列
- **AND** 每条结果都能让前端区分其来源与当前状态

#### Scenario: 刷新后仍能看到历史线程
- **WHEN** 用户刷新页面后重新打开同一课程
- **THEN** 前端仍可以通过课程级会话列表读取到此前创建的 conversation
- **AND** 左侧栏中的线程顺序与最近活跃状态保持一致

### Requirement: Conversation creation MUST default to a new thread
当请求未显式携带 `conversation_id` 时，系统 MUST 默认创建一个新的 conversation，而不是因为 `section_id`、`cite_id` 或其他锚点相同就自动复用既有线程。继续向既有线程追加消息时，客户端 MUST 显式携带 `conversation_id`。

#### Scenario: 从同一 section 再次发起问题会创建新线程
- **WHEN** 用户已经在某个 section 下有一个历史 conversation
- **AND** 用户再次从同一个 section 发起“新会话”并提交第一条问题
- **THEN** 系统 MUST 创建新的 `conversation_id`
- **AND** 不得自动复用旧 conversation

#### Scenario: 继续追问必须显式指定 conversation_id
- **WHEN** 用户正在某个既有 conversation 中继续输入下一条问题
- **THEN** 前端 MUST 带上当前 `conversation_id`
- **AND** 后端 MUST 把这条消息追加到同一 conversation

### Requirement: Conversation history MUST remain recoverable by conversation_id
系统 MUST 继续支持按 `conversation_id` 读取完整会话详情。会话详情 MUST 包含会话元数据和按顺序排列的消息流，并能在页面刷新或服务重启后恢复。

#### Scenario: 打开历史线程回读完整消息
- **WHEN** 用户从左侧栏打开一个已有 conversation
- **THEN** 系统返回该 conversation 的完整消息流
- **AND** 前端可以继续在同一线程里追问

#### Scenario: 过期线程不得跨版本继续追加
- **WHEN** 用户携带一个属于旧 material_fingerprint 的 `conversation_id` 在当前课程中继续追问
- **THEN** 系统 MUST 拒绝追加
- **AND** 返回的错误必须足以让前端重新开启当前材料版本下的新 conversation

### Requirement: Per-turn anchors MUST remain traceable inside a conversation
系统 MUST 为每一轮提问保留自己的 anchor 和冻结上下文快照，即使这些提问属于同一个 conversation。conversation 只定义线程边界，不得吞掉每轮问题的证据追溯信息。

#### Scenario: 同一 conversation 中不同轮次仍可追溯来源
- **WHEN** 用户在同一个 conversation 中先从 section 提问，后又从 cite 继续追问
- **THEN** 系统仍能分别记录两轮问题各自的 anchor 与上下文快照
- **AND** 画像或审计仍可以按问题级别追溯来源
