## Why

当前系统已经把 System B 的画像、问题分析和会话边界切换到课程分类作用域，但物理文件布局仍然依赖 `artifacts` 下的平铺目录和 `artifacts/system_b` 下的集中 JSON/JSONL 文件。目录路径与 `material_key` 混用会让后续按课程整理产物时破坏稳定业务身份，也会让 System B 的课程级个性化数据继续堆在同一个总账本里。

本变更把课程注册表升级为材料与存储路径的显式索引：`material_key` 保持唯一业务身份，artifact 路径和 System B 课程存储目录由注册表显式登记，运行时不得再从目录名兜底推断 key 或课程分片。

## What Changes

- 在课程注册表中为每个 material 显式登记 `artifact_path`，用于从 `material_key` 定位 `artifacts` 下的物理目录。
- 在课程注册表的课程分类层显式登记 `system_b_path`，用于定位 `artifacts/system_b` 下的课程级个性化存储目录。
- System A 默认课程输出目录改为使用注册表中的 `artifact_path`，并在渲染 artifact 时通过显式 `material_key` 写入 `course_scope`，不再从 `output_dir` 反推 material key。
- viewer/webapp 按 `material_key` 读取材料时通过注册表解析 `artifact_path`，材料列表也应返回稳定 `material_key`，而不是把 artifact 相对目录当 key。
- System B 文件存储按课程分类分目录保存画像、问题、分析、会话和会话消息；读写入口仍以 `material_key` 或 `profile_scope_id` 解析到注册表登记的课程存储目录。
- 当前材料内的画像、会话列表和继续追问必须通过 `material_key` 精确定位课程分片；仅按 `conversation_id` 读取详情的兼容入口允许扫描注册表登记的课程分片，并在多命中时返回冲突错误。
- 将未登记的临时、复现和探针产物统一隔离到 `artifacts/debug/`；debug artifact 默认不进入正式课程列表或正式课程画像，但可以通过注册表显式登记到 debug 或正式课程作用域后使用 viewer/System B。
- 提供迁移脚本，把现有平铺 `artifacts/courses_*` 产物和集中式 `artifacts/system_b` 文件迁移到注册表登记的目录布局。
- **BREAKING**：注册表格式从仅包含 `material_keys` 的分类清单升级为显式 material 条目；未登记 `artifact_path` 或 `system_b_path` 的课程不能进入新布局的生成、读取或迁移流程。

## Capabilities

### New Capabilities

- `course-artifact-path-registry`: 描述课程注册表如何以稳定 `material_key` 显式登记并解析 artifact 物理路径。
- `system-b-course-storage-partitions`: 描述 System B 如何按课程分类目录分片保存和读取个性化文件。

### Modified Capabilities

- 无。

## Impact

- 影响课程注册表模型与 `courses/course_registry.json` 数据结构。
- 影响 System A 课程输入解析、Studio 课程启动 state、artifact 渲染时 `course_scope` 解析逻辑。
- 影响 webapp 的材料列表、材料详情、原始材料读取和 asset 路径构造。
- 影响 System B 文件存储路径选择、会话消息迁移和默认服务创建。
- 影响历史迁移脚本与测试夹具；需要覆盖旧布局到新布局的 dry-run、实际迁移和 `artifacts/debug/` 跳过/显式登记行为。
- 不新增或重命名 LLM operation_name，不需要新增 LLM 路由配置。
