## Why

`learning_material.json` 应保持为 System A 生成的稳定基线，不应被 System B 的个性化增强、自动插图或动态编辑原地改写。当前已有 `line_patches` 证明“稳定正文 + 增量 patch log + runtime projection”是可行范式，但这套增量记录需要扩展到 System B 自己的存储层。

本变更引入 System B material enrichment overlay：System B 在材料生成后读取稳定 `learning_material.json`，按课程/课次分层保存动态增量 JSON，并在 viewer 读取时把 System A patches 与 System B overlay patches 拼接成有效阅读流。PPT 插入仍属于 System A 的教材生成期 planner；System B 第一版 overlay 只负责 AI 新画解释图/概念图增强。

## What Changes

- 新增 System B 材料增强 overlay 文件，存放在 `artifacts/system_b/<course_id>/<sub_id>/material_enrichment.json`。
- 明确 System B 存储分层：
  - `artifacts/system_b/`：个人总体个性化资料或未来跨课程资料。
  - `artifacts/system_b/<course_id>/`：课程级画像、问题、会话、分析等资料。
  - `artifacts/system_b/<course_id>/<sub_id>/`：单节课/单材料级动态增量、工具运行记录和生成图片。
- overlay JSON 记录 System B 增量 `line_patches`、工具运行记录、生成图片 asset 元数据和 diagnostics，不复制完整 `LearningMaterial`。
- viewer/BFF 读取材料时保持 `learning_material.json` 不变，运行时合并 `base.line_patches + overlay.line_patches` 后重建 patched projection。
- 新增 System B 发起的 concept image enrichment planner，按 period 读取有效正文 projection、材料上下文和可选学习者画像，决定是否生成 AI 解释图/概念图。
- System B 第一版 planner 只支持 `draw_concept_image` 非破坏性工具，生成 AI 新画的解释图/概念图并插入为 Markdown 图片。
- 新增独立的 System B enrichment CLI/service 入口；System A graph 不调用 System B。
- 更新 `run_course_in_tmux.sh` 的 tmux wrapper，在 `study-content-opt run --course-id ... --lesson-id ...` 成功后，由脚本继续触发 System B concept image enrichment。
- 自动解释图文件落盘到 `artifacts/system_b/<course_id>/<sub_id>/generated_images/`，由 overlay JSON 记录 URL、路径、模型和 prompt hash。
- 现有手动 `drawing_explanation` 仍保持 viewer on-demand typed payload 契约；System B 自动解释图作为 overlay line patch 进入正文。
- System A 的 PPT 插入 planner 与 System B 的绘图 planner 保持独立；二者可共享 line patch/projection 底座，但不合并为同一个 planner。

## Capabilities

### New Capabilities

- `system-b-material-enrichment-overlay`: 定义 System B 材料级动态增量 overlay 的存储、拼接、概念图增强 planner 和 viewer projection 契约。

### Modified Capabilities

- `drawing-explanation-strategy`: 明确手动 `drawing_explanation` 与 System B 自动解释图增强共享底层图片 provider 但保持业务入口、缓存和响应 payload 分离。

## Impact

- 影响 System B storage：需要在课程级 path 与材料级 path 之间建立明确 resolver，并新增 material enrichment overlay 的读写接口。
- 影响 course registry：需要能解析 `artifacts/system_b/<course_id>` 和 `artifacts/system_b/<course_id>/<sub_id>` 两级路径；现有 `system_b_path` 可作为课程级路径，材料级路径需由 material registration 或 artifact path 派生/登记。
- 影响 viewer material service：读取 stable `learning_material.json` 后叠加 System B overlay patches，再构造 section content 和 content_with_cite。
- 影响 System B service：新增 concept image enrichment planner 和工具 executor，写入 System B overlay 而不是改写 System A artifacts。
- 影响 CLI / orchestration：需要新增 System B enrichment 命令，并让 `run_course_in_tmux.sh` 在 System A 成功后调用；System A graph 本身不依赖 System B。
- 影响 LLM 路由配置：新增 `system_b_concept_image_enrichment_planner` operation，需要同步写入 `config/llm_route_chains.yaml` 与 `config/llm_route_chains.example.yaml`。
- 影响图片生成：自动解释图复用现有图片 provider，但生成文件属于 System B 材料级目录。
- 影响现有 PPT 插入方向：明确 PPT 插入仍属于 System A，继续写入 System A `learning_material.json` 的 `line_patches`；System B overlay 在 viewer 读取时叠加其后。
