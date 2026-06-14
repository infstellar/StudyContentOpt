## 1. 后端材料摘要元数据

- [x] 1.1 扩展 `CourseMaterialRegistration` 或相关 registry 读取结构，保留材料在 `courses/course_registry.json` 中的原始登记顺序，作为无法解析课次 order 时的稳定兜底。
- [x] 1.2 扩展 `ViewerMaterialSummary`，新增课程 id、课程名称、课次 id 和课次 order 字段，并保持既有摘要字段不变。
- [x] 1.3 在 `ArtifactMaterialService.list_materials()` 中解析材料所属课程、课程名称和课次后缀，优先读取 `courses/<course_id>/.course_materials_manifest.json` 的 `sub_id -> order` 映射。
- [x] 1.4 为旧序号材料、稳定 `sub_id` 材料、非标准材料和缺少 manifest 的课程实现统一排序兜底，避免按 `material_key` 字符串误排。
- [x] 1.5 补充后端测试，覆盖 `/api/materials` 新增摘要字段、`courses_71998_2` 排在 `courses_71998_10` 前、稳定 `sub_id` 按 manifest order 排序，以及 order 缺失时按 registry 顺序兜底。

## 2. 前端类型与分组状态

- [x] 2.1 更新 `frontend/render-basic/src/types.ts` 的 `ViewerMaterialSummary` 类型，补充后端新增的课程分组和课次排序字段。
- [x] 2.2 在 `App.vue` 中新增课程组折叠状态，并保留现有 `isMaterialsPanelCollapsed` 作为整个 Materials 区块的总折叠开关。
- [x] 2.3 新增 `groupedMaterials` 或等价 computed，将材料摘要按课程 id 分组，并按课次 order、后端兜底顺序和 key 稳定排序。
- [x] 2.4 在材料加载和材料切换流程中自动展开当前选中材料所属课程组，同时保留其它课程组的用户折叠状态。

## 3. 前端渲染与样式

- [x] 3.1 将左侧 `Materials` 平铺列表改为课程组标题加组内材料入口的结构。
- [x] 3.2 课程组标题展示课程名称、course id 和材料数量，并提供明确的展开/折叠交互。
- [x] 3.3 组内材料入口在有课次 order 时展示 order；order 为空时只显示现有 path label 和 period 数量，并保持 active 状态清晰可见。
- [x] 3.4 补充样式，保证课程组标题、折叠按钮和材料行在桌面与窄屏下不重叠、不跳动，并保持工具型低干扰视觉层级。
- [x] 3.5 补充前端测试，覆盖多课程分组、课程折叠/展开、切换材料后自动展开所属课程、当前材料 active 状态和阅读流不被重置。

## 4. 配置与回归确认

- [x] 4.1 确认本变更不新增或重命名任何 LLM 调用层、operation_name、策略执行层或 provider 调用入口，并记录无需更新 `config/llm_route_chains.yaml` 与 `config/llm_route_chains.example.yaml` 的原因：本变更只调整 viewer 列表 DTO 与前端展示，不触发 LLM。
- [x] 4.2 运行后端相关测试，至少覆盖 `tests/test_webapp_api.py` 和 `tests/test_course_registry.py` 中新增或受影响用例。
- [x] 4.3 运行前端相关测试，至少覆盖 `frontend/render-basic/src/App.spec.ts` 中新增或受影响用例。
- [x] 4.4 执行浏览器验证前，先运行 `./run_dev_stack_in_tmux.sh --no-attach` 重启前后端联调环境，并使用当前最新一次有效运行生成的 artifacts，不得直接复用旧产物。
- [x] 4.5 在浏览器中验证 viewer 主页面：多个课程按课程分组展示、组内按 order 升序、`courses_71998_10` 不早于 `courses_71998_2`、稳定 `sub_id` 材料按 manifest order 展示、缺少 manifest 的材料仍可见、折叠课程组不影响当前正文阅读流。
