## ADDED Requirements

### Requirement: 系统必须通过课程注册表解析课程分类

系统 SHALL 提供一个课程注册表，显式记录每个可用于 System B 的 `material_key` 所属 `course_category`。注册表 MUST 是课程分类的唯一事实来源；运行时 MUST NOT 在注册表缺失时根据 `material_key` 名称兜底推断分类。

#### Scenario: 已登记材料解析课程分类
- **WHEN** 系统为一个已登记 `material_key` 解析课程作用域
- **THEN** 系统返回该材料登记的 `course_category`
- **THEN** 系统返回 `profile_scope_id`，其值为 `course_category:<course_category>`

#### Scenario: 未登记材料拒绝进入 System B
- **WHEN** 系统为一个未登记 `material_key` 解析课程作用域
- **THEN** 系统返回明确错误
- **THEN** 系统不得根据 `material_key` 名称生成兜底课程分类

#### Scenario: 注册表不得包含重复材料登记
- **WHEN** 校验课程注册表
- **THEN** 同一个 `material_key` MUST NOT 出现在多个 `course_category` 下
- **THEN** 如果发现重复登记，校验 MUST 失败并指出冲突的 `material_key`

### Requirement: 学习材料产物必须固化课程作用域

系统 SHALL 在新生成或迁移后的 `learning_material.json` 中写入 `course_scope`。`course_scope` MUST 来自课程注册表，并至少包含 `course_category`、可选课程分类名称和 `profile_scope_id`。

#### Scenario: 新产物写入 course_scope
- **WHEN** 系统生成一个已登记材料的 `learning_material.json`
- **THEN** 产物中包含 `course_scope.course_category`
- **THEN** 产物中包含 `course_scope.profile_scope_id`

#### Scenario: 读取产物时校验 registry 一致性
- **WHEN** System B 读取一个带有 `course_scope` 的学习材料产物
- **THEN** 系统校验该 `course_scope` 与注册表中对应 `material_key` 的登记一致
- **THEN** 如果产物与注册表不一致，系统 MUST 返回明确错误

#### Scenario: 缺少 course_scope 的产物需要迁移
- **WHEN** System B 读取一个已登记但缺少 `course_scope` 的历史产物
- **THEN** 系统 MUST 返回需要迁移的明确错误
- **THEN** 系统不得静默补齐或按名称推断分类

### Requirement: 系统必须提供课程分类迁移脚本

系统 SHALL 提供脚本，将历史 artifacts 和 System B 文件存储迁移到课程分类作用域。迁移脚本 MUST 读取课程注册表，MUST NOT 根据 `material_key` 名称兜底猜测课程分类。

#### Scenario: 迁移历史 learning_material
- **WHEN** 开发者运行课程分类迁移脚本
- **THEN** 脚本为已登记的历史 `learning_material.json` 写入 `course_scope`
- **THEN** 写入值与课程注册表保持一致

#### Scenario: 迁移遇到未登记材料
- **WHEN** 迁移脚本发现存在 System B 记录或 artifact 引用未登记 `material_key`
- **THEN** 迁移 MUST 失败并列出未登记材料
- **THEN** 迁移不得通过名称解析自动补齐这些材料

#### Scenario: dry-run 不写入文件
- **WHEN** 开发者以 dry-run 模式运行迁移脚本
- **THEN** 脚本输出将要修改的 artifacts 和 System B 存储文件
- **THEN** 脚本不得写入或覆盖任何文件

### Requirement: 系统必须提供注册表校验能力

系统 SHALL 提供可由测试或命令行调用的注册表校验能力，确保登记数据可以支撑 System B 的强约束运行。

#### Scenario: 校验成功
- **WHEN** 注册表结构合法且没有重复 `material_key`
- **THEN** 校验返回成功

#### Scenario: 校验失败
- **WHEN** 注册表缺少必填字段、包含重复 `material_key` 或引用非法课程分类
- **THEN** 校验返回失败
- **THEN** 错误信息包含足以定位问题的字段或材料 key
