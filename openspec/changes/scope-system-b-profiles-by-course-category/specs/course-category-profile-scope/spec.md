## ADDED Requirements

### Requirement: System B 画像必须按课程分类作用域维护

System B SHALL 使用 `profile_scope_id` 作为学习者画像的主作用域。第一版 `profile_scope_id` MUST 由课程注册表解析得到，格式为 `course_category:<course_category>`。画像保存、读取和覆盖 MUST 按 `profile_scope_id` 执行。`LearnerProfile` 新模型 MUST NOT 保存 `material_fingerprint`。

#### Scenario: 同一课程分类共享画像
- **WHEN** 用户分别在同一 `course_category` 下的多个 `material_key` 中提交问题
- **THEN** System B 将这些问题分析聚合到同一个 `profile_scope_id`
- **THEN** 画像读取返回该课程分类下的统一画像

#### Scenario: 不同课程分类隔离画像
- **WHEN** 用户在两个不同 `course_category` 下提交问题
- **THEN** System B 分别维护不同 `profile_scope_id` 下的画像
- **THEN** 一个课程分类的画像不得自动合并或覆盖另一个课程分类的画像

#### Scenario: 画像不再按材料指纹隔离
- **WHEN** 同一 `material_key` 的学习材料动态更新并导致内容变化
- **THEN** System B 仍然读取相同 `profile_scope_id` 下的画像
- **THEN** System B 不得因为材料内容变化而创建独立画像作用域

#### Scenario: 画像响应不暴露材料指纹
- **WHEN** 客户端读取某个材料对应的学习者画像
- **THEN** 响应中包含 `profile_scope_id` 和画像摘要
- **THEN** 响应中不得包含 `material_fingerprint`

### Requirement: 问题分析必须按课程分类作用域聚合

System B SHALL 为问题记录和问题分析保存 `profile_scope_id`。画像更新时，系统 MUST 读取同一 `profile_scope_id` 下的已完成问题分析，并基于这些分析更新课程分类画像。`QuestionRecord` 和 `QuestionAnalysis` 新模型 MUST NOT 保存 `material_fingerprint`，系统 MUST NOT 以材料指纹过滤画像更新证据。

#### Scenario: 新问题更新课程分类画像
- **WHEN** 一个已登记材料中的问题分析完成
- **THEN** 系统读取该问题所属 `profile_scope_id` 下的已完成问题分析
- **THEN** 系统更新同一 `profile_scope_id` 下的学习者画像

#### Scenario: 问题记录保留上下文快照
- **WHEN** System B 保存一个问题记录
- **THEN** 问题记录保存 `profile_scope_id`
- **THEN** 问题记录继续保存提问发生时的上下文快照
- **THEN** 问题记录不得保存 `material_fingerprint`

#### Scenario: 问题记录不实现证据权重
- **WHEN** System B 保存问题记录或问题分析
- **THEN** 系统不得要求提供证据权重、证据老化状态或证据提交状态
- **THEN** 画像更新只依赖同一 `profile_scope_id` 下已完成的问题分析

### Requirement: 课程会话必须按课程分类作用域列出和继续

System B SHALL 将 conversation 归属于 `profile_scope_id`。课程会话列表 MUST 返回当前材料所属 `profile_scope_id` 下的 conversation。继续追问既有 conversation 时，系统 MUST 校验 conversation 属于当前材料解析出的同一 `profile_scope_id`。`ConversationRecord` 新模型 MUST NOT 保存 `material_fingerprint`。

#### Scenario: 同一课程分类列出全部会话
- **WHEN** 前端请求某个已登记材料的课程会话列表
- **THEN** 系统解析该材料所属 `profile_scope_id`
- **THEN** 系统返回该 `profile_scope_id` 下的全部 conversation

#### Scenario: 动态更新后继续追问
- **GIVEN** 一个 conversation 创建于某材料动态更新之前
- **WHEN** 用户在材料更新后携带该 `conversation_id` 继续追问
- **THEN** 系统校验该 conversation 与当前材料属于同一 `profile_scope_id`
- **THEN** 系统允许追加消息

#### Scenario: 跨课程分类 conversation 不得继续
- **WHEN** 用户携带属于另一个 `profile_scope_id` 的 `conversation_id` 在当前材料中继续追问
- **THEN** 系统 MUST 拒绝追加
- **THEN** 错误信息足以让前端重新开启当前课程分类下的新 conversation

### Requirement: webapp 必须通过课程分类作用域读取画像和会话

webapp SHALL 在处理画像读取、提问提交和课程会话列表请求时，通过当前 `material_key` 解析 `profile_scope_id`，并调用 System B 的课程分类作用域接口。前端请求 MUST NOT 传入 `profile_scope_id` 作为可信来源。

#### Scenario: 读取当前材料对应的课程画像
- **WHEN** 客户端按 `material_key` 请求学习者画像
- **THEN** webapp 通过注册表和产物 `course_scope` 解析 `profile_scope_id`
- **THEN** webapp 返回该 `profile_scope_id` 下的画像

#### Scenario: 提交问题时后端决定作用域
- **WHEN** 客户端提交问题
- **THEN** webapp 或 System B 根据 `material_key` 解析 `profile_scope_id`
- **THEN** 客户端不得通过请求体覆盖该作用域

#### Scenario: 未登记材料接口失败
- **WHEN** 客户端对未登记材料提交问题、读取画像或读取会话列表
- **THEN** webapp 返回明确失败
- **THEN** System B 不得创建问题、画像或 conversation

### Requirement: 迁移后的历史画像必须按课程分类读取

System B SHALL 支持将历史 `material_key + material_fingerprint` 画像迁移为 `profile_scope_id` 画像。迁移后，画像读取 MUST 使用新的课程分类 key；旧 key 不再作为当前画像读取路径，迁移后的 System B 记录 MUST NOT 保留 `material_fingerprint` 字段。

#### Scenario: 合并同一课程分类下的历史画像
- **WHEN** 迁移脚本发现同一 `course_category` 下存在多个旧画像
- **THEN** 迁移生成一个 `profile_scope_id` 下的当前画像
- **THEN** 迁移保留可追溯的 `evidence_question_ids`

#### Scenario: 迁移后旧指纹 key 不再作为当前入口
- **WHEN** 客户端读取某个材料的学习者画像
- **THEN** 系统使用该材料所属 `profile_scope_id` 查找画像
- **THEN** 系统不得继续使用 `material_key::material_fingerprint` 作为当前画像入口

#### Scenario: 迁移后记录移除材料指纹
- **WHEN** 迁移脚本完成历史 System B 存储迁移
- **THEN** 迁移后的画像、问题、分析和 conversation 记录包含 `profile_scope_id`
- **THEN** 迁移后的画像、问题、分析和 conversation 记录不包含 `material_fingerprint`
