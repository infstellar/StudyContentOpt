## MODIFIED Requirements

### Requirement: 系统必须记录用户主动提问及其上下文

系统 SHALL 在用户主动提问时创建一条问题记录。问题记录 MUST 保存 `conversation_id`、`question_id`、问题文本、材料身份、创建时间、提问发生位置和会话内顺序；材料身份 MUST 包含 `material_key`，并保存后端计算的 `material_fingerprint`。当提问发生在正文 section 或从 section 点开的 fragment/cite 详情中时，正文默认最小稳定锚点 SHALL 为 `section_id`。当提问发生在 fragment/cite、slide 或交互块附近时，问题记录 MUST 在保留可用 section 上下文的同时保存对应来源锚点。第一版为单用户系统，前端请求 MUST NOT 要求提供 `user_id`。

#### Scenario: 记录正文 section 附近的提问
- **WHEN** 前端提交一个包含 `material_key`、`period_id`、`section_id` 和 `question_text` 的提问
- **THEN** 系统创建一条问题记录，并保存 `section_id` 作为该问题的正文锚点
- **THEN** 系统保存本次材料的 `material_key`、`material_fingerprint` 和所属会话 ID

#### Scenario: 记录从 fragment 详情发起的提问
- **WHEN** 前端从某个 section 点开的 fragment/cite 详情中提交提问
- **THEN** 系统创建一条问题记录，并保存该详情所属的 `section_id`
- **THEN** 系统同时保存 `cite_id` 或 fragment 来源标识作为更精细的来源锚点

#### Scenario: 记录会话内连续追问
- **GIVEN** 前端已经在某个 `conversation_id` 中提交过一轮问题
- **WHEN** 前端在同一会话中继续提问
- **THEN** 系统为新问题记录保存同一个 `conversation_id`
- **THEN** 系统为该问题记录保存会话内顺序信息，便于回放完整消息流

#### Scenario: 保存上下文摘录
- **WHEN** 前端提交提问时附带 `selected_text` 或 `context_excerpt`
- **THEN** 系统在问题记录中保存这些上下文信息，供后续分析和审计使用

#### Scenario: 材料指纹来自原始产物
- **WHEN** system_b 为一个 `material_key` 计算 `material_fingerprint`
- **THEN** 系统基于对应 `learning_material.json` 的规范化内容哈希生成指纹
- **THEN** viewer DTO 展示字段的无关变化不得改变该原始产物指纹

### Requirement: 系统必须同步返回本次问题解答

系统 SHALL 在提交问题接口中保存问题记录，并基于已保存的提问上下文快照同步生成本次问题解答。响应 MUST 包含 `conversation_id`、`question_id`、解答状态和解答正文；响应 MUST NOT 包含当前学习者画像。画像分析和画像更新 MUST 在提交问题响应之后异步执行。

#### Scenario: 提交问题返回解答
- **WHEN** 客户端提交一个有效提问
- **THEN** 系统保存问题记录
- **THEN** 接口响应包含 `conversation_id`、`question_id` 和本次问题解答正文
- **THEN** 接口响应不包含学习者画像摘要或画像证据列表

#### Scenario: 解答失败时仍保存问题
- **WHEN** 问题解答 LLM 调用失败
- **THEN** 系统保留原始问题记录
- **THEN** 接口响应包含 `conversation_id`、`question_id` 和明确的解答失败状态

#### Scenario: 画像异步更新
- **WHEN** 提交问题接口返回本次问题解答
- **THEN** 单次问题分析和学习者画像更新在 webapp 进程内轻量后台任务中继续执行
- **THEN** 客户端需要通过画像读取接口查看更新后的画像

#### Scenario: 后台任务不阻塞提交响应
- **WHEN** 客户端提交一个有效提问
- **THEN** 接口只等待问题记录、上下文快照和本次问题解答
- **THEN** 接口不得等待学习者画像更新完成后才返回

### Requirement: 画像结论必须可追溯到会话中的提问记录

系统 SHALL 为学习者画像保存证据问题列表。画像中的结论 MUST 能追溯到一个或多个 `question_id`，而每个 `question_id` 还 MUST 能定位到其所属 `conversation_id` 和会话内顺序；问题记录再通过锚点和上下文追溯到具体 section、slide、cite 或交互块。系统 MUST 提供读取画像时查看证据问题 ID 的能力，并 MUST 允许前端根据证据问题 ID 找回对应历史会话。

#### Scenario: 画像返回证据问题 ID
- **WHEN** 客户端请求当前学习者画像
- **THEN** 响应中包含画像摘要和 `evidence_question_ids`
- **THEN** `evidence_question_ids` 中的每个 ID 都能对应到已保存的问题记录和所属会话

#### Scenario: 新画像结论引用已有问题
- **WHEN** 系统根据问题分析更新画像
- **THEN** 新画像版本保存参与本次画像生成的问题 ID
- **THEN** 系统不得生成没有任何问题证据引用的画像结论

### Requirement: webapp 必须暴露提问提交、会话历史和画像读取接口

webapp SHALL 作为唯一 HTTP API 层接收前端提问并调用 `system_b` 服务。webapp MUST 提供提交问题的写接口、按 section 读取当前唯一历史会话的读接口、按会话 ID 读取会话详情的读接口，以及读取当前画像的读接口；问题解答、会话聚合、画像分析、画像汇总和存储逻辑 MUST 位于 `system_b`，而不得直接写在 webapp 路由函数中。`system_b` MUST NOT 直接向前端暴露 HTTP 端点。

#### Scenario: 提交问题接口返回记录和解答
- **WHEN** 客户端向 webapp 提交一个有效提问
- **THEN** webapp 调用 `system_b` 创建问题记录并生成本次问题解答
- **THEN** 接口响应包含 `conversation_id`、问题记录 ID 和解答正文
- **THEN** 接口响应不包含当前画像

#### Scenario: 读取会话历史接口返回 section 旁单会话
- **WHEN** 客户端按 `material_key` 和 `section_id` 请求历史会话
- **THEN** webapp 返回与该 section 匹配的唯一会话摘要或空结果
- **THEN** 返回结果对应当前 viewer material 的 `material_fingerprint`

#### Scenario: 读取会话详情接口返回完整消息流
- **WHEN** 客户端按 `conversation_id` 请求会话详情
- **THEN** webapp 返回该会话的完整消息列表和元数据
- **THEN** 客户端可以基于返回内容继续向同一会话追加追问

#### Scenario: 读取画像接口返回当前自然语言画像
- **WHEN** 客户端按 `material_key` 请求当前画像
- **THEN** webapp 返回当前画像摘要、更新时间和证据问题 ID 列表
- **THEN** 返回的画像对应当前 viewer material 的 `material_fingerprint`

#### Scenario: 提问请求不包含用户身份
- **WHEN** 客户端提交提问、读取历史会话或读取当前画像
- **THEN** 请求中不需要提供 `user_id`
- **THEN** 系统使用内部固定当前用户身份完成存储隔离

#### Scenario: webapp 不持有画像业务逻辑
- **WHEN** 检查 webapp 路由实现
- **THEN** 路由只负责请求校验、调用 `system_b` 服务和返回 DTO
- **THEN** 问题分析 prompt、画像汇总、会话聚合和存储读写逻辑位于 `system_b`

#### Scenario: system_b 不直接暴露 HTTP 端点
- **WHEN** 检查后端路由注册
- **THEN** 新增提问、会话历史和画像接口只注册在 `webapp`
- **THEN** `system_b` 只提供可被 `webapp` 调用的 Python service 接口
