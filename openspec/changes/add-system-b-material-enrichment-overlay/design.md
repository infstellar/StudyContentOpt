## Context

System A 负责生成稳定学习材料，`learning_material.json` 是这条链路的权威产物。它可以包含 System A 生成期自己的 `line_patches`，但不应被 System B 的画像、个性化增强或后续自动工具运行原地改写。

System B 已经有 `artifacts/system_b/` 文件存储，并通过课程注册表的 `system_b_path` 做课程级分片。当前分片主要承载问题、分析、会话和画像，尚未区分“个人全局 / 课程级 / 单节课材料级”三层。新的材料增强能力需要绑定到具体 `learning_material.json` 版本，因此应落在单节课材料级目录，而不是课程级画像目录。

现有 `MaterialLinePatchService` 已提供稳定的增量修改范式：源 section 不变，patch log 追加，读取时重建 projection。System B overlay 应复用这套 `LinePatchRecord` 语义，只改变存储归属：System A patches 保留在 `learning_material.json`，System B patches 保存在 `artifacts/system_b/<course_id>/<sub_id>/material_enrichment.json`。

本变更新增 LLM operation_name：

- `system_b_concept_image_enrichment_planner`：System B 按材料/period 规划自动解释图/概念图 overlay 增强。

该 operation 必须同步写入 `config/llm_route_chains.yaml` 与 `config/llm_route_chains.example.yaml`。图片生成 provider 继续使用现有 OpenAI-compatible 图片生成入口；第一版不新增独立图片 LLM route operation，除非实现时需要为自动解释图区分模型配置。

本变更不新增前端页面和用户操作流程。viewer 仍通过 patched Markdown 正文显示图片，因此浏览器验证范围是材料详情页、正文图片渲染、桌面/移动宽度、cite/提问/文本润色入口兼容。

System B enrichment 的第一版触发方是外部编排脚本 `run_course_in_tmux.sh`：tmux wrapper 先执行 `uv run study-content-opt run --course-id ... --lesson-id ...` 完成 System A 稳定产物生成，成功后默认执行独立的 System B enrichment CLI。System A graph 不导入、不调用、不等待 System B service。

## Goals / Non-Goals

**Goals:**

- 保持 `learning_material.json` 稳定并归属 System A，不由 System B 原地改写。
- 在 `artifacts/system_b/<course_id>/<sub_id>/material_enrichment.json` 保存材料级动态 overlay。
- overlay 只保存增量：line patches、tool runs、generated assets、diagnostics，不复制完整材料。
- viewer 读取时合并 System A stable patches 和 System B overlay patches，构造有效 projection。
- 建立 System B concept image enrichment planner，第一版只支持 `draw_concept_image` 非破坏性工具。
- 明确 PPT 插入仍属于 System A 生成期 planner，继续写入 System A stable `learning_material.json` 的 `line_patches`。
- 提供独立 System B enrichment CLI/service 入口，并由 `run_course_in_tmux.sh` 在 System A 成功后触发。
- 第一版 `run_course_in_tmux.sh` 默认触发 System B enrichment；若 System B enrichment 失败，wrapper 本次尝试失败。
- 自动解释图必须是 AI 新画的解释图/概念图，不是 PPT 截图复制或改写。
- 限制自动解释图数量：每个 period 建议 1-2 张，最多 3 张。
- 同一 action hash 已成功写入 overlay 时跳过，不重复生成图片或追加 patch。
- 自动概念图与手动 `drawing_explanation` 使用独立 artifact 目录。
- System B 手动 `drawing_explanation` API/DTO/cache/viewer 展示契约保持不变。

**Non-Goals:**

- 不在第一版开放文字替换、删除、重写等破坏性工具。
- 不新增富结构 reading block 或 Markdown AST 编辑器。
- 不让 System B 写回或覆盖 System A 的 `learning_material.json`。
- 不把课程级画像、问题历史全部下沉到单节课目录。
- 不让 System A graph 直接调用 System B，也不把 System B enrichment 作为 System A 节点。
- 不实现跨课程全局画像的完整迁移；只为目录层级预留根级位置。
- 不要求每个 period 都生成解释图，也不要求每页 PPT 都插入正文。

