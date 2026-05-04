## ADDED Requirements

### Requirement: 系统必须将 section 提问组织为持久化单会话

系统 MUST 将 section 级提问组织为持久化单会话。会话 MUST 绑定 `material_key`、`material_fingerprint` 和 `section_id`；同一个绑定范围内当前阶段 MUST 只存在一个可继续追加的会话。若提问来自 cite/fragment 详情，会话仍 MUST 绑定所属 `section_id`，并可额外保存 `cite_id` 或 fragment 来源标识。会话 MUST 保存创建时间、更新时间和消息数量，供 section 旁历史读取。

#### Scenario: 从 section 创建新会话
- **WHEN** 用户在某个 section 上第一次发起提问
- **THEN** 系统创建一个新的会话并保存该 section 作为会话锚点
- **THEN** 系统为该会话保存 `material_key`、`material_fingerprint` 和 `section_id`

#### Scenario: 从 section 复用已有会话
- **GIVEN** 某个 `material_key + material_fingerprint + section_id` 已经存在会话
- **WHEN** 用户再次从该 section 发起提问且未显式创建新会话
- **THEN** 系统复用该 section 的既有会话
- **THEN** 系统不得为同一绑定范围创建第二个并列会话

#### Scenario: 从 cite 详情创建会话
- **WHEN** 用户从 section 中打开 cite/fragment 详情并发起提问
- **THEN** 系统仍以所属 `section_id` 作为会话锚点
- **THEN** 系统额外保存 `cite_id` 或 fragment 来源标识，便于回放来源上下文

### Requirement: 用户必须能够在同一会话中连续提问

系统 MUST 允许前端在提交问题时携带 `conversation_id` 以追加到既有会话。若 `conversation_id` 缺失，系统 MUST 按 `material_key + material_fingerprint + section_id` 查找并复用当前唯一会话；没有匹配会话时才创建新会话。若 `conversation_id` 存在且与当前 `material_fingerprint` 一致，系统 MUST 将本轮问题追加到该会话。若 `conversation_id` 不存在、不可解析或对应的材料版本不一致，系统 MUST 拒绝追加并返回明确错误。

#### Scenario: 在既有会话中继续追问
- **WHEN** 前端提交问题时携带有效的 `conversation_id`
- **THEN** 系统将本轮问题追加到该会话
- **THEN** 响应中返回同一个 `conversation_id`

#### Scenario: 材料版本变化后拒绝续聊
- **GIVEN** 旧会话对应的 `material_fingerprint` 与当前 viewer material 不一致
- **WHEN** 前端试图携带旧 `conversation_id` 继续提问
- **THEN** 系统拒绝将问题追加到旧会话
- **THEN** 系统要求前端新建会话或打开匹配当前版本的会话

### Requirement: 系统必须保存并读取 section 旁的单个历史会话

系统 MUST 提供按 `material_key`、`material_fingerprint` 和 `section_id` 读取当前唯一会话的能力，并 MUST 提供按 `conversation_id` 读取完整会话详情的能力。历史会话读取 MUST 在服务重启后仍然可用。会话详情 MUST 返回会话元数据与按时间顺序排列的消息流，供前端在 section 旁打开历史会话面板。当前阶段 MUST NOT 提供同一 section 下的多会话列表。

#### Scenario: 读取 section 旁历史会话
- **WHEN** 客户端请求某个 section 的历史会话
- **THEN** 系统返回与该 `section_id` 匹配的唯一会话摘要或空结果
- **THEN** 会话摘要包含会话 ID、更新时间和消息数量

#### Scenario: 打开历史会话
- **WHEN** 客户端请求该 section 当前会话详情
- **THEN** 系统返回该会话的完整消息流
- **THEN** 返回结果中的消息顺序与用户实际对话顺序一致

### Requirement: 系统必须在回答时注入完整会话历史

系统 MUST 在生成本轮回答时使用当前问题的冻结上下文快照，并 MUST 额外注入该会话中已经持久化的完整问答历史作为上下文。系统 MUST 保证连续追问能承接同一会话内早前轮次的信息，当前阶段不得按固定轮数截断历史。

#### Scenario: 追问能够引用上一轮内容
- **GIVEN** 同一会话中已经存在上一轮问题和回答
- **WHEN** 用户提交新的追问
- **THEN** 系统在回答上下文中包含该会话内已经持久化的历史问答
- **THEN** 新回答可以承接上一轮语境继续解释

#### Scenario: 长会话仍保留完整历史
- **GIVEN** 一个会话已经积累了多轮问答
- **WHEN** 用户继续在该会话中提问
- **THEN** 系统注入该会话内完整历史问答及当前冻结快照
- **THEN** 系统不得因为固定轮数限制丢弃更早轮次
