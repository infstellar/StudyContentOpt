## Why

当前 System B 使用 `material_key + material_fingerprint` 作为画像和课程会话边界。这个边界适合静态产物版本隔离，但在学习材料会动态更新的场景下会让用户画像随内容重生成而断裂，无法稳定表达用户在同一课程分类下的连续学习状态。

本次变更将 System B 的个性化作用域改为显式登记的 `course_category`，并要求所有可提问材料必须先登记课程分类。问题记录继续保存提问发生时的上下文快照用于追溯；`material_fingerprint` 从 System B 画像、问题、分析、会话模型、画像/会话 API 响应和存储索引中移除。手动绘图策略的 stale 校验仍保留材料指纹，不属于本次画像作用域变更。

## What Changes

- 新增课程分类注册表，作为 `material_key` 到 `course_category` 的唯一事实来源；运行时不得从 `courses_xxxxx_xx` 名称兜底推断分类。
- 学习材料产物需要带有由注册表解析出的 `course_scope`，至少包含 `course_category` 和 `profile_scope_id`。
- **BREAKING** System B 画像从按 `material_key + material_fingerprint` 隔离，改为按 `course_category` 统一聚合。
- **BREAKING** System B 的 `QuestionRecord`、`QuestionAnalysis`、`LearnerProfile` 和 `ConversationRecord` 新模型不再保存 `material_fingerprint`。
- **BREAKING** System B 的问题分析查询、画像保存、画像读取和课程会话列表改为使用 `profile_scope_id`，不再接收或返回 `material_fingerprint`。
- **BREAKING** 继续追问历史 conversation 时，不再因为当前材料内容指纹变化而拒绝追加；conversation 线程边界由 `conversation_id` 与 `profile_scope_id` 约束。
- 新增迁移脚本，将历史 artifacts 和 `artifacts/system_b` 存储从材料指纹作用域迁移到课程分类作用域，并从迁移后的 System B 记录中移除 `material_fingerprint` 字段。
- 不实现课次级画像、证据老化、证据权重、跨课程共享、证据提交、多用户隔离或新的 Profile Service。

## Capabilities

### New Capabilities

- `course-category-registry`: 定义课程分类注册表、材料登记校验、产物 `course_scope` 写入和历史数据迁移要求。
- `course-category-profile-scope`: 定义 System B 按课程分类维护画像、分析聚合和课程会话边界的行为。

### Modified Capabilities

无。

## Impact

- 新增课程分类注册表文件，建议位置为 `courses/course_registry.json`。
- System A 或 artifact 迁移流程需要向 `learning_material.json` 写入 `course_scope`。
- System B models/storage/service 需要新增 `profile_scope_id` 或等价字段，并移除画像、问题、分析、会话模型字段、画像/会话 API 响应、存储索引和聚合路径上的 `material_fingerprint`。
- webapp 画像读取和课程会话接口需要改为按 `course_category` 对应的画像作用域读取数据。
- 需要迁移 `artifacts/system_b/profiles.json`、`questions.jsonl`、`analyses.jsonl`、`conversations.jsonl` 中的历史记录。
- 测试需要覆盖未登记材料失败、注册表解析、课程分类画像聚合、动态材料更新后画像和会话连续性，以及迁移脚本。
