## ADDED Requirements

### Requirement: 系统必须记录用户主动提问及其上下文

系统 SHALL 在用户主动提问时创建一条问题记录。问题记录 MUST 保存问题文本、材料身份、创建时间和提问发生位置；材料身份 MUST 包含 `material_key`，并保存后端计算的 `material_fingerprint`。当提问发生在正文 section 或从 section 点开的 fragment/cite 详情中时，正文默认最小稳定锚点 SHALL 为 `section_id`。当提问发生在 fragment/cite、slide 或交互块附近时，问题记录 MUST 在保留可用 section 上下文的同时保存对应来源锚点。第一版为单用户系统，前端请求 MUST NOT 要求提供 `user_id`。

#### Scenario: 记录正文 section 附近的提问
- **WHEN** 前端提交一个包含 `material_key`、`material_id`、`period_id`、`section_id` 和 `question_text` 的提问
- **THEN** 系统创建一条问题记录，并保存 `section_id` 作为该问题的正文锚点
- **THEN** 系统保存本次材料的 `material_key` 和 `material_fingerprint`

#### Scenario: 记录从 fragment 详情发起的提问
- **WHEN** 前端从某个 section 点开的 fragment/cite 详情中提交提问
- **THEN** 系统创建一条问题记录，并保存该详情所属的 `section_id`
- **THEN** 系统同时保存 `cite_id` 或 fragment 来源标识作为更精细的来源锚点

#### Scenario: 记录非 section 锚点的提问
- **WHEN** 前端提交一个发生在 slide、cite 或 quiz 交互块附近的提问
- **THEN** 系统保存对应的 `slide_id`、`cite_id` 或 `interactive_block_id`
- **THEN** 系统在有可用 section 上下文时保存 `section_id`，在没有 section 上下文时不得拒绝该提问

#### Scenario: 保存上下文摘录
- **WHEN** 前端提交提问时附带 `selected_text` 或 `context_excerpt`
- **THEN** 系统在问题记录中保存这些上下文信息，供后续分析和审计使用

#### Scenario: 材料指纹来自原始产物
- **WHEN** system_b 为一个 `material_key` 计算 `material_fingerprint`
- **THEN** 系统基于对应 `learning_material.json` 的规范化内容哈希生成指纹
- **THEN** viewer DTO 展示字段的无关变化不得改变该原始产物指纹

### Requirement: 系统必须冻结提问发生时的上下文快照

系统 SHALL 在保存问题记录时构造并保存提问发生时的上下文快照。上下文快照 MUST 包含本次解答和分析实际使用的关键材料背景，包括课程标题、课程梗概、当前 period 信息、当前 period 的所有 sections、当前提问 section、fragment/cite 来源内容（如适用）、选中文本和上下文摘录。后续同步解答和异步问题分析 MUST 使用该快照，异步阶段 MUST NOT 重新读取最新学习材料作为历史问题背景。

#### Scenario: 保存提问上下文快照
- **WHEN** system_b 接收一个有效提问
- **THEN** 系统通过后端材料服务读取当前 viewer material
- **THEN** 系统保存包含材料指纹和关键背景文本的上下文快照

#### Scenario: 异步分析使用冻结快照
- **GIVEN** 一个问题已经保存了上下文快照
- **WHEN** 学习材料在问题提交后被重新生成或内容发生变化
- **THEN** 该问题的异步分析仍使用已保存的上下文快照
- **THEN** 系统不得用重新生成后的材料内容覆盖该问题的历史上下文

### Requirement: 系统必须为单次提问生成自然语言问题分析

系统 SHALL 基于问题文本和已保存的提问上下文快照生成单次问题分析。分析上下文 MUST 包含课程标题、课程梗概、当前 period 信息、当前 period 的所有 sections、当前提问 section，以及 fragment/cite 来源内容（如适用）。分析结果 MUST 以自然语言描述该问题涉及的知识点、用户可能卡住的位置、可能缺少的前置知识，以及后续解释时更适合采用的方向。分析结果 MUST 关联原始 `question_id`。

#### Scenario: 成功分析单次提问
- **WHEN** 一条问题记录具备问题文本和可用上下文
- **THEN** 系统生成一条关联该 `question_id` 的问题分析
- **THEN** 分析中包含涉及知识点、可能卡住原因、可能缺少知识和建议解释方向

#### Scenario: 后端组装分析上下文
- **WHEN** system_b 为一条 section 提问构造分析上下文
- **THEN** 上下文包含课程标题、课程梗概、当前 period 信息、当前 period 的所有 sections 和当前提问 section

#### Scenario: fragment 提问包含来源内容
- **WHEN** system_b 为一条 fragment/cite 提问构造分析上下文
- **THEN** 上下文包含所属 section 内容
- **THEN** 上下文包含被提问 citation source 的 `full_text` 或等价来源内容

#### Scenario: 分析失败时保留原始问题
- **WHEN** LLM 调用失败或分析过程无法完成
- **THEN** 系统保留原始问题记录
- **THEN** 系统将该问题的分析状态标记为失败或待分析，而不得丢弃问题证据

### Requirement: 系统必须同步返回本次问题解答

系统 SHALL 在提交问题接口中保存问题记录，并基于已保存的提问上下文快照同步生成本次问题解答。响应 MUST 包含 `question_id`、解答状态和解答正文；响应 MUST NOT 包含当前学习者画像。画像分析和画像更新 MUST 在提交问题响应之后异步执行。

