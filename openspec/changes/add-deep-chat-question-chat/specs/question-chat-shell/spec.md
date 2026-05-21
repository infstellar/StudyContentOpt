## ADDED Requirements

### Requirement: Vue 阅读器 MUST embed a chat shell for questions
Vue 阅读器 MUST 使用 deep-chat 作为问题对话的主要聊天壳，至少提供消息列表、输入框、发送交互和对话展示区域。聊天壳 MUST 能在阅读器中稳定显示，并且不依赖用户理解底层 JSON 响应格式。

#### Scenario: 用户打开提问面板
- **WHEN** 用户在阅读器中打开提问入口
- **THEN** 系统显示 deep-chat 聊天壳
- **AND** 用户可以直接在聊天壳中输入问题并查看消息列表

#### Scenario: 聊天壳替代直出 JSON
- **WHEN** assistant 回复返回给前端
- **THEN** 前端 MUST 以聊天消息形式展示回复
- **AND** 不得把原始 JSON 作为主要可见输出

### Requirement: Chat shell MUST support streaming display
聊天壳 MUST 支持 assistant 回复的流式展示，让用户在回复生成过程中即可看到增量内容，而不是等待整段完成后一次性渲染。

#### Scenario: assistant 正在生成回复
- **WHEN** 后端开始流式返回 assistant 内容
- **THEN** 聊天壳 MUST 逐步显示增量文本
- **AND** 用户可以在等待期间观察回复推进

#### Scenario: 流式结束
- **WHEN** assistant 回复流结束
- **THEN** 聊天壳 MUST 显示完整的最终消息
- **AND** 最终消息内容应与后端定稿内容一致

### Requirement: Chat shell MUST keep conversation context visible
聊天壳 MUST 在用户持续追问时保留当前会话上下文，展示同一个 `conversation_id` 下的消息序列，便于用户理解这是一段连续对话。

#### Scenario: 继续追问同一会话
- **WHEN** 用户在同一个 `conversation_id` 下继续发送新问题
- **THEN** 聊天壳 MUST 继续追加到现有消息序列
- **AND** 旧消息仍可见
