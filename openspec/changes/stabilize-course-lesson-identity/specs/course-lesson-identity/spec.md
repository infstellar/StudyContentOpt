## ADDED Requirements

### Requirement: 课程课次目录必须使用稳定 sub_id

系统 SHALL 使用后端课程资料 manifest 中的 `sub_id` 作为新下载课程资料的课次目录名，不得使用当前可导出集合中的排序序号作为新目录身份。

#### Scenario: 新下载资料写入 sub_id 目录
- **WHEN** 下载脚本处理 course_id 为 `71998`、sub_id 为 `524606` 的课次资料
- **THEN** 系统 MUST 将字幕和课件写入 `courses/71998/524606/`
- **THEN** 系统 MUST NOT 将该课次写入 `courses/71998/1/` 作为新身份目录

#### Scenario: 补齐中间课次不移动已有目录
- **WHEN** 第一次 manifest 只包含 sub_id `A` 和 `C`
- **AND** 第二次 manifest 补充了上课时间位于二者之间的 sub_id `B`
- **THEN** 系统 MUST 保留已有 `courses/<course_id>/A/` 和 `courses/<course_id>/C/` 目录名不变
- **THEN** 系统 MUST 只新增或更新 `courses/<course_id>/B/`

### Requirement: 课程排序必须与稳定身份分离

系统 SHALL 继续按实际上课时间计算课程顺序，但排序结果 MUST 只用于 manifest/index、批处理顺序和展示顺序，不得改变 `sub_id` 目录身份。

#### Scenario: 视频 ID 顺序与上课时间顺序不一致
- **WHEN** manifest 中 sub_id 较大的课次实际上课时间早于 sub_id 较小的课次
- **THEN** 系统 MUST 在本地课程 manifest/index 中按上课时间记录 `order`
- **THEN** 系统 MUST 保持两个课次目录名分别等于各自 sub_id

### Requirement: 本地课程 manifest 必须记录成功下载课次的稳定身份与当前顺序

系统 SHALL 在 `courses/<course_id>/.course_materials_manifest.json` 中记录成功下载课次的稳定身份、当前排序顺序和文件信息，用于后续下载、convenience 解析和调试；跳过的不完整课次 MUST NOT 写入本地 manifest。

#### Scenario: 写入本地 manifest
- **WHEN** 下载脚本成功处理课程资料 manifest
- **THEN** 系统 MUST 写入 `.course_materials_manifest.json`
- **THEN** 每个课次条目 MUST 包含 `order`、`sub_id`、`title`、`video_name` 和 `files`

#### Scenario: 跳过课次不写入本地 manifest
- **WHEN** manifest 中 sub_id `524634` 的 courseware 返回 404
- **THEN** 下载脚本 MUST 跳过该课次并输出跳过 summary
- **THEN** 本地 `.course_materials_manifest.json` MUST NOT 包含 sub_id `524634`

#### Scenario: manifest 当前顺序支持旧序号 convenience 解析
- **WHEN** 本地 manifest 记录 `order: 2` 对应 `sub_id: 524654`
- **AND** 用户通过旧序号 `lesson_id=2` 请求课程运行
- **THEN** 系统 MUST 能够按当前 manifest 将该旧序号解析到 `courses/<course_id>/524654/`
- **THEN** 系统 MUST NOT 承诺该旧序号在后续重新下载后仍指向同一 sub_id

### Requirement: CLI 必须优先解析稳定 sub_id 并支持旧序号 convenience 映射

系统 SHALL 将 `study-content-opt run --course-id --lesson-id` 的 `lesson_id` 优先解释为稳定 `sub_id`；当稳定目录或 registry 项不存在时，系统 MUST 尝试通过本地 manifest 的当前 `order -> sub_id` 映射支持旧序号 convenience 输入。

#### Scenario: lesson_id 是稳定 sub_id
- **WHEN** 用户运行 `study-content-opt run --course-id 71998 --lesson-id 524606`
- **THEN** 系统 MUST 使用 `courses/71998/524606/` 作为课程输入目录
- **THEN** 默认 material key MUST 为 `courses_71998_524606`

#### Scenario: lesson_id 是旧排序序号
- **WHEN** 用户运行 `study-content-opt run --course-id 71998 --lesson-id 1`
- **AND** 本地 manifest 将 `order: 1` 映射到 `sub_id: 524606`
- **THEN** 系统 MUST 使用 `courses/71998/524606/` 作为课程输入目录
- **THEN** 默认 material key MUST 为 `courses_71998_524606`
- **THEN** 系统 MUST treat 该映射为当前 manifest convenience，不得作为稳定身份承诺

#### Scenario: 旧数字目录仍可作为 legacy 输入
- **WHEN** 用户运行 `study-content-opt run --course-id 71998 --lesson-id 1`
- **AND** 本地 manifest 不存在或无法映射该序号
- **AND** `courses/71998/1/` 和 registry 中的 `courses_71998_1` 仍存在
- **THEN** 系统 MUST 允许继续读取旧目录作为 legacy 输入

### Requirement: 旧序号资料和 artifacts 必须保留兼容

系统 MUST NOT 在下载或解析稳定 `sub_id` 资料时自动删除旧 `courses/<course_id>/<1..n>/` 目录、旧 `courses_<course_id>_<序号>` registry 项或旧 artifact 目录。

#### Scenario: 下载新资料时保留旧序号目录
- **WHEN** `courses/71998/1/` 已存在
- **AND** 下载脚本写入 `courses/71998/524606/`
- **THEN** 系统 MUST NOT 自动删除 `courses/71998/1/`

#### Scenario: 新旧 registry 项并存
- **WHEN** registry 中同时存在 `courses_71998_1` 和 `courses_71998_524606`
- **THEN** 系统 MUST 能够分别解析两个 material key
- **THEN** 系统 MUST NOT 将旧 key 自动改写为新 key

### Requirement: 课程资料下载必须使用 manifest 逐文件下载

下载脚本 SHALL 使用后端课程资料 manifest 逐文件下载字幕和课件；当 manifest 不可用或请求失败时，系统 MUST 明确报错并停止，不得回退到整包 zip 下载。

#### Scenario: manifest 下载成功
- **WHEN** 后端返回课程资料 manifest
- **THEN** 下载脚本 MUST 按 `files[].download_url` 下载每个文件
- **THEN** 下载失败时 MUST 只重试失败文件

#### Scenario: manifest 不可用时失败
- **WHEN** manifest 请求失败或后端不支持 manifest 端点
- **THEN** 下载脚本 MUST 输出清楚的错误信息
- **THEN** 下载脚本 MUST NOT 调用整包 `/materials/download` 路径作为 fallback
