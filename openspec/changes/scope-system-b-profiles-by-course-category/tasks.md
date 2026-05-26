## 1. 课程注册表与作用域模型

- [ ] 1.1 新增 `courses/course_registry.json`，登记当前可用于 System B 的 `material_key` 与 `course_category`。
- [ ] 1.2 新增课程注册表读取与校验模块，覆盖必填字段、重复 `material_key`、未登记材料和 `profile_scope_id` 生成规则。
- [ ] 1.3 新增 `course_scope` 数据模型或等价 DTO，统一表达 `course_category`、课程分类名称和 `profile_scope_id`。
- [ ] 1.4 为注册表解析和校验添加单元测试，确认运行时不按 `material_key` 名称兜底推断分类。

## 2. Artifact 写入与读取校验

- [ ] 2.1 调整学习材料生成或保存流程，使新 `learning_material.json` 写入来自注册表的 `course_scope`。
- [ ] 2.2 调整 artifact/material 读取链路，读取已存在 `course_scope` 并校验其与注册表一致。
- [ ] 2.3 对缺少 `course_scope` 或与注册表不一致的材料返回明确错误，提示需要登记或迁移。
- [ ] 2.4 添加 artifact 读写测试，覆盖新产物写入、历史产物缺字段失败和 scope 不一致失败。

## 3. System B 存储模型迁移

- [ ] 3.1 为 `QuestionRecord`、`QuestionAnalysis`、`LearnerProfile` 和 `ConversationRecord` 增加 `profile_scope_id` 字段，移除 `material_fingerprint` 字段，并保持问题上下文快照字段可追溯。
- [ ] 3.2 调整 `SystemBFileStorage` 的画像保存和读取 key，从 `material_key::material_fingerprint` 改为 `profile_scope_id`。
- [ ] 3.3 调整问题分析列表、课程会话列表和 conversation 读取逻辑，使用 `profile_scope_id` 过滤。
- [ ] 3.4 移除继续追问时对 `material_fingerprint` 的拒绝逻辑，改为校验 conversation 属于当前材料解析出的同一 `profile_scope_id`。
- [ ] 3.5 添加存储层单元测试，覆盖同一课程分类跨多个 `material_key` 聚合、不同课程分类隔离和动态材料更新后继续追问。

## 4. System B 服务与 webapp 接口

- [ ] 4.1 调整 `LearnerProfileService` 构造问题快照、保存问题、更新画像和读取画像时的作用域解析，统一使用 `profile_scope_id`。
- [ ] 4.2 调整 webapp 提问提交、画像读取、课程会话列表和会话详情相关接口，使后端根据 `material_key` 决定作用域，客户端不能覆盖 `profile_scope_id`。
- [ ] 4.3 更新 API 响应或内部 DTO，移除对外返回的 `material_fingerprint`，并确保当前画像入口不再依赖指纹。
- [ ] 4.4 添加 webapp/API 测试，覆盖未登记材料失败、同课程分类画像共享、不同课程分类画像隔离和动态更新后的会话连续性。

## 5. 历史数据迁移脚本

- [ ] 5.1 新增迁移脚本，支持 dry-run，读取课程注册表并列出将要修改的 artifact 与 `artifacts/system_b` 文件。
- [ ] 5.2 在迁移脚本中为历史 `learning_material.json` 写入 `course_scope`，遇到未登记材料时失败。
- [ ] 5.3 在迁移脚本中迁移 `profiles.json`，将旧 `material_key::material_fingerprint` key 合并为 `profile_scope_id` key，并保留 `evidence_question_ids`。
- [ ] 5.4 在迁移脚本中为 `questions.jsonl`、`analyses.jsonl`、`conversations.jsonl` 补写 `profile_scope_id`，并移除迁移后记录里的 `material_fingerprint`。
- [ ] 5.5 为迁移脚本添加测试，覆盖 dry-run 不写文件、正常迁移、同分类多画像合并和未登记材料失败。

## 6. 配置、验证与回归

- [ ] 6.1 确认本变更未新增或重命名 LLM operation_name，因此不修改 `config/llm_route_chains.yaml` 与 `config/llm_route_chains.example.yaml`，并在实现说明中记录原因。
- [ ] 6.2 运行 System B 相关后端测试，至少覆盖 `tests/test_system_b_service.py` 和 `tests/test_webapp_api.py` 中受影响用例。
- [ ] 6.3 运行新增注册表、artifact scope 和迁移脚本测试。
- [ ] 6.4 执行 `openspec status --change scope-system-b-profiles-by-course-category`，确认 proposal、design、specs 和 tasks 均可用于 apply。
