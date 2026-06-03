## Context

当前课程资料目录和课程运行入口把 `lesson_id` 视为时间排序后的序号。下载脚本会把后端 zip 顶层 `sub_id` 目录重新整理成 `1..n`，CLI 再用 `course_id + lesson_id` 构造 `courses_<course_id>_<lesson_id>` material key 和默认 artifact 路径。

这个模型在课程资料完整且一次性导出时可用，但在“部分视频暂未解析、之后补齐”的情况下会导致身份漂移。后端 manifest 已经可以按 `sub_id` 暴露逐文件下载入口，项目侧应把 `sub_id` 作为课次稳定身份，同时把旧数字序号降级为当前本地 manifest 的 convenience 入口，避免误把排序号继续当作稳定身份。

本变更不涉及前端交互或 LLM 调用入口，不新增或重命名 operation_name，也不需要更新 `config/llm_route_chains.yaml` 或 `config/llm_route_chains.example.yaml`。

## Goals / Non-Goals

**Goals:**

- 新下载的课程资料目录使用后端 `sub_id` 作为稳定目录名。
- 保留按上课时间排序的能力，用于 manifest/index 和批处理顺序。
- 提供旧序号到新 `sub_id` 的 convenience 解析；该映射只基于当前成功下载课次集合，不承诺跨下载稳定。
- 避免下载脚本自动删除旧 `1..n` 目录和旧 artifacts。
- 明确新 material key 与默认 artifact 路径使用 `sub_id`。

**Non-Goals:**

- 不自动迁移旧 artifacts、System B 会话、画像或缓存。
- 不强制删除旧 `courses/<course_id>/<1..n>/` 目录。
- 不改变学习材料 JSON schema、viewer DTO 或 System A 内容生成流程。
- 不要求后端 manifest 在本次变更中返回不可导出的未解析视频；本项目侧先消费已有可导出 manifest。

## Decisions

### 1. 使用纯 `sub_id` 作为课程目录身份

新目录使用 `courses/<course_id>/<sub_id>/`，例如 `courses/71998/524606/`。这样目录名不随排序变化，也能继续满足现有 `lesson_id` 纯数字校验。

备选方案是使用 `001_524606` 或 `2026-03-16_524606`。这类目录携带排序信息，但排序或标题修正时仍可能变化，也会破坏当前 `lesson_id` 数字约束，因此不采用。

### 2. 排序结果写入 manifest/index，不写入路径

脚本应生成或更新 `courses/<course_id>/.course_materials_manifest.json`，记录每个成功下载课次的 `order`、`sub_id`、标题、视频名和文件信息。排序仍来自字幕标题中的上课日期和节次；当标题缺失时继续使用稳定兜底排序键。跳过的不完整课次视为不存在，不写入本地 manifest；如果后续补齐并成功下载，成功下载集合会重新排序，旧 `order` 映射可能变化。

备选方案是完全取消排序，只按后端顺序处理。这样不会漂移，但会丢失当前项目已经修复过的“视频 ID 与实际上课顺序不一致”问题，因此不采用。

### 3. CLI 先按稳定目录解析，再按当前 manifest convenience 映射旧序号

`resolve_course_identity_inputs()` 应优先把 `lesson_id` 当作 `sub_id` 查找目录和 registry。如果未找到，再读取 `.course_materials_manifest.json`，把当前成功下载集合中的 `order` 映射到 `sub_id` 后解析稳定目录。

如果旧序号目录本身仍存在且 registry 中仍有旧 key，也可以继续作为 legacy 目录读取，但新运行默认 material key 应优先指向稳定 `sub_id` 身份，避免继续写入漂移身份。由于 `order` 只对当前成功下载集合有效，用户和脚本都不应把旧序号当作稳定入口。

### 4. 保留旧 registry 和 artifacts，只新增稳定身份

旧 `courses_<course_id>_<序号>` registry 项继续可读。新下载或新运行应使用 `courses_<course_id>_<sub_id>`。下载脚本过去不维护 `courses/course_registry.json`，本次也不改变该职责边界；新 registry 条目仍由现有流程或人工维护。

viewer 展示策略不在本次变更中调整。它继续按已登记 registry 项和已存在的 `learning_material.json` 列表展示材料；由于我们不会重新生成旧序号材料，也不自动迁移旧 artifacts，因此不需要额外隐藏 legacy registry 项。

