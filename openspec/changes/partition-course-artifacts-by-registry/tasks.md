## 1. 注册表模型与数据迁移准备

- [x] 1.1 扩展课程注册表模型，支持分类级 `system_b_path` 和材料级 `materials[].material_key`、`materials[].artifact_path`。
- [x] 1.2 增加注册表校验：`material_key` 全局唯一、`artifact_path` 全局唯一、`system_b_path` 合法且不逃逸根目录。
- [x] 1.3 更新 `courses/course_registry.json`，把现有 `material_keys` 清单迁移为显式 `materials` 条目，并为每个课程分类登记 `system_b_path`。
- [x] 1.4 更新注册表单元测试，覆盖新格式解析、旧格式拒绝或迁移辅助、重复路径失败、路径逃逸失败和 debug 路径显式登记。

## 2. System A artifact 输出路径

- [x] 2.1 在课程身份解析结果和图初始 state 中加入显式 `material_key`。
- [x] 2.2 调整默认课程输出目录解析，通过注册表中的 `artifact_path` 生成 `artifacts/<artifact_path>`。
- [x] 2.3 调整 Studio 课程启动请求，确保提交给 LangGraph 的初始 state 包含 `material_key` 和注册表解析出的输出目录。
- [x] 2.4 调整 `render_artifacts()` 的 `course_scope` 写入逻辑，使用 state 中的 `material_key` 查询注册表，不再从 `output_dir` 反推 key。
- [x] 2.5 更新 System A 相关测试，覆盖新默认输出目录、显式 `material_key` 写入 `course_scope`、`output_dir` 改变不改变 key。

## 3. viewer/webapp artifact 读取

- [x] 3.1 调整 artifact material service，通过注册表从 `material_key` 解析 `artifact_path` 后读取 `learning_material.json`。
- [x] 3.2 调整材料列表逻辑，返回注册表中的稳定 `material_key`，并避免把 `artifact_path` 当作 key。
- [x] 3.3 调整 asset URL 或路径标签生成，确保新目录下图片、绘图解释等资源仍能通过 `/api/assets` 访问。
- [x] 3.4 更新 webapp/API 测试，覆盖列表、详情、raw material、未登记 key 失败和新目录资源读取。

## 4. System B 课程分片存储

- [x] 4.1 设计并实现按课程解析的 System B 存储入口，根据 `material_key` 或 `profile_scope_id` 定位 `artifacts/system_b/<system_b_path>`。
- [x] 4.2 调整画像、问题、分析、conversation 和 conversation message 写入逻辑，使同一课程分类写入同一课程目录。
- [x] 4.3 调整画像读取、分析列表、课程会话列表和继续追问逻辑，通过当前 `material_key` 精确定位课程分片。
- [x] 4.4 调整仅按 `conversation_id` 读取 conversation detail 的兼容入口，扫描注册表登记的课程分片，并实现 0 个 not found、1 个返回、多于 1 个冲突。
- [x] 4.5 保持跨课程 conversation 追加拒绝逻辑，确保错误 conversation 不会把消息写入当前课程目录。
- [x] 4.6 更新 System B 存储与服务测试，覆盖同课程共享目录、不同课程物理隔离、conversation message 归属、跨课程拒绝、conversation detail 0/1/多命中行为。

## 5. 迁移脚本

- [x] 5.1 扩展或新增迁移脚本，支持 dry-run 展示 artifact 目录移动计划、`artifacts/debug/` 跳过计划和 System B 文件拆分计划。
- [x] 5.2 实现 artifact 目录迁移，将已登记材料整理到 `artifacts/<artifact_path>` 并校验/写入一致的 `course_scope`。
- [x] 5.3 实现 `profiles.json`、`questions.jsonl`、`analyses.jsonl`、`conversations.jsonl` 按课程分片拆分。
- [x] 5.4 实现 `conversation_messages.jsonl` 迁移，根据 `conversation_id -> system_b_path` 映射写入对应课程目录。
- [x] 5.5 为迁移脚本添加测试，覆盖 dry-run 不写文件、正常迁移、未登记正式 artifact 失败、未登记 debug artifact 默认跳过、已登记 debug artifact 正常处理、无法定位消息失败和路径冲突失败。

## 6. 配置、验证与回归

- [x] 6.1 检查 `config/llm_route_chains.yaml` 与 `config/llm_route_chains.example.yaml`，确认本变更未新增或重命名 LLM operation_name，并在实现记录中说明无需修改路由配置。
- [x] 6.2 运行注册表、System A、System B、webapp 和迁移脚本相关测试，至少覆盖 `tests/test_course_registry.py`、`tests/test_course_inputs.py`、`tests/test_studio_course_run.py`、`tests/test_assembly_nodes.py`、`tests/test_system_b_models_storage.py`、`tests/test_system_b_service.py`、`tests/test_webapp_api.py` 和迁移测试。
- [x] 6.3 使用当前最新一次有效运行生成的 artifacts 执行迁移 dry-run 和实际迁移验证，不得直接复用未确认有效的旧产物作为最终验证依据。
- [x] 6.4 浏览器验证前运行 `./run_dev_stack_in_tmux.sh --no-attach` 重启前后端联调环境。
- [x] 6.5 浏览器验证材料列表、材料详情、资源图片加载、画像读取、提问工作区历史会话列表和继续追问主流程。
- [x] 6.6 执行 `openspec status --change partition-course-artifacts-by-registry`，确认 proposal、design、specs 和 tasks 均完整。
