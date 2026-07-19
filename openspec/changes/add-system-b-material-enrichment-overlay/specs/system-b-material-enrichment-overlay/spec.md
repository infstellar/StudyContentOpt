## ADDED Requirements

### Requirement: System B material enrichment MUST be stored as a material-level overlay
系统 MUST 将材料级动态增强保存为 System B overlay 文件，而不是改写 System A 的 `learning_material.json`。overlay 文件 MUST 位于 `artifacts/system_b/<course_id>/<sub_id>/material_enrichment.json`。

#### Scenario: Enrichment writes to material-level System B path
- **WHEN** System B 为某个 material 生成增量 line patches
- **THEN** 系统 MUST 将增量写入该 material 对应的 `artifacts/system_b/<course_id>/<sub_id>/material_enrichment.json`
- **AND** 系统 MUST NOT 修改原始 `learning_material.json`

#### Scenario: Overlay is absent for a material
- **WHEN** 某个 material 尚无 System B overlay 文件
- **THEN** viewer MUST 只使用稳定 `learning_material.json`
- **AND** 材料读取 MUST 正常完成

### Requirement: System B storage MUST distinguish global, course, and material levels
系统 MUST 在 `artifacts/system_b` 下区分个人全局层、课程级层和材料级层。课程级画像、问题、分析和会话 MUST 保存在课程级目录；材料增强 overlay、工具运行记录和生成图片 MUST 保存在材料级目录。

#### Scenario: Course-level profile data is written to course directory
- **WHEN** System B 保存课程级画像、问题、分析或会话
- **THEN** 文件 MUST 写入 `artifacts/system_b/<course_id>/`
- **AND** 不得因为当前 material 不同而分散到多个 `<sub_id>` 目录

#### Scenario: Material-level enrichment data is written to lesson directory
- **WHEN** System B 保存某节课的 material enrichment
- **THEN** 文件 MUST 写入 `artifacts/system_b/<course_id>/<sub_id>/`
- **AND** 生成图片 MUST 写入同一材料级目录下的 `generated_images/`

### Requirement: Material-level System B path MUST reuse stable System A material identity
System B material-level overlay path MUST be derived from the same stable material identity used by System A. CLI 输入的 `course_id` 和 `lesson_id` MUST 先解析为 canonical lesson id、material_key 和 artifact_path，再定位 System B material-level path。

#### Scenario: Legacy lesson order maps to stable sub id
- **WHEN** 调用方使用旧课次 order 触发 System B enrichment
- **THEN** 系统 MUST 复用 System A 课程身份解析逻辑得到 stable sub id
- **AND** overlay MUST 写入 stable sub id 对应的 `artifacts/system_b/<course_id>/<sub_id>/`

#### Scenario: Material key determines overlay identity
- **WHEN** System B enrichment 已解析出 material_key
- **THEN** material-level overlay path MUST 从该 material 的 registry/identity 信息派生
- **AND** 系统 MUST NOT 仅根据原始 lesson_id 字符串拼接 overlay 目录

### Requirement: Overlay JSON MUST contain only dynamic increments and provenance
System B overlay JSON MUST 只保存动态增量和追踪信息。它 MUST NOT 复制完整 `LearningMaterial` 的 periods、sections、fragments 或 content core。

#### Scenario: Overlay contains patch and tool metadata
- **WHEN** System B 写入 material enrichment overlay
- **THEN** overlay MUST 包含 schema version、material identity、base material fingerprint、line patches、tool runs、generated assets 和 diagnostics

#### Scenario: Overlay avoids duplicating stable material content
- **WHEN** overlay 文件被持久化
- **THEN** overlay MUST NOT 包含完整 section 正文列表作为稳定事实副本
- **AND** System A 的 `learning_material.json` MUST 继续作为稳定材料基线

### Requirement: Viewer MUST compose stable material and System B overlay at read time
viewer/BFF MUST 在读取材料时合并 System A 稳定 patches 和 System B overlay patches，并使用合并后的 effective material 构造 patched projection。

#### Scenario: Viewer applies base and overlay patches
- **WHEN** `learning_material.json` 和 System B overlay 都存在 line patches
- **THEN** viewer MUST 按 `base.line_patches + overlay.line_patches` 的顺序重建 projection
- **AND** `ViewerSection.content` MUST 返回合并 patches 后的 Markdown content