## Decisions

### 1. 使用三层 System B 存储结构

System B 存储应按语义分层：

```text
artifacts/system_b/
  个人总体个性化资料或未来跨课程资料

artifacts/system_b/<course_id>/
  课程级资料：profiles.json、questions.jsonl、analyses.jsonl、conversations.jsonl

artifacts/system_b/<course_id>/<sub_id>/
  材料级资料：material_enrichment.json、generated_images/
```

现有 `system_b_path` 可继续表示课程级路径，即 `<course_id>`。材料级路径必须复用 System A 已有的课程身份解析结果：`course_id/lesson_id` 先经过 manifest/registry 规范化得到 canonical lesson id、material_key 和 artifact_path，再由 stable material registration 派生或登记 `system_b_material_path = <course_id>/<sub_id>`。实现时不要在 System B 再写一套 course/lesson 解析逻辑，也不要把用户原始输入的 lesson order 当作目录名。

换句话说，System B material overlay 的身份来源是“已登记 material”，不是“调用方传来的两个字符串”。CLI 可以接收 `--course-id/--lesson-id`，但内部应复用 `resolve_course_identity_inputs()` 或 course registry 的等价能力，得到与 System A run 完全一致的 material_key 与 stable sub_id。

实现时需要避免把 `profile_scope_id -> system_b_path` 改成 lesson 路径，否则课程级画像会被拆散。

备选方案是把全部 System B 文件都放到 `<course_id>/<sub_id>`。该方案会让课程画像和跨课次历史难以聚合，因此不采用。

### 2. System B overlay JSON 只保存增量

`material_enrichment.json` 建议结构：

```json
{
  "schema_version": "system_b_material_enrichment_v1",
  "material_key": "...",
  "material_id": "...",
  "base_material_fingerprint": "...",
  "created_at": "...",
  "updated_at": "...",
  "line_patches": [],
  "tool_runs": [],
  "generated_assets": [],
  "validation_issues": []
}
```

`line_patches` 直接复用现有 `LinePatchRecord` JSON 结构。`tool_runs` 记录 planner 输入摘要、action、执行状态和 patch/asset 关联。`generated_assets` 记录自动解释图的 System B 文件路径、URL、模型、prompt hash。

备选方案是保存一份完整动态 `LearningMaterial`。它会复制 sections、fragments、periods 等稳定内容，造成 System A 与 System B 真相分叉，因此不采用。

### 3. 读取时拼接 stable material 和 overlay patches

系统应提供一个统一的 effective material/projection 入口，供 viewer、System B planner、测试和未来后台任务复用。viewer/BFF 的有效材料读取流程应为：

```text
base = load artifacts/<artifact_path>/learning_material.json
overlay = load artifacts/system_b/<course_id>/<sub_id>/material_enrichment.json if exists
effective = base.copy(line_patches = base.line_patches + overlay.line_patches)
projection = MaterialLinePatchService().rebuild_latest_projection(effective)
```

如果 overlay 不存在，应退化为只使用 base material。拼接顺序固定为 System A patches 在前，System B overlay patches 在后。System B 新增 patch 时也必须以这个 effective material 的 latest projection 为基线生成版本，而不是只基于 overlay 自身计算。

建议抽象为类似：

```python
load_effective_learning_material(material_key) -> EffectiveLearningMaterial
build_effective_material_projection(material_key) -> MaterialLineProjection
```

其中 `EffectiveLearningMaterial` 至少携带 base material、overlay、合并后的 material、base fingerprint、material-level System B path 和 diagnostics。所有需要“当前正文”的调用方都必须走该入口，避免 viewer 与 planner 各自拼接出不同结果。

备选方案是 viewer 分别应用两套 patch 服务。这样会让版本、冲突和 content_with_cite 处理分叉，因此不采用。

### 3.1 第一版 base fingerprint stale 时拒绝追加

