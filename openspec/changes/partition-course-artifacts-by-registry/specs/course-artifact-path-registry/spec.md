## ADDED Requirements

### Requirement: 课程注册表必须显式登记 artifact 路径

系统 SHALL 在课程注册表中为每个可被 viewer 或 System B 使用的 `material_key` 显式登记 `artifact_path`。`artifact_path` MUST 是 `artifacts` 根目录下的相对目录路径。系统 MUST NOT 在注册表缺少 `artifact_path` 时通过 `material_key`、课程分类或目录扫描兜底推断 artifact 路径。

#### Scenario: 已登记 material_key 解析 artifact 路径
- **WHEN** 系统为一个已登记 `material_key` 解析 artifact 位置
- **THEN** 系统返回注册表中登记的 `artifact_path`
- **THEN** 系统使用 `artifacts/<artifact_path>/learning_material.json` 作为材料 JSON 路径

#### Scenario: 缺少 artifact_path 的材料拒绝使用
- **WHEN** 系统解析一个已登记课程分类但未登记 `artifact_path` 的材料
- **THEN** 系统返回明确错误
- **THEN** 系统不得根据 `material_key` 名称或当前目录布局生成兜底 artifact 路径

#### Scenario: artifact_path 必须限制在 artifacts 根目录内
- **WHEN** 校验课程注册表
- **THEN** 每个 `artifact_path` MUST 是相对路径
- **THEN** 每个 `artifact_path` MUST NOT 包含会逃逸 `artifacts` 根目录的路径片段

### Requirement: material_key 与 artifact_path 必须全局唯一

系统 SHALL 校验课程注册表中每个 `material_key` 和每个 `artifact_path` 在全局范围内唯一。一个 artifact 目录 MUST NOT 被多个材料登记；一个材料 key MUST NOT 出现在多个课程分类或多个 material 条目中。

#### Scenario: 重复 material_key 校验失败
- **WHEN** 课程注册表中同一个 `material_key` 出现在多个 material 条目
- **THEN** 注册表校验失败
- **THEN** 错误信息包含冲突的 `material_key`

#### Scenario: 重复 artifact_path 校验失败
- **WHEN** 课程注册表中两个 material 条目登记相同 `artifact_path`
- **THEN** 注册表校验失败
- **THEN** 错误信息包含冲突的 `artifact_path`

### Requirement: System A 必须使用显式 material_key 写入 course_scope

System A SHALL 在真实课程运行的图状态中携带显式 `material_key`。写入 `learning_material.json` 的 `course_scope` 时，System A MUST 使用该 `material_key` 查询课程注册表。System A MUST NOT 从 `output_dir` 相对 `artifacts` 的路径反推出 `material_key`。

#### Scenario: 真实课程运行使用注册表输出目录
- **WHEN** 开发者按课程 ID 和课次编号启动 System A 课程运行
- **THEN** 系统构造稳定 `material_key`
- **THEN** 系统通过注册表解析该 `material_key` 对应的 `artifact_path`
- **THEN** 默认输出目录为 `artifacts/<artifact_path>`

#### Scenario: 渲染产物使用显式 material_key 解析 course_scope
- **WHEN** System A 渲染一个带有 `material_key` 的学习材料产物
- **THEN** 系统通过注册表解析该 `material_key` 的课程作用域
- **THEN** `learning_material.json` 包含与注册表一致的 `course_scope`

#### Scenario: output_dir 变化不改变 material_key
- **WHEN** 同一个 `material_key` 的 `artifact_path` 在注册表中调整
- **THEN** System A 仍使用相同 `material_key` 写入 `course_scope`
- **THEN** 系统不得把新的 artifact 相对路径当作新的 `material_key`

### Requirement: viewer 必须通过注册表按 material_key 读取 artifact

viewer/webapp SHALL 使用 `material_key` 作为材料 API 身份，并通过课程注册表解析 artifact 物理路径。材料列表、材料详情和原始材料读取响应中的材料 key MUST 是注册表中的 `material_key`，而不是 `artifact_path`。

#### Scenario: 材料列表返回稳定 material_key
- **WHEN** 客户端请求材料列表
- **THEN** 响应中的每个材料使用注册表登记的 `material_key`
- **THEN** 响应不得把 `artifact_path` 当作材料 key

#### Scenario: 材料详情按 artifact_path 读取
- **WHEN** 客户端按 `material_key` 请求材料详情
- **THEN** webapp 通过注册表解析对应 `artifact_path`
- **THEN** webapp 从 `artifacts/<artifact_path>/learning_material.json` 读取材料

#### Scenario: 未登记 material_key 拒绝读取
- **WHEN** 客户端请求一个未登记 `material_key` 的材料详情
- **THEN** webapp 返回明确失败
- **THEN** webapp 不得扫描 artifact 目录并尝试匹配同名目录

### Requirement: 迁移脚本必须整理 artifact 目录到注册表路径

系统 SHALL 提供迁移脚本，将已登记材料的历史 artifact 目录整理到注册表登记的 `artifact_path`。迁移脚本 MUST 支持 dry-run，且 MUST NOT 为未登记正式材料推断目标路径。位于 `artifacts/debug/` 下且未登记的临时 artifact MUST 被视为隔离的调试产物，默认跳过而不是阻塞正式迁移。

#### Scenario: dry-run 列出 artifact 迁移计划
- **WHEN** 开发者以 dry-run 模式运行 artifact 目录迁移
- **THEN** 脚本列出每个已登记材料的源目录和目标 `artifact_path`
- **THEN** 脚本不移动、不复制、不覆盖任何文件

#### Scenario: 实际迁移写入注册表路径
- **WHEN** 开发者执行 artifact 目录迁移
- **THEN** 每个已登记材料的 `learning_material.json` 位于 `artifacts/<artifact_path>/learning_material.json`
- **THEN** 迁移后的材料 `course_scope` 与注册表一致

#### Scenario: 发现未登记 artifact 时失败
- **WHEN** 迁移脚本发现包含 `learning_material.json` 但未登记的 artifact 目录
- **AND** 该目录不位于 `artifacts/debug/` 下
- **THEN** 迁移失败并列出该目录
- **THEN** 迁移不得为该目录生成兜底 `material_key` 或 `artifact_path`

#### Scenario: 未登记 debug artifact 默认跳过
- **WHEN** 迁移脚本发现位于 `artifacts/debug/` 下且未登记的 artifact 目录
- **THEN** 脚本在计划或结果中标记该目录被跳过
- **THEN** 脚本不得把该目录加入默认材料列表或 System B 课程存储

#### Scenario: 已登记 debug artifact 按注册表迁移
- **WHEN** `artifacts/debug/` 下的 artifact 已在注册表中登记 `material_key` 和 `artifact_path`
- **THEN** 迁移脚本按注册表登记处理该材料
- **THEN** 该材料是否使用 System B 由其登记课程分类和 `system_b_path` 决定