#### Scenario: Overlay patch appears in viewer section
- **WHEN** System B overlay 中包含插入图片的 line patch
- **THEN** viewer MUST 在目标 section 附近显示该 Markdown 图片

#### Scenario: Base learning material remains stable
- **WHEN** viewer 应用 System B overlay patches
- **THEN** `learning_material.json` 文件内容 MUST 保持不变

### Requirement: Effective material projection MUST have a shared loader
系统 MUST 提供统一的 effective material/projection 读取入口，用于拼接 stable `learning_material.json` 和 System B overlay。viewer、System B planner 和测试 MUST 复用该入口，而不是各自手写拼接逻辑。

#### Scenario: Viewer and planner use same effective projection
- **WHEN** viewer 展示材料且 System B planner 准备生成增强计划
- **THEN** 二者 MUST 使用同一套 effective projection 构造逻辑
- **AND** planner 看到的正文 MUST 与 viewer 当前可见正文一致

#### Scenario: Agent sees all existing patches
- **WHEN** System B planner 构造 period 输入
- **THEN** 输入 MUST 来自 System A base patches 与已有 System B overlay patches 全部叠加后的 latest projection
- **AND** planner MUST 能看到已有 PPT、已有概念图和其他已成功写入的 patch 内容

### Requirement: Overlay writes MUST validate base material fingerprint
System B overlay MUST 记录生成时对应的 base material fingerprint。写入新的 overlay patches 前，系统 MUST 校验当前 `learning_material.json` fingerprint 与 overlay 记录一致。

#### Scenario: Base fingerprint matches
- **WHEN** 当前 base material fingerprint 与 overlay 的 `base_material_fingerprint` 一致
- **THEN** 系统 MAY 基于 effective projection 追加新的 overlay patches

#### Scenario: Base fingerprint is stale
- **WHEN** 当前 base material fingerprint 与 overlay 的 `base_material_fingerprint` 不一致
- **THEN** 系统 MUST 拒绝追加新的 overlay patches
- **AND** 系统 MUST 记录可诊断 stale overlay 错误

#### Scenario: First version rejects stale overlay append
- **WHEN** overlay stale 且调用方请求运行 System B enrichment
- **THEN** 系统 MUST NOT 自动迁移或重建 overlay
- **AND** 系统 MUST 返回失败或可诊断跳过状态

#### Scenario: Viewer ignores stale overlay
- **WHEN** viewer 读取 material 时发现 overlay 的 `base_material_fingerprint` 与当前 base 不一致
- **THEN** viewer MUST NOT 应用该 stale overlay 的 line patches
- **AND** viewer MUST 回退到 stable `learning_material.json` 或其他有效 overlay-free projection
- **AND** 系统 MUST 记录可诊断 stale overlay 信息

### Requirement: System B overlay patches MUST use a source namespace
System B overlay 生成的 patch batch id 和 patch id MUST 使用来源命名空间，避免与 System A patches 混淆或碰撞。

#### Scenario: System B patch ids carry sysb prefix
- **WHEN** System B executor 生成 overlay line patch
- **THEN** `batch_id` 或 `patch_id` MUST 包含 `sysb` 来源前缀或等价命名空间
- **AND** tool run MUST 记录关联的 patch ids

### Requirement: Overlay writes MUST be atomic and conflict-aware
System B overlay JSON 写入 MUST 使用原子写入，并在写入前检测并发修改。若读取 overlay 后另一个进程已更新同一文件，本次写入 MUST 拒绝或要求重试。

#### Scenario: Overlay write succeeds without concurrent modification
- **WHEN** overlay 在读取和写回之间未发生变化
- **THEN** 系统 MUST 通过临时文件和原子 rename 写入更新后的 overlay JSON

#### Scenario: Concurrent overlay update is detected
- **WHEN** overlay 在本次读取后被其他进程更新
- **THEN** 系统 MUST 拒绝覆盖该文件
- **AND** 系统 MUST 返回可诊断并发冲突错误

### Requirement: System B concept image planner MUST produce restricted non-destructive draw plans
System B MUST 提供 concept image enrichment planner。planner MUST 基于 effective projection 输出受限绘图计划，第一版工具白名单 MUST 只包含 `draw_concept_image`，且该工具 MUST 只支持 `insert_before` 和 `insert_after`。

