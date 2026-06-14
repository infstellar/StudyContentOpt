## Why

当前 viewer 左侧 `Materials` 列表把所有学习材料平铺展示，并且后端材料列表按 `material_key` 字符串排序。随着课程资料逐步从旧序号身份迁移到稳定 `sub_id`，同一课程下的课次会被打散，`courses_71998_10` 这类 key 也可能排在 `courses_71998_2` 前面，影响用户按课程顺序阅读。

这次变更要让材料选择区按课程聚合，并按明确的课次 `order` 展示，让 viewer 的入口结构和课程真实学习顺序一致。

## What Changes

- 扩展 `/api/materials` 返回的材料摘要，提供课程分组和课次排序所需的稳定元数据。
- viewer 左侧 `Materials` 区按 `course id` / 课程分类分组展示，同一课程可以折叠和展开。
- 每个课程分组内的材料按课次 `order` 升序展示，而不是按 `material_key` 字符串顺序展示。
- 对稳定 `sub_id` 材料优先使用 `courses/<course_id>/.course_materials_manifest.json` 中的 `sub_id -> order` 映射。
- 对旧序号材料和缺少 manifest 的材料提供兼容排序兜底，确保历史样例仍可展示。
- 当前选中材料所属课程应保持可见，避免用户切换材料后被折叠状态困住。
- 不改变单个材料详情接口、学习材料 JSON schema、System A 产物结构或课程课次身份规则。

## Capabilities

### New Capabilities

- `viewer-course-material-grouping`: 定义 viewer 材料选择区按课程分组折叠、组内按课次 order 排序，以及后端材料摘要元数据的展示契约。

### Modified Capabilities

无

## Impact

- 后端 `src/study_content_opt/webapp/models.py` 需要扩展 `ViewerMaterialSummary`。
- 后端 `src/study_content_opt/webapp/service.py` 和 `src/study_content_opt/course_registry.py` 需要提供课程分组、课程名和排序元数据。
- 前端 `frontend/render-basic/src/types.ts` 需要同步材料摘要类型。
- 前端 `frontend/render-basic/src/App.vue` 需要把平铺材料列表改为课程分组折叠列表，并维护折叠状态。
- 前端样式 `frontend/render-basic/src/style.css` 需要补充课程组标题、折叠按钮和课次行的视觉层级。
- 测试需要覆盖 API 摘要字段、稳定 `sub_id` 的 manifest order 排序、旧序号兼容排序、前端分组折叠和选中课程可见性。