第一版假设 System A stable material 生成后不会变化。overlay 必须记录 `base_material_fingerprint`；当当前 base fingerprint 与 overlay 不一致时，System B 不尝试自动迁移或重建 overlay，直接拒绝追加新 patches，并记录 stale diagnostics。

viewer 读取 stale overlay 时，第一版应忽略该 overlay 并回退到 stable `learning_material.json`，同时在后端 diagnostics/log 中记录 stale 原因。这样动态层失效不会污染阅读流，也不会阻断 stable material 展示。

### 3.2 patch/batch id 使用来源命名空间

System A 和 System B 都会产生 `LinePatchRecord`。为便于排查和避免拼接后的 id 碰撞，System B overlay 生成的 `batch_id` / `patch_id` 必须使用来源前缀，例如：

```text
sysb_concept_image_<material>_<period>_<sequence>
```

System A 既有 patch id 不需要在本变更中强制迁移，但新 System B patches 必须带 `sysb_` 或等价来源前缀。tool run 记录应保存关联 patch ids 和 generated asset ids。

### 3.3 overlay 写入必须原子化并检测并发冲突

System B overlay 是 JSON 文件，可能被 tmux wrapper 重试、CLI 或未来 webapp 触发同时写入。第一版必须至少做到：

- 读取 overlay 时记录当前文件状态，例如 mtime/size 或内容 hash。
- 基于当前 effective projection 构造 batch。
- 写回前重新检查 overlay 文件状态没有变化。
- 写入临时文件后使用原子 rename 替换目标文件。
- 若检测到 overlay 已被其他进程更新，拒绝本次写入并要求调用方重试。

这不是为了支持复杂多人协作，而是避免两个 enrichment 进程同时追加时互相覆盖 JSON。

### 4. PPT 插入和绘图增强使用两个 planner

PPT 插入仍属于 System A：它基于已分类 PPT、最终正文 line snapshot 和 System A artifact 生成流程，写入 stable `learning_material.json` 中的 System A `line_patches`。

绘图增强属于 System B：它在材料生成后读取 stable material 与当前 overlay，基于 effective projection 决定是否生成 AI 新画解释图/概念图，并把新增 patches 写入 System B overlay。

二者可以共享 `MaterialLinePatchService`、line snapshot/projection、asset URL builder 和本地路径泄漏校验，但不共享 planner，不互相接管。

备选方案是把 PPT 和绘图都放入一个 System B 工具 planner。该方案会混淆“教材生成期基础增强”和“生成后动态个性化增强”的生命周期，因此不采用。

### 5. System B 发起 concept image enrichment planner

planner 属于 System B service，而不是 System A assembly graph。它读取 stable material、当前 overlay、有效 projection、period 上下文和可选 learner profile，输出受限绘图计划。后端 executor 执行绘图工具并把新增 patches 追加写入 overlay JSON。

planner 看到的正文必须始终是“所有已存在 patches 叠加后的最终结果”：System A base patches、历史 System B overlay patches、以及当前调用前已经成功写入的所有增量都要先进入 effective projection。planner 不应基于原始 section content 做判断，否则会忽略已经插入的 PPT、解释图或未来其他增强内容。

第一版 planner 可见工具只有：

- `draw_concept_image`：围绕正文锚点生成 AI 新画解释图/概念图，落盘到材料级 System B 目录并插入 Markdown 图片。

该工具只允许 `insert_before` / `insert_after` 且 target 必须是单行。后续可以在同一框架内增加更多 System B 个性化工具，但 PPT 插入仍不迁入 System B。

### 6. `run_course_in_tmux.sh` 作为第一版外部触发器

第一版由 `run_course_in_tmux.sh` 生成的 tmux wrapper 负责编排，默认执行 System B enrichment：

```bash
uv run study-content-opt run --course-id "$course_id" --lesson-id "$lesson_id"
uv run study-content-opt enrich-material --course-id "$course_id" --lesson-id "$lesson_id"
```