#### Scenario: Valid draw action is executed into overlay patch
- **WHEN** planner 输出合法 `draw_concept_image`、合法插入方向和真实单行 target
- **THEN** System B executor MUST 将该 action 转换为 `LinePatchRequest`
- **AND** 成功应用后的 `LinePatchRecord` MUST 追加到 material overlay

#### Scenario: Unknown tool action is rejected
- **WHEN** planner 输出非白名单工具名
- **THEN** 系统 MUST 拒绝该 action
- **AND** 系统 MUST 在 overlay diagnostics 或 tool run 中记录原因

#### Scenario: Destructive operation is rejected
- **WHEN** planner 输出替换、删除或跨行修改动作
- **THEN** 系统 MUST 拒绝该 action
- **AND** 不得生成对应 overlay patch

### Requirement: Automatic concept image enrichment MUST enforce image budgets
System B 自动概念图增强 MUST 限制生成数量。第一版每个 period SHOULD 生成 1-2 张自动概念图，并且 MUST NOT 超过 3 张自动概念图。

#### Scenario: Period budget is enforced
- **WHEN** planner 为同一个 period 输出超过 3 个有效 `draw_concept_image` actions
- **THEN** executor MUST 只保留不超过 3 个 action
- **AND** 被截断的 action MUST 记录 diagnostics

### Requirement: Concept image actions MUST be idempotent by action hash
System B 自动概念图增强 MUST 使用稳定 action hash 避免重复生成。若同一 base fingerprint、target、prompt、caption 和模型信息对应的 action hash 已成功执行，系统 MUST 跳过重复 action。

#### Scenario: Existing action hash is skipped
- **WHEN** overlay 中已存在同一 action hash 的成功 tool run 或 generated asset
- **THEN** 系统 MUST NOT 再次调用图片生成 provider
- **AND** 系统 MUST NOT 追加重复 line patch

#### Scenario: New action hash can generate image
- **WHEN** action hash 不存在成功记录且预算允许
- **THEN** 系统 MAY 调用图片生成 provider 并追加新的 overlay patch

### Requirement: System B enrichment MUST be triggered by an external orchestrator
System B material enrichment MUST NOT be triggered from the System A graph. 第一版 MUST 提供独立 CLI/service 入口，并由 `run_course_in_tmux.sh` 在 System A CLI 成功后触发。

#### Scenario: System A run does not call System B directly
- **WHEN** `study-content-opt run` 执行 System A graph
- **THEN** System A graph MUST NOT import or invoke System B enrichment service
- **AND** System A 成功只表示 stable `learning_material.json` 已生成

#### Scenario: Tmux launcher triggers enrichment after System A success
- **WHEN** `run_course_in_tmux.sh` 生成的 wrapper 执行课程任务
- **THEN** wrapper MUST 先执行 `study-content-opt run --course-id ... --lesson-id ...`
- **AND** 只有该命令成功后，wrapper MUST 执行独立的 System B enrichment CLI

#### Scenario: System A failure skips System B enrichment
- **WHEN** `study-content-opt run` 返回失败
- **THEN** wrapper MUST NOT 触发 System B enrichment
- **AND** 现有 tmux retry 机制 MAY 重试整段课程任务

#### Scenario: System B enrichment failure is visible to wrapper
- **WHEN** System A 成功但 System B enrichment CLI 失败
- **THEN** wrapper MUST 以失败状态结束本次尝试
- **AND** 现有 tmux retry 和通知机制 MUST 能感知该失败

#### Scenario: Tmux launcher triggers enrichment by default
- **WHEN** `run_course_in_tmux.sh` 启动课程任务且未显式关闭 enrichment
- **THEN** wrapper MUST 在 System A 成功后默认触发 System B enrichment CLI

### Requirement: Tool actions MUST be anchored to effective latest projection
系统 MUST 校验每个绘图 action 的 period、section、line range 和 match text。第一版每个 action MUST 只锚定单行，且 target MUST 来自 base + overlay 的 effective latest projection。

#### Scenario: Action references an effective projection line
- **WHEN** action 的 `period_id`、`section_id`、`start_line`、`end_line` 和 `match_text` 匹配 effective latest projection
- **THEN** 系统允许 executor 继续处理该 action

