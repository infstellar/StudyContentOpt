## Why

当前提问对话体验仍停留在“表单 + 单次返回文本”的形态，既没有专门的聊天壳，也没有流式输出，导致回答内容直接直出 JSON，用户很难把它当成一个自然的对话界面来使用。既有后端已经具备会话与消息存储基础，现在正适合把提问能力升级为真正可持续追问的聊天体验。

## What Changes

- 在 Vue 阅读器中嵌入 deep-chat，使用其聊天 UI、输入框、消息列表和流式显示能力承载提问交互。
- 新增 `/api/question-chat/stream` 流式提问接口，让前端可以按 `conversation_id` 发送消息，并以流式方式接收 assistant 回复。
- 保持后端作为聊天历史的权威来源，保存 `conversation_id` 下按顺序排列的 user / assistant 消息。
- 复用现有 `system_b` 和 LLM 能力生成回答，不改变学习材料阅读主流程。
- 当前阶段接受 deep-chat 默认 Markdown 渲染，后续只有在真实兼容性问题出现时再做定制或替换。
- **BREAKING** 前端提问面板的交互形态将从自定义表单迁移为 deep-chat 容器，旧的非聊天式 UI 不再作为主入口。

## Capabilities

### New Capabilities

- `question-chat-shell`: 定义 Vue 阅读器中的 deep-chat 嵌入、聊天 UI、流式显示和输入交互要求。
- `question-chat-stream-api`: 定义后端流式提问 API、会话追加、assistant 流式返回和聊天历史持久化要求。

### Modified Capabilities

无。

## Impact

- 前端 `frontend/render-basic/src/App.vue`、`api.ts`、`types.ts` 和相关样式/测试需要改造成 deep-chat 接入方式。
- 后端 `src/study_content_opt/webapp/main.py` 和 `src/study_content_opt/system_b/` 需要新增 `/api/question-chat/stream` 流式聊天接口与消息持久化编排。
- 需要引入 deep-chat 前端依赖，并处理其与现有 Vue 3 项目的集成。
- 现有 `/api/questions` 可以保留为兼容入口，也可以逐步迁移到新的聊天接口。