#### Scenario: 提交问题返回解答
- **WHEN** 客户端提交一个有效提问
- **THEN** 系统保存问题记录
- **THEN** 接口响应包含 `question_id` 和本次问题解答正文
- **THEN** 接口响应不包含学习者画像摘要或画像证据列表

#### Scenario: 解答失败时仍保存问题
- **WHEN** 问题解答 LLM 调用失败
- **THEN** 系统保留原始问题记录
- **THEN** 接口响应包含 `question_id` 和明确的解答失败状态

#### Scenario: 画像异步更新
- **WHEN** 提交问题接口返回本次问题解答
- **THEN** 单次问题分析和学习者画像更新在 webapp 进程内轻量后台任务中继续执行
- **THEN** 客户端需要通过画像读取接口查看更新后的画像

#### Scenario: 后台任务不阻塞提交响应
- **WHEN** 客户端提交一个有效提问
- **THEN** 接口只等待问题记录、上下文快照和本次问题解答
- **THEN** 接口不得等待学习者画像更新完成后才返回

### Requirement: 系统必须维护基于提问证据的自然语言学习者画像

系统 SHALL 为当前用户在单份材料产物版本范围内维护一份当前自然语言学习者画像。画像 MUST 基于已保存的问题分析生成，描述当前材料中用户可能不理解的知识点、可能缺少的知识背景和后续内容优化建议。画像 MUST 保存 `material_key`、`material_id` 和 `material_fingerprint`，并使用 `material_key + material_fingerprint` 隔离不同产物版本。画像 MUST 使用自然语言摘要作为主体，而不得要求第一版提供固定能力分数、复杂结构化画像字段或前端传入用户身份。

#### Scenario: 根据多次问题分析更新画像
- **WHEN** 当前用户在同一材料内产生一条或多条问题分析
- **THEN** 系统生成或更新该用户在该材料下的学习者画像
- **THEN** 画像摘要反映这些问题分析中共同或突出的学习困难线索

#### Scenario: 画像限定在材料范围内
- **WHEN** 当前用户在不同材料中提交问题
- **THEN** 系统分别维护不同 `material_key + material_fingerprint` 下的画像
- **THEN** 一个材料的画像不得自动覆盖另一个材料的画像

#### Scenario: 重新生成材料后画像隔离
- **GIVEN** 当前用户已经在某个材料产物版本下产生画像
- **WHEN** 用户重新生成该学习材料并在新产物版本中提交问题
- **THEN** 系统为新 `material_fingerprint` 维护独立画像
- **THEN** 旧画像不得自动迁移、合并或覆盖到新产物版本

### Requirement: 画像结论必须可追溯到提问记录

系统 SHALL 为学习者画像保存证据问题列表。画像中的结论 MUST 能追溯到一个或多个 `question_id`；每个 `question_id` 再通过问题记录追溯到提问锚点和上下文。系统 MUST 提供读取画像时查看证据问题 ID 的能力。

#### Scenario: 画像返回证据问题 ID
- **WHEN** 客户端请求当前学习者画像
- **THEN** 响应中包含画像摘要和 `evidence_question_ids`
- **THEN** `evidence_question_ids` 中的每个 ID 都能对应到已保存的问题记录

#### Scenario: 新画像结论引用已有问题
- **WHEN** 系统根据问题分析更新画像
- **THEN** 新画像版本保存参与本次画像生成的问题 ID
- **THEN** 系统不得生成没有任何问题证据引用的画像结论

### Requirement: webapp 必须暴露提问提交和画像读取接口

webapp SHALL 作为唯一 HTTP API 层接收前端提问并调用 `system_b` 服务。webapp MUST 提供提交问题的写接口和读取当前画像的读接口；问题解答、画像分析、画像汇总和存储逻辑 MUST 位于 `system_b`，而不得直接写在 webapp 路由函数中。`system_b` MUST NOT 直接向前端暴露 HTTP 端点。

#### Scenario: 提交问题接口返回记录和解答
- **WHEN** 客户端向 webapp 提交一个有效提问
- **THEN** webapp 调用 `system_b` 创建问题记录并生成本次问题解答
- **THEN** 接口响应包含问题记录 ID 和解答正文
- **THEN** 接口响应不包含当前画像

#### Scenario: 读取画像接口返回当前自然语言画像
- **WHEN** 客户端按 `material_key` 请求当前画像
- **THEN** webapp 返回当前画像摘要、更新时间和证据问题 ID 列表
- **THEN** 返回的画像对应当前 viewer material 的 `material_fingerprint`

#### Scenario: 提问请求不包含用户身份
- **WHEN** 客户端提交提问或读取当前画像
- **THEN** 请求中不需要提供 `user_id`
- **THEN** 系统使用内部固定当前用户身份完成存储隔离

#### Scenario: webapp 不持有画像业务逻辑
- **WHEN** 检查 webapp 路由实现
- **THEN** 路由只负责请求校验、调用 `system_b` 服务和返回 DTO
- **THEN** 问题分析 prompt、画像汇总和存储读写逻辑位于 `system_b`

#### Scenario: system_b 不直接暴露 HTTP 端点
- **WHEN** 检查后端路由注册
- **THEN** 新增提问和画像接口只注册在 `webapp`
- **THEN** `system_b` 只提供可被 `webapp` 调用的 Python service 接口