#### Scenario: Action references another period
- **WHEN** action 的 `period_id` 不等于当前 planner period
- **THEN** 系统 MUST 拒绝该 action
- **AND** 不得调用任何工具 provider

#### Scenario: Match text drifts from latest line content
- **WHEN** action 的 `match_text` 与目标行当前文本不一致
- **THEN** 系统 MUST 使用 effective latest projection 拒绝或回填真实 match text
- **AND** 不得让模型摘抄漂移导致错误 patch 静默写入

### Requirement: Draw concept image tool MUST store generated images in material-level System B assets
`draw_concept_image` 工具 MUST 生成 AI 新画的解释图/概念图。executor MUST 将图片文件写入 `artifacts/system_b/<course_id>/<sub_id>/generated_images/`，并将 Markdown 图片插入记录保存为 overlay patch。

#### Scenario: Draw action generates an explanatory image
- **WHEN** planner 输出合法 `draw_concept_image` action
- **THEN** executor MUST 基于 action 的绘图上下文和 prompt 调用图片生成 provider
- **AND** 生成图片 MUST 落盘到材料级 System B `generated_images/` 目录
- **AND** executor MUST 将图片 URL 组装为 Markdown 图片 overlay patch

#### Scenario: Draw action must not provide final image URL
- **WHEN** planner 输出 `draw_concept_image` action
- **THEN** action MUST NOT 被允许携带最终图片 URL、本地路径或 base64 图片数据
- **AND** 图片 URL MUST 由 executor 在图片落盘后生成

#### Scenario: Draw action is skipped when image generation is unavailable
- **WHEN** 图片生成配置缺失或 provider 返回稳定不可用错误
- **THEN** 系统 MUST 跳过该 draw action
- **AND** 系统 MUST 记录 diagnostics
- **AND** 其他可执行工具 action MAY 继续处理

### Requirement: Automatic concept image assets MUST be separated from manual drawing explanation assets
System B 自动概念图增强生成的图片 MUST 与手动 `drawing_explanation` 生成的图片使用不同 artifact 路径。自动概念图 MUST 位于材料级 overlay assets 目录下。

#### Scenario: Automatic concept image uses enrichment asset directory
- **WHEN** `draw_concept_image` executor 成功生成图片
- **THEN** 图片 MUST 写入 `artifacts/system_b/<course_id>/<sub_id>/generated_images/`
- **AND** overlay generated asset metadata MUST 指向该路径

#### Scenario: Manual drawing explanation path remains separate
- **WHEN** 用户手动触发 `drawing_explanation`
- **THEN** 手动图片 MUST NOT 写入材料级自动概念图 `generated_images/` 目录
- **AND** 自动 overlay 清理或重跑 MUST NOT 删除手动绘图结果

### Requirement: Planner and executor MUST avoid local path leakage
系统 MUST 防止 planner 或 executor 将本地绝对路径写入 Markdown、图片 URL 或 overlay patch payload。所有正文图片 MUST 使用 viewer 可访问的资源 URL。

#### Scenario: Tool output contains local path
- **WHEN** 工具输出或 planner 参数包含 `/home/`、`/tmp/`、Windows 盘符或其他本地绝对路径形式
- **THEN** 系统 MUST 拒绝相关 action 或 payload
- **AND** 不得将该路径持久化到 overlay JSON

#### Scenario: Asset URL is generated for persisted System B image
- **WHEN** 自动解释图需要写入正文
- **THEN** 系统 MUST 使用 `/api/assets` 相对 URL 或公开资源前缀生成可访问 URL

### Requirement: PPT insertion MUST remain a System A patch source
PPT 正文插入 MUST 保持为 System A 生成期能力。viewer MUST 将 System A `learning_material.json` 中已有的 PPT line patches 作为稳定基线的一部分，再叠加 System B overlay patches。

#### Scenario: Viewer composes System A PPT patches before System B overlay
- **WHEN** base `learning_material.json` 包含 PPT line patches 且 System B overlay 包含概念图 line patches
- **THEN** viewer MUST 先应用 base line patches
- **AND** viewer MUST 再应用 System B overlay line patches

#### Scenario: System B concept image planner does not emit PPT tool actions
- **WHEN** System B concept image planner 生成计划
- **THEN** 计划中 MUST NOT 包含 `insert_ppt_slide` action
- **AND** PPT 插入仍由 System A PPT 插入 planner 负责
