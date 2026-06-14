## Context

viewer 当前通过 `/api/materials` 获取材料摘要，前端 `Materials` 区直接按返回数组平铺渲染。后端 `ArtifactMaterialService.list_materials()` 遍历 `CourseRegistry.iter_materials()`，而 `iter_materials()` 目前按 `material_key` 字符串排序。这个顺序对 `courses_71998_10`、`courses_71998_2` 这类旧序号 key 不可靠，对 `courses_71998_<sub_id>` 这类稳定身份 key 更无法表达课次顺序。

项目已经通过 `stabilize-course-lesson-identity` 明确：`sub_id` 是稳定课次身份，`order` 是当前成功下载集合中的展示/批处理顺序。viewer 材料列表应该消费这套身份语义，而不是继续从 key 字符串猜测课程结构。

## Goals / Non-Goals

**Goals:**

- `/api/materials` 返回足够的课程分组和课次排序元数据。
- 左侧 `Materials` 区按课程分组展示，并支持课程组折叠/展开。
- 同一课程内材料按课次 `order` 升序展示。
- 稳定 `sub_id` 材料优先通过本地 `.course_materials_manifest.json` 解析 `order`。
- 历史旧序号材料、非课程样例材料和缺少 manifest 的材料仍可正常展示。
- 当前选中材料所属课程在列表中保持可见。

**Non-Goals:**

- 不改变课程课次身份规则，不把 `order` 重新作为稳定 identity。
- 不自动写入或重排 `courses/course_registry.json`。
- 不改变单材料详情接口、学习材料 JSON schema 或 artifacts 目录结构。
- 不新增课程搜索、筛选、拖拽排序或跨课程批量操作。
- 不新增任何 LLM 调用层、operation_name、策略执行层或 provider 调用入口；因此不需要同步 `config/llm_route_chains.yaml` 与 `config/llm_route_chains.example.yaml`。

## Decisions

### 1. 后端负责输出展示元数据，前端不解析 material_key

`ViewerMaterialSummary` 扩展为包含课程分组字段和课次排序字段。建议字段包括：

- `course_id`: 分组使用的课程 id 或 registry category。
- `course_name`: registry category name，没有时为空或回退到 `course_id`。
- `lesson_order`: 组内排序用的整数，可为空。
- `lesson_id`: 当前材料对应的稳定课次 id 或旧序号后缀，可为空。
- `sort_label`: 可选展示标签，例如 `01` 或 `未排序`，也可由前端基于 `lesson_order` 生成。

前端只使用这些字段分组和排序，不再从 `material.key` 或 `path_label` 中推断课程结构。这样能避免把旧 key、新 `sub_id` key、样例 key 的兼容逻辑散落到 UI 组件里。

备选方案是在前端解析 `courses_<course_id>_<suffix>`。这会复制后端已有课程注册表和 manifest 知识，也会让非标准 material key 的展示变脆弱，因此不采用。

### 2. `lesson_order` 的解析优先级由后端统一定义

后端解析每个注册材料的排序元数据时采用以下优先级：

1. 从 registry category 得到 `course_id` 和 `course_name`。
2. 对形如 `courses_<course_id>_<suffix>` 的材料，识别末尾 `suffix`。
3. 如果 `courses/<course_id>/.course_materials_manifest.json` 存在，优先用其中 `sub_id -> order` 映射解析稳定 `sub_id` 材料。
4. 如果 suffix 是旧数字序号且没有匹配到 manifest，则把该数字作为兼容 `lesson_order`。
5. 如果无法得到数字顺序，则保留 `lesson_order = null`，并使用 registry 顺序和 `material_key` 作为稳定兜底。

这条规则保留历史材料可见性，同时不把 `sub_id` 误当成排序号。若同一课程中既有旧序号材料又有稳定 `sub_id` 材料，优先按解析出的 `lesson_order` 排序；同 order 冲突时用 registry 顺序再用 key 兜底，避免列表抖动。

### 3. CourseRegistry 应保留 registry 原始顺序用于兜底

当前 `CourseRegistry` 只保存 `materials_by_key` 并按 key 排序输出。为了让无法解析 `order` 的材料仍按人工登记顺序展示，需要在 registry 加载时记录材料条目的原始顺序，或者让 `iter_materials()` 返回带 registry index 的结构。

设计倾向于给 `CourseMaterialRegistration` 增加 `registry_order` 字段，由加载器在遍历 category 和 materials 时赋值。这个字段只用于展示兜底和测试断言，不改变 material identity。

### 4. 前端以课程组为最小折叠单元

前端新增 `groupedMaterials` computed，将材料摘要按 `course_id` 聚合，组内按 `lesson_order`、后端返回顺序和 key 排序。每个课程组渲染一个标题行，标题行显示课程名、course id 和材料数量，并提供折叠/展开按钮。

默认策略：

- 首次加载时展开当前选中材料所属课程。
- 用户手动折叠/展开后，状态在当前页面会话内保留。
- 当用户选择某个材料时，该材料所属课程必须自动展开，避免选中项不可见。
- 非课程或无法归类材料沿用 registry category name 作为分组文案，避免前端生成额外的“其他材料”概念。

该设计保留现有 `isMaterialsPanelCollapsed` 作为整个 Materials 区块的总开关；课程组折叠是它内部的二级状态。

### 5. 视觉层级保持工具型和低干扰

课程组标题应比材料按钮更像分组控件，而不是新的卡片层。材料行继续复用现有 `nav-button` 节奏；有 `lesson_order` 时显示课次序号，`lesson_order` 为空时只显示现有 `path_label` 和 period 数量，不额外显示“未排序”。避免引入大面积新色块或嵌套卡片。

## Browser Validation

- 验证页面：viewer 主页面左侧 `Materials` 区、材料切换后的正文阅读区。
- 关键主流程：打开包含多个课程的 artifacts；确认 Materials 区按课程分组；展开课程后确认课次按 `order` 升序；点击某一课次后正文正常加载；折叠其它课程不影响当前课程。
- 边界场景：`courses_71998_10` 排在 `courses_71998_2` 后；稳定 `sub_id` 材料按 manifest order 排；缺少 manifest 的课程仍展示；样例/验证材料进入合理分组；窄屏下课程标题、折叠按钮和材料行文字不互相遮挡。
- 验证前必须先运行 `./run_dev_stack_in_tmux.sh --no-attach` 重启前后端联调环境，并使用当前最新一次有效运行生成的 artifacts，不得直接复用旧产物。

## Risks / Trade-offs

- [manifest 与 registry 不完全一致] → 只把 manifest 作为排序来源；registry 仍决定哪些材料可展示，缺失映射时使用兼容兜底。
- [同一课程同时存在旧序号和稳定 sub_id 条目] → 允许并列展示，排序冲突时用 registry order 和 key 稳定兜底；不在 viewer 中做去重或迁移。
- [非标准 material_key 无法解析 lesson_order] → 归入对应 registry category，并在组内按 registry order 展示。
- [课程组过多导致左侧栏变长] → 首版提供折叠能力；搜索或过滤不纳入本次范围。
- [后端 DTO 字段增加影响旧前端] → 当前前后端同仓联动，新增字段为向后兼容；旧字段保持不变。

## Migration Plan

无需迁移历史 artifacts 或学习材料 JSON。部署后 `/api/materials` 增加摘要字段，前端使用新字段渲染课程分组。若需要回滚，可恢复前端平铺渲染；后端新增字段可以保留，不影响旧调用方读取原有字段。

## Open Questions

无