第二步只有在第一步成功后执行。这样 System A 与 System B 仍保持代码与图执行解耦，脚本只是外部 orchestrator。当前 wrapper 的 retry 语义应覆盖整个 run+enrich 链路：若 System A 成功但 System B enrichment 失败，本次 wrapper 退出失败并按现有 retry 策略重跑整段流程；实现时必须通过 action hash / overlay tool run 复用避免重复生成。

CLI 命名可在实现时选定，但必须表达它是 System B enrichment，而不是 System A run 的隐式子阶段。建议命令为：

```bash
uv run study-content-opt enrich-material --course-id <course_id> --lesson-id <lesson_id>
```

备选方案是让 System A CLI `run` 在结束前直接调用 System B service。该方案会把两个系统重新耦合，且让 System A 产物生成的成功/失败边界变模糊，因此不采用。

### 7. viewer 拼接 System A PPT patches 与 System B overlay patches

现有 PPT 插入作为 System A line patches 保留在 `learning_material.json`。System B overlay 只追加其动态增强 patches。viewer/BFF 拼接顺序固定为：

```text
effective_patches = system_a_learning_material.line_patches + system_b_overlay.line_patches
```

因此 PPT 插入和概念图增强可以同时出现在有效正文中，但它们的写入归属不同。

### 8. 自动解释图 asset 属于材料级 System B 目录

`draw_concept_image` executor 不能让 planner 提供最终图片 URL、本地路径或 base64。executor 使用图片生成 provider 后，将图片写入：

```text
artifacts/system_b/<course_id>/<sub_id>/generated_images/
```

URL 由统一 asset URL builder 生成，overlay `generated_assets` 记录 artifact path、image URL、model、prompt hash 和关联 action。图片文件名应基于 material fingerprint、target、prompt、caption 和模型信息生成稳定 hash，避免重复生成。

同一 action hash 已经存在成功 tool run 或 generated asset 时，本次 enrichment 应跳过该 action，不重复调用图片模型，也不重复追加 line patch。

手动 `drawing_explanation` 继续使用现有 system_b 手动策略缓存和 typed payload；它可以共享底层 provider，但不共享 overlay action 记录作为 API 响应。手动图片与自动概念图必须写入不同 artifact 目录，避免清理或重跑自动 overlay 时影响用户手动生成结果。

### 8.1 自动绘图数量预算

第一版预算为：

- 每个 period 最少 0 张，建议 1-2 张，最多 3 张；planner prompt 应倾向 1 张以内，只有复杂 period 才允许第 2 张，极少数高复杂度 period 才允许第 3 张。

预算应同时在 prompt 和后处理里生效。若 planner 输出超过预算，executor 应按 planner 顺序或置信/理由排序截断，并把被截断 action 写入 diagnostics。

### 9. 绘图 action 必须严格校验

所有 draw action 都必须校验：

- `period_id` 必须等于当前 planner period。
- `section_id`、`start_line`、`end_line` 必须来自 effective latest projection。
- 第一版 `start_line == end_line`。
- `match_text` 必须逐字匹配目标行当前文本，或者由系统从 latest projection 回填真实文本。
- 工具名必须为 `draw_concept_image`。
- `draw_concept_image` 不得引用本地路径，不得要求复制/改写 PPT 截图，不得脱离当前学习内容。

对单个 action 的执行失败应记录 overlay validation issue。对同一 period 的 line patch batch，如果 patch 校验冲突，应整批拒绝，避免部分写入。

### 10. 浏览器验证范围

浏览器验证必须使用当前最新一次有效运行生成的 stable artifacts，并运行一次 System B enrichment 产生 overlay，不得直接复用旧 overlay。每次验证前运行：

```bash
./run_dev_stack_in_tmux.sh --no-attach
```

关键主流程：

- viewer 材料详情页读取 base + overlay 后显示 System A PPT 插入和 System B 自动解释图。
- 桌面和移动宽度下图片不横向溢出。
- cite hover、提问入口、文本润色入口继续可用。
- overlay 不存在时材料照常加载。
- 图片资源缺失、404 或自动绘图失败时页面不崩溃，并能从 diagnostics 定位原因。

