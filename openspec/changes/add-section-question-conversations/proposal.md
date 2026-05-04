## Why

当前提问功能已经能在 section 或 cite 详情中提交单次问题并返回即时解答，但用户学习时更常见的是围绕同一个疑点继续追问、修正理解、再确认例子。若每次提问都被视为孤立事件，系统既无法给后续回答提供上一轮上下文，也无法让用户回到 section 旁查看自己曾经讨论过什么。

因此需要把“提问”升级为面向 section 的连续问答会话：会话持久化保存，消息可回读，section 旁能打开该 section 当前唯一的历史会话，并继续追加新的追问。

## What Changes

- 新增 section 级单会话能力：用户可以从 section 或 cite/fragment 详情创建或打开该 section 当前唯一会话，并在同一会话中连续发送多轮问题。
- 新增会话持久化：保存会话元数据、消息列表、每轮问题/回答状态、锚点、材料身份与材料指纹，页面刷新或服务重启后仍可回读。
- 新增会话历史读取：前端可以按 `material_key + material_fingerprint + section_id` 读取该 section 当前唯一会话，并打开查看完整消息。
- 修改提交问题契约：允许请求携带 `conversation_id` 以追加到既有会话；没有携带时按 section 查找或创建唯一会话；响应返回 `conversation_id` 和本轮消息信息。
- 修改回答生成上下文：后续追问应带入同一会话内完整历史消息，同时继续使用首次或当前轮提问冻结的材料上下文，避免多轮回答脱离原 section。
- 修改画像证据契约：画像仍以问题/消息为证据最小单位，但应能追溯到所属会话，避免连续追问在画像中丢失上下文关系。
- 前端 viewer 在 section 旁提供历史会话入口，打开后显示该 section 的单个消息流和继续追问输入框。
- 第一版不做同一 section 多会话列表、不做跨 section 合并会话、不做多用户身份体系、不做全局聊天收件箱、不做流式输出；同一 section 多会话留作未来扩展。

## Capabilities

### New Capabilities

- `section-question-conversations`: 定义 section 级连续问答单会话的创建、追加、持久化、历史读取、打开历史会话和回答上下文要求。

### Modified Capabilities

- `question-based-learner-profile`: 扩展用户主动提问记录与画像证据追溯要求，使单次问题记录可归属到持久化会话和会话消息。

## Impact

- 后端 `src/study_content_opt/system_b/` 需要新增或扩展会话、消息模型、文件存储和服务编排。
- 后端 `webapp` 需要扩展 `POST /api/questions` 响应契约，并新增按 section 读取当前唯一会话、读取单个会话详情的 BFF 接口。
- 前端 `frontend/render-basic/src/App.vue`、`types.ts`、`api.ts` 和相关测试需要从轻量单次提问面板演进为 section 旁的单会话历史与消息面板。
- 本地文件存储需要新增会话索引或消息 JSONL 文件，并保持现有问题记录、分析、画像文件可兼容读取。
- 测试需要覆盖单会话创建、复用、追加追问、历史回读、section 隔离、材料指纹隔离、刷新后恢复和画像证据追溯。