备选方案是自动把旧 artifact 移动到新 key。由于旧序号到 `sub_id` 的历史映射可能不可靠，自动迁移容易把已有产物错绑到错误课次，因此不采用。

### 5. 下载脚本只采用 manifest 逐文件下载，不再回退旧整包路径

当前脚本调用 `GET /api/v1/courses/<course_id>/materials/download` 下载整包 zip，再解压重排目录。本次应把该路径替换为新的 manifest API 流程：

1. 调用 `GET /api/v1/courses/<course_id>/materials/manifest` 获取 JSON manifest。
2. 校验 manifest 中每个可导出课次都有稳定 `sub_id`，并包含待下载文件列表 `files[]`。
3. 对每个课次按 `files[].download_url` 逐文件下载到 `courses/<course_id>/<sub_id>/`，失败时只重试失败文件。
4. `download_url` 若是相对路径，则按 `API_BASE` 解析；若是绝对 URL，则直接请求。
5. 字幕文件落盘为 `subtitle_ragflow.txt`；如果后端文件名仍是 `subtitle_ragflow.md`，脚本下载后负责统一改名。
6. 课件文件名优先使用 manifest 中的文件名；缺失时再从单文件响应的 `Content-Disposition` 推断。
7. 字幕优先使用 manifest 的 `sha256` 校验；课件优先使用单文件响应头 `X-Checksum-SHA256` 校验。

若 manifest 不可用、返回失败、不是合法 JSON，或缺少必要字段，脚本应明确报错并提示检查后端 manifest 接口，不再回退到旧 zip 下载路径。单个课次的文件下载失败、404 或缺课件时，脚本应跳过该课次并在终端输出 summary；跳过课次不写入本地 manifest，也不创建不完整 `sub_id` 目录。由于不再产出整包 zip，旧 `-o/--output` zip 输出参数应移除或改为报错提示。

继续保留旧整包下载路径会让旧导出方式和新稳定身份并行存在，增加迁移复杂度，也会削弱逐文件下载失败隔离的目标，因此本次不再支持整包 zip 回退。

### 6. 下载脚本不自动写 course registry

本变更只定义新身份规则：新 material key 采用 `courses_<course_id>_<sub_id>`。`courses/course_registry.json` 的新增和排序仍由现有维护流程或人工编辑完成。

下载脚本或 helper 不会根据 `.course_materials_manifest.json` 自动往 `courses/course_registry.json` 写入新材料项。这类自动写入会牵涉课程分类、artifact_path、system_b_path 和去重校验，容易把下载行为和 registry 管理绑得过紧，因此不纳入本次变更。

## Risks / Trade-offs

- [旧命令歧义] `--lesson-id 1` 既可能是旧序号，也可能是某个真实 sub_id。→ 先优先真实目录/registry，再通过当前 manifest 映射旧序号，并在提示中说明旧序号不承诺稳定。
- [旧 artifacts 与新 artifacts 并存] 若人工同时登记并生成同一课次的新旧 material，viewer 会按现有规则展示两项。→ 本次不新增隐藏逻辑；日常流程不重新生成旧序号材料即可避免重复。
- [旧序号会随成功下载集合变化] 跳过课次后补齐会导致后续 `order` 重排。→ 明确 `sub_id` 才是稳定身份，`order` 只是当前成功下载集合的 convenience 序号。
- [下载脚本清理误删] `sub_id` 也是数字，旧的“删除所有数字目录”会误删稳定目录。→ 清理逻辑必须改为精确更新目标 sub_id，禁止泛删数字目录。
- [registry 需要人工维护] 下载完成后 registry 不会自动出现新 material key。→ 在实现说明中明确 registry 仍需现有流程或人工维护。

## Migration Plan

1. 更新下载脚本，支持 manifest 逐文件下载、`sub_id` 目录写入和 `.course_materials_manifest.json` 落盘。
2. 移除旧 zip 下载回退路径，manifest 失败时明确报错。
3. 更新 CLI 课程身份解析，支持 `sub_id` 优先和当前 manifest 旧序号 convenience 映射。
4. 明确 registry 仍由现有流程或人工维护；下载脚本不新增、不隐藏、不删除 registry 项。
5. 更新测试，覆盖跳过不完整课次不写 manifest、后补课次重排成功集合但不移动已有 `sub_id` 目录、旧序号 convenience 解析和新 material key 默认路径。
6. 回滚时可继续使用旧数字目录和旧 registry 项；新 `sub_id` 目录不会破坏旧产物。

## Open Questions

无。
