## ADDED Requirements

### Requirement: Backend MUST expose a streaming question chat API
后端 MUST 提供 `/api/question-chat/stream` 作为适合聊天壳使用的流式提问 API，允许前端提交用户消息、关联或创建 `conversation_id`，并以流式方式返回 assistant 回复。

#### Scenario: 用户发送新消息
- **WHEN** 前端向 `/api/question-chat/stream` 提交用户问题
- **THEN** 后端 MUST 接收该消息并开始生成 assistant 回复
- **AND** API 响应 MUST 支持流式传输

#### Scenario: 追加到已有会话
- **WHEN** 请求中携带已有 `conversation_id`
- **THEN** 后端 MUST 将消息追加到对应会话
- **AND** 回复应基于该会话的历史消息继续生成

### Requirement: Backend MUST persist chat history by conversation_id
后端 MUST 按 `conversation_id` 保存完整聊天历史，包括 user 消息和 assistant 消息，并保证历史顺序可回读。聊天历史 MUST 以后端存储为准，前端只负责展示。

#### Scenario: 一轮聊天结束
- **WHEN** assistant 回复完成
- **THEN** 后端 MUST 保存这轮 user / assistant 消息
- **AND** 该会话的历史消息可被后续接口读取

#### Scenario: 前端刷新后重新打开会话
- **WHEN** 前端根据 `conversation_id` 重新加载聊天历史
- **THEN** 后端 MUST 返回完整消息序列
- **AND** 前端可以恢复连续对话上下文

### Requirement: Streaming chat API MUST remain compatible with system_b answer generation
流式聊天 API MUST 继续调用现有 `system_b` / LLM 能力生成答案，不得绕开现有问答语义和材料上下文解析。

#### Scenario: 生成回答
- **WHEN** 流式聊天 API 处理一次用户提问
- **THEN** 后端 MUST 复用现有回答生成能力
- **AND** 输出内容应与系统现有问答语义一致

#### Scenario: 材料上下文仍有效
- **WHEN** 用户在某个材料上下文中发起聊天
- **THEN** 后端 MUST 继续基于该材料和会话历史生成回复
- **AND** 不应丢失与当前阅读上下文的关联