## Risks / Trade-offs

- [Risk] overlay patch 版本与 base material 版本不一致。→ Mitigation: overlay 保存 `base_material_fingerprint`，写入新 patch 前必须以 base + overlay 的 effective projection 计算版本；base fingerprint 变化时拒绝或要求重建 overlay。
- [Risk] viewer 与 planner 使用不同拼接逻辑导致所见正文不一致。→ Mitigation: 提供统一 effective material/projection helper，所有调用方复用。
- [Risk] 两个 System B enrichment 进程同时写 overlay 导致 JSON 覆盖。→ Mitigation: 写入前后检查 overlay 状态，临时文件 + 原子 rename，冲突时拒绝并重试。
- [Risk] System A 与 System B patch id 难以区分。→ Mitigation: System B batch/patch id 使用 `sysb_` 来源前缀并在 tool run 中记录关联。
- [Risk] 课程级和材料级路径混淆。→ Mitigation: registry/storage 明确提供 course-level path resolver 与 material-level path resolver，画像类文件只写课程级，material enrichment 只写材料级。
- [Risk] System B 用原始 lesson_id 拼目录导致 overlay 写到错误课次。→ Mitigation: System B enrichment CLI 必须复用 System A 的 canonical lesson/material identity 解析，所有 overlay path 从 material_key/registration 派生。
- [Risk] viewer 拼接两套 patch 后性能下降。→ Mitigation: 只在 material 加载时合并 patch list 并复用现有 projection 服务；overlay 不存在时走原路径。
- [Risk] System A PPT patches 与 System B 概念图 patches 在阅读节奏上过密。→ Mitigation: System B planner 输入应读取 effective projection 和已有图片插入摘要，避免在已有 PPT 图片附近继续生成低价值解释图。
- [Risk] 自动绘图成本和耗时高。→ Mitigation: 使用稳定 hash 复用已生成图片，并允许配置缺失时跳过 draw action 但保留其他工具执行。
- [Risk] planner 输出过多概念图影响成本和阅读节奏。→ Mitigation: 每个 period 建议 1-2 张、最多 3 张，并由 executor 后处理强制截断。
- [Risk] `run_course_in_tmux.sh` 重试时重复触发 System B enrichment。→ Mitigation: enrichment 写入前校验 base fingerprint 和已有 overlay/tool hash，已完成的 draw action 可复用 generated asset 或跳过。
- [Risk] System B enrichment 失败导致 System A 成功产物被视为整体失败。→ Mitigation: 第一版按用户要求由 wrapper 顺序触发并纳入 retry；失败时 System A stable artifacts 仍保留，diagnostics 用于定位 System B 失败。
- [Risk] 与手动 `drawing_explanation` 混淆。→ Mitigation: specs 明确手动策略仍是 on-demand typed payload；自动解释图只写 overlay line patch 和 asset metadata。

## Migration Plan

1. 扩展 course registry / storage resolver，区分 System B course path 与 material path，并复用 System A 课程身份解析得到 canonical material identity。
2. 新增 System B material enrichment overlay 模型与存储读写接口。
3. 更新 viewer material service：读取 base material 后加载 overlay，合并 patches 并构造 effective projection。
4. 新增 `system_b_concept_image_enrichment_planner` 路由配置、prompt、schema、service 入口和 CLI 命令。
5. 更新 `run_course_in_tmux.sh` wrapper，在 System A CLI 成功后触发 System B enrichment CLI。
6. 实现 `draw_concept_image` executor，写入 overlay JSON 和材料级 generated images。
7. 增加测试覆盖 overlay 拼接、路径分层、base fingerprint stale、工具 action 校验、run script 触发和 viewer 输出。
8. 保持 System A PPT 插入 planner 作为正式独立能力；System B 概念图 overlay 只在 viewer 读取时叠加其后。

## Open Questions

当前没有阻塞 proposal 的开放问题。第一版按“System A PPT planner 保持独立 + System B 材料级概念图 overlay + base/overlay runtime 拼接”实施。
