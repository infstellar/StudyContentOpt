## ADDED Requirements

### Requirement: 材料摘要 MUST 提供课程分组元数据
系统 MUST 在 `/api/materials` 返回的每个材料摘要中提供课程分组所需的元数据。摘要 MUST 保留现有 `key`、`title`、`path_label`、`period_count` 和 `section_count` 字段，并新增可供前端分组展示的课程 id、课程名称、课次 id 和课次 order 字段。前端 MUST 使用这些摘要字段进行分组和展示，不得依赖解析 `material_key` 推断课程结构。

#### Scenario: 返回课程材料摘要
- **WHEN** `/api/materials` 返回已注册的课程材料
- **THEN** 每个材料摘要 MUST 包含可用于分组的课程 id
- **AND** 每个材料摘要 MUST 包含课程显示名称或可回退显示的课程 id
- **AND** 每个材料摘要 MUST 保留既有摘要字段

#### Scenario: 返回非标准材料摘要
- **WHEN** 某个已注册材料无法解析出课次 order
- **THEN** 系统 MUST 仍返回该材料摘要
- **AND** 该材料摘要 MUST 包含可用的课程分组 id
- **AND** 该材料摘要的课次 order MUST 允许为空

### Requirement: 材料列表 MUST 按课程分组展示
viewer 左侧 `Materials` 区 MUST 按课程 id 对材料摘要分组展示。同一课程组 MUST 显示课程名称、课程 id 和材料数量。课程组 MUST 支持折叠与展开；折叠课程组时，该组内材料入口 MUST 隐藏，但其它课程组和当前页面状态 MUST 保持可用。

#### Scenario: 多课程材料列表
- **WHEN** `/api/materials` 返回来自多个课程 id 的材料
- **THEN** viewer MUST 在 `Materials` 区渲染多个课程组
- **AND** 每个材料入口 MUST 出现在且只出现在它所属课程组中
- **AND** 课程组标题 MUST 能让用户区分课程 id 或课程名称

#### Scenario: 折叠课程组
- **WHEN** 用户折叠某个课程组
- **THEN** viewer MUST 隐藏该课程组内的材料入口
- **AND** viewer MUST 保留其它课程组的展开状态
- **AND** viewer MUST NOT 卸载或重置当前已加载材料正文

### Requirement: 同一课程内材料 MUST 按课次 order 排序
系统 MUST 在同一课程组内按课次 order 升序展示材料。稳定 `sub_id` 材料 MUST 优先使用 `courses/<course_id>/.course_materials_manifest.json` 中的 `sub_id -> order` 映射；旧序号材料在缺少 manifest 映射时 MUST 使用数字后缀作为兼容 order；无法解析 order 的材料 MUST 使用 registry 原始顺序和 material key 作为稳定兜底。

#### Scenario: 旧序号材料按数字顺序展示
- **WHEN** 同一课程存在 `courses_71998_2` 和 `courses_71998_10`
- **THEN** viewer MUST 在该课程组内把 `courses_71998_2` 展示在 `courses_71998_10` 之前

#### Scenario: 稳定 sub_id 材料按 manifest order 展示
- **WHEN** 本地 manifest 记录 `sub_id: 524638` 的 `order` 为 14
- **AND** registry 中存在 `courses_71998_524638`
- **THEN** `/api/materials` MUST 将该材料摘要的课次 order 解析为 14
- **AND** viewer MUST 按该 order 放置材料入口

#### Scenario: order 缺失时使用稳定兜底
- **WHEN** 同一课程组内某些材料没有可解析课次 order
- **THEN** viewer MUST 仍展示这些材料
- **AND** 这些材料 MUST 使用稳定兜底顺序展示，避免刷新后顺序随机变化

### Requirement: 当前选中材料所属课程 MUST 保持可见
viewer MUST 保证当前选中材料所属课程组处于展开状态。用户选择某个材料时，系统 MUST 自动展开该材料所在课程组；若用户折叠了其它课程组，系统 MUST 保留这些折叠状态。

#### Scenario: 选择折叠课程中的材料
- **WHEN** 用户通过任意入口选择了某个材料
- **THEN** viewer MUST 展开该材料所属课程组
- **AND** viewer MUST 在该课程组中标记当前材料入口为 active

#### Scenario: 切换到其它课程材料
- **WHEN** 用户从一个课程组中的材料切换到另一个课程组中的材料
- **THEN** viewer MUST 展开新材料所属课程组
- **AND** viewer MUST NOT 强制展开所有其它课程组

### Requirement: 材料分组 MUST 保持现有阅读流行为
材料分组折叠 MUST 只影响左侧材料选择区的组织方式。系统 MUST 保持现有材料加载、period 导航、辅助内容入口、提问、字号设置和正文渲染行为不变。

#### Scenario: 点击分组内材料
- **WHEN** 用户点击课程组内的材料入口
- **THEN** viewer MUST 加载对应材料详情
- **AND** viewer MUST 初始化或恢复该材料的 period 阅读流
- **AND** viewer MUST 保持现有辅助内容区和正文渲染能力可用

#### Scenario: 课次 order 为空的材料入口
- **WHEN** 某个材料摘要的课次 order 为空
- **THEN** viewer MUST 在材料入口中显示 path label 和 period 数量
- **AND** viewer MUST NOT 额外显示“未排序”或等价兜底标签
