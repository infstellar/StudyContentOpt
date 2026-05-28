## ADDED Requirements

### Requirement: 课程注册表必须显式登记 System B 存储路径

系统 SHALL 在课程注册表的每个课程分类中显式登记 `system_b_path`。`system_b_path` MUST 是 `artifacts/system_b` 根目录下的相对目录路径。System B MUST 使用注册表解析出的 `system_b_path` 读写该课程分类下的个性化文件。

#### Scenario: 已登记课程分类解析 System B 路径
- **WHEN** System B 为一个已登记 `material_key` 解析存储位置
- **THEN** 系统通过注册表得到该材料所属课程分类
- **THEN** 系统使用该课程分类登记的 `system_b_path`
- **THEN** 系统在 `artifacts/system_b/<system_b_path>` 下读写个性化文件

#### Scenario: 缺少 system_b_path 的课程分类拒绝使用
- **WHEN** System B 解析到一个未登记 `system_b_path` 的课程分类
- **THEN** 系统返回明确错误
- **THEN** 系统不得根据 `course_category` 名称兜底生成存储目录

#### Scenario: system_b_path 必须限制在 system_b 根目录内
- **WHEN** 校验课程注册表
- **THEN** 每个 `system_b_path` MUST 是相对路径
- **THEN** 每个 `system_b_path` MUST NOT 包含会逃逸 `artifacts/system_b` 根目录的路径片段

### Requirement: System B 文件必须按课程目录分片保存

System B SHALL 按课程分类目录保存画像、问题、分析、会话和会话消息文件。同一 `profile_scope_id` 下的数据 MUST 存储在同一个 `system_b_path` 目录中；不同课程分类的数据 MUST 存储在不同目录中。

#### Scenario: 新问题写入课程分片目录
- **WHEN** 用户在某个已登记材料中提交问题
- **THEN** System B 解析该材料所属 `system_b_path`
- **THEN** 问题记录写入 `artifacts/system_b/<system_b_path>/questions.jsonl`
- **THEN** 问题分析、画像和会话消息写入同一课程目录下的对应文件

#### Scenario: 同一课程分类共享同一存储目录
- **WHEN** 用户分别在同一课程分类下的多个 `material_key` 中提交问题
- **THEN** System B 把这些记录写入同一个 `system_b_path` 目录
- **THEN** 画像读取只读取该课程目录中的当前画像文件

#### Scenario: 不同课程分类物理隔离
- **WHEN** 用户在两个不同课程分类下提交问题
- **THEN** System B 把两个课程分类的数据写入不同 `system_b_path` 目录
- **THEN** 一个课程目录中的画像、问题、分析和会话文件不得自动包含另一个课程目录的数据

### Requirement: System B 读取必须优先使用课程分片

System B SHALL 在读取当前画像、问题分析列表、课程会话列表和 conversation detail 时优先根据当前材料或已解析作用域定位课程分片目录。客户端 MUST NOT 直接传入 `system_b_path` 作为可信来源。

#### Scenario: 读取当前材料画像
- **WHEN** 客户端按 `material_key` 请求学习者画像
- **THEN** 后端通过注册表解析 `profile_scope_id` 和 `system_b_path`
- **THEN** 后端只从对应课程分片读取画像

#### Scenario: 读取当前课程会话列表
- **WHEN** 客户端按 `material_key` 请求课程会话列表
- **THEN** 后端通过注册表解析 `system_b_path`
- **THEN** 后端只列出该课程分片中的 conversation

#### Scenario: 跨课程 conversation 不得继续
- **WHEN** 用户在当前材料中携带属于其他课程分片的 `conversation_id` 继续追问
- **THEN** System B 拒绝追加消息
- **THEN** System B 不得为了匹配该 conversation 而把消息写入当前课程目录

#### Scenario: conversation detail 兼容入口全分片未命中
- **WHEN** 客户端仅按 `conversation_id` 请求 conversation detail
- **AND** System B 在注册表登记的所有 `system_b_path` 中未找到该 conversation
- **THEN** System B 返回 not found

#### Scenario: conversation detail 兼容入口单分片命中
- **WHEN** 客户端仅按 `conversation_id` 请求 conversation detail
- **AND** System B 在注册表登记的所有 `system_b_path` 中找到唯一匹配 conversation
- **THEN** System B 返回该 conversation 及其消息

#### Scenario: conversation detail 兼容入口多分片冲突
- **WHEN** 客户端仅按 `conversation_id` 请求 conversation detail
- **AND** System B 在多个 `system_b_path` 中找到相同 `conversation_id`
- **THEN** System B 返回冲突错误
- **THEN** System B 不得随机选择其中一个课程分片返回

### Requirement: 迁移脚本必须将集中式 System B 文件拆分到课程目录

系统 SHALL 提供迁移脚本，将现有 `artifacts/system_b` 下的集中式画像、问题、分析、会话和会话消息文件拆分到注册表登记的课程目录。迁移 MUST 基于 `profile_scope_id`、`material_key` 或 conversation 所属关系确定目标目录，MUST NOT 根据文件顺序或目录名猜测课程。

#### Scenario: dry-run 列出 System B 拆分计划
- **WHEN** 开发者以 dry-run 模式运行 System B 存储迁移
- **THEN** 脚本列出每个源文件中将写入的目标课程目录
- **THEN** 脚本不改写任何 System B 文件

#### Scenario: profiles 按课程目录拆分
- **WHEN** 迁移脚本处理集中式 `profiles.json`
- **THEN** 每个画像写入其 `profile_scope_id` 对应课程目录下的 `profiles.json`
- **THEN** 不同课程分类的画像不会写入同一个课程目录

#### Scenario: conversation messages 根据 conversation 所属课程迁移
- **WHEN** 迁移脚本处理 `conversation_messages.jsonl`
- **THEN** 脚本根据 `conversations.jsonl` 建立 `conversation_id` 到课程目录的映射
- **THEN** 每条会话消息写入其 conversation 所属课程目录

#### Scenario: 无法定位课程的记录导致迁移失败
- **WHEN** 迁移脚本遇到无法通过注册表或 conversation 所属关系定位课程目录的 System B 记录
- **THEN** 迁移失败并列出记录来源
- **THEN** 迁移不得把该记录写入默认课程目录
