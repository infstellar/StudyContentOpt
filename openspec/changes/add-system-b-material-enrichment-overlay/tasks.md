## 1. 路由、注册表与存储分层

- [x] 1.1 检查并更新 `config/llm_route_chains.yaml` 与 `config/llm_route_chains.example.yaml`，新增 `system_b_concept_image_enrichment_planner` 路由；记录 `ppt_line_insertion` 继续归属 System A
- [x] 1.2 扩展课程注册表或派生规则，区分 System B course-level path 与 material-level path
- [x] 1.3 复用 System A 现有课程身份解析逻辑，确保 `course_id/lesson_id` 先规范为 canonical lesson id、material_key 和 artifact_path
- [x] 1.4 新增 resolver：按 `profile_scope_id` 解析 `artifacts/system_b/<course_id>/`，按稳定 `material_key` 解析 `artifacts/system_b/<course_id>/<sub_id>/`
- [x] 1.5 更新 System B storage，使画像、问题、分析、会话继续写入课程级目录
- [x] 1.6 新增 material enrichment overlay 存储接口，读写 `material_enrichment.json` 到材料级目录
- [x] 1.7 为材料级 generated images 目录提供路径解析和安全相对路径校验
- [x] 1.8 添加防回归约束：System B 不得使用原始 lesson order 直接拼接 material-level overlay 目录

## 2. Overlay 模型与拼接

- [x] 2.1 定义 `SystemBMaterialEnrichmentOverlay` 模型，包含 schema_version、material identity、base_material_fingerprint、line_patches、tool_runs、generated_assets、validation_issues
- [x] 2.2 定义 tool run 和 generated asset 模型，记录 planner operation、period、actions、patch ids、asset ids、状态、错误信息和 prompt hash
- [x] 2.3 实现读取 stable material + overlay 并构造 effective material 的辅助函数
- [x] 2.4 将 effective material/projection 辅助函数作为统一入口，供 viewer、System B planner 和测试复用，避免各自手写 `base + overlay`
- [x] 2.5 写入 overlay patch 前校验 base material fingerprint，stale 时拒绝追加并记录 diagnostics；第一版不自动迁移 overlay
- [x] 2.6 为 System B overlay batch_id / patch_id 增加 `sysb` 来源命名空间，并在 tool run 中记录关联 patch ids
- [x] 2.7 实现 overlay JSON 原子写入：临时文件写入、fsync/rename 或等价安全替换
- [x] 2.8 实现 overlay 并发冲突检测：读取后写回前检查文件状态或内容 hash，冲突时拒绝覆盖
- [x] 2.9 确保 overlay JSON 不复制完整 periods、sections、fragments 或 content core
- [x] 2.10 确保 overlay 不存在时读取逻辑回退到稳定 `learning_material.json`

## 3. Viewer/BFF 叠加投影

- [x] 3.1 更新 viewer material service，在加载 `learning_material.json` 后按 material_key 读取 System B overlay
- [x] 3.2 将 `base.line_patches + overlay.line_patches` 拼接后交给 `MaterialLinePatchService` 重建 projection
- [x] 3.3 更新 `content_with_cite` patch 投影逻辑，使其使用合并后的 patches
- [x] 3.4 保持没有 overlay 的历史材料行为不变
- [x] 3.5 viewer 发现 stale overlay 时忽略 overlay patches，回退到 stable material projection，并记录 diagnostics/log
- [x] 3.6 确认 `learning_material.json` 文件在 viewer 读取和 System B enrichment 后不会被改写

## 4. Concept Image Planner Schema、Prompt 与上下文

- [x] 4.1 定义 System B concept image enrichment planner 上下文模型，包含 material_key、base fingerprint、period 元信息、effective line snapshot、可选 learner profile 摘要、已有图片插入摘要和已有 overlay 摘要
- [x] 4.2 定义 `SystemBConceptImageEnrichmentPlan` structured output schema，覆盖 action 顺序、工具名、插入方向、target、match_text、reason 和绘图参数
- [x] 4.3 定义 `draw_concept_image` 工具参数 schema，校验 drawing prompt、caption、learning purpose、上下文摘要，并禁止最终 URL、本地路径和 base64 字段
- [x] 4.4 新增 `system_b_concept_image_enrichment_planner` prompt，说明 planner 只输出绘图计划，不直接改写正文或编造图片 URL
- [x] 4.5 在 prompt 中描述自动解释图的使用条件、稀缺性、跳过规则和避免在已有 PPT/图片附近重复插图的规则
- [x] 4.6 在 prompt 中约束自动解释图只生成 AI 新画的解释图/概念图，不复制或改写 PPT 截图
- [x] 4.7 在 prompt 中明确 PPT 插入由 System A planner 负责，System B planner 不输出 `insert_ppt_slide`
- [x] 4.8 确认 planner 输入来自 unified effective projection，包含所有已存在 System A patches 和 System B overlay patches 的叠加结果
- [x] 4.9 在 prompt 和后处理中加入预算约束：每个 period 建议 1-2 张、最多 3 张自动概念图

## 5. System B CLI、工具执行器与 Overlay 写入

- [x] 5.1 新增 System B concept image enrichment service 入口，按 material_key 或 course_id/lesson_id 和可选 period 范围发起 planner；course_id/lesson_id 路径必须复用 canonical identity 解析
- [x] 5.2 新增独立 CLI 命令，建议为 `study-content-opt enrich-material --course-id <course_id> --lesson-id <lesson_id>`，该命令只调用 System B enrichment
- [x] 5.3 确认 `study-content-opt run` 和 System A graph 不导入、不调用 System B enrichment service
- [x] 5.4 新增 draw executor，执行 `draw_concept_image` action，并统一返回 `LinePatchRequest`、generated asset 或 diagnostics
- [x] 5.5 实现 action target 校验，确保 period/section/单行范围来自 effective latest projection
- [x] 5.6 实现 match_text 校验或 latest projection 回填，避免模型摘抄漂移导致错误 patch
- [x] 5.7 抽象图片生成 provider 的通用入口，使自动解释图可复用现有 OpenAI-compatible 图片生成能力，同时不破坏手动 `drawing_explanation`
- [x] 5.8 实现 `draw_concept_image` executor，生成图片、落盘到 `artifacts/system_b/<course_id>/<sub_id>/generated_images/`、构造 asset URL 和 Markdown 图片 payload
- [x] 5.9 为自动解释图实现稳定文件名或缓存 key，基于 base fingerprint、target、prompt、caption 和模型信息避免重复生成
- [x] 5.10 实现 action hash 幂等：同一 action hash 已成功时跳过，不重复调用图片 provider，不重复追加 patch
- [x] 5.11 确认自动概念图 generated assets 与手动 `drawing_explanation` artifact/cache 路径分离
- [x] 5.12 使用 `MaterialLinePatchService` 基于 effective material 构造 patch batch，并只把新增 `LinePatchRecord` 追加写回 overlay
- [x] 5.13 处理图片生成配置缺失、provider 不支持、瞬时失败和 payload 格式错误，确保可诊断并写入 diagnostics

## 6. run_course_in_tmux 触发编排

- [x] 6.1 更新 `run_course_in_tmux.sh` 生成的 wrapper，使其先运行 `uv run study-content-opt run --course-id ... --lesson-id ...`
- [x] 6.2 在 System A CLI 成功后，wrapper 默认继续运行 `uv run study-content-opt enrich-material --course-id ... --lesson-id ...`
- [x] 6.3 确认 System A 失败时 wrapper 不触发 System B enrichment
- [x] 6.4 确认 System B enrichment 失败时 wrapper 返回失败状态，使现有 tmux retry/SMTP 通知机制可感知
- [x] 6.5 确认 retry 重跑时 System B enrichment 可通过 overlay/tool hash 避免重复生成已完成图片
- [x] 6.6 更新 `run_course_in_tmux.sh` usage/help 文案，说明脚本默认执行 System A + System B enrichment 的外部编排

## 7. PPT 插入独立性与拼接策略

- [x] 7.1 确认现有 System A PPT 插入节点和 `ppt_line_insertion` 路由继续归属 System A，不迁移到 System B overlay
- [x] 7.2 确认 `learning_material.json` 中已有 base PPT patches 时，viewer 会先应用 base patches 再应用 System B overlay patches
- [x] 7.3 在 System B planner 输入中提供已有图片/PPT patch 摘要，降低在已有 PPT 附近重复生成概念图的风险
- [x] 7.4 添加防回归说明或测试，确保 System B planner 不接受/不输出 `insert_ppt_slide`

## 8. 测试

- [x] 8.1 添加 course registry/storage 测试，覆盖 course-level path 与 material-level path 解析
- [x] 8.2 添加 overlay 模型与存储测试，覆盖创建、读取、追加 patch、generated assets、diagnostics 和 schema version
- [x] 8.3 添加 stale base fingerprint 测试，确认 base 变化时拒绝追加 overlay patch
- [x] 8.4 添加 stale overlay viewer 测试，确认 viewer 忽略 stale overlay 并回退到 stable projection
- [x] 8.5 添加 effective material 拼接测试，确认 `base.line_patches + overlay.line_patches` 顺序正确，viewer 和 planner 复用同一 loader
- [x] 8.6 添加 viewer service 测试，确认 overlay patch 会出现在 `ViewerSection.content` 和 `content_with_cite`
- [x] 8.7 添加 planner schema 测试，覆盖合法 draw action、未知工具、`insert_ppt_slide` 拒绝、破坏性 op、跨 period target、非法 line range 和本地路径泄漏
- [x] 8.8 添加预算测试，确认每个 period 最多 3 张，超出 action 被截断并记录 diagnostics
- [x] 8.9 添加 action hash 幂等测试，确认重复 action hash 不重复调用图片 provider、不重复追加 patch
- [x] 8.10 添加 `draw_concept_image` executor 测试，使用 fake provider 验证图片落盘到材料级 System B 目录、asset URL、Markdown payload 和缓存复用
- [x] 8.11 添加自动/手动绘图路径隔离测试，确认自动概念图不写入手动 `drawing_explanation` artifact/cache 路径
- [x] 8.12 添加 overlay batch 应用测试，覆盖同一 period 多 draw action 顺序、冲突整批拒绝和 diagnostics
- [x] 8.13 添加 overlay id 命名空间测试，确认 System B patch/batch id 带 `sysb` 来源前缀
- [x] 8.14 添加 overlay 原子写入和并发冲突测试，确认并发更新时不会覆盖他人写入
- [x] 8.15 添加 viewer 拼接测试，确认 System A PPT patches 与 System B concept image patches 同时显示且顺序稳定
- [x] 8.16 添加 CLI 测试，确认 `enrich-material` 能按 course_id/lesson_id 定位 stable material 与 System B material-level overlay
- [x] 8.17 添加 CLI 测试，确认 legacy lesson order 会映射到 canonical sub_id，overlay 不写入原始 order 目录
- [x] 8.18 添加 `run_course_in_tmux.sh` 测试，确认 wrapper 中 System A run 成功后默认触发 System B enrichment
- [x] 8.19 添加 `run_course_in_tmux.sh` 测试，确认 System A run 失败时不触发 System B enrichment，System B enrichment 失败时 wrapper 失败
- [x] 8.20 添加手动 `drawing_explanation` 回归测试，确认 typed payload、缓存键和展示字段未被自动 enrichment 污染

## 9. 浏览器验证

- [x] 9.1 使用当前最新一次有效运行生成的 stable artifacts，并运行一次 System B enrichment 产生新的 overlay，不直接复用旧 overlay
- [x] 9.2 每次浏览器验证前运行 `./run_dev_stack_in_tmux.sh --no-attach` 重启前后端联调环境
- [x] 9.3 在 viewer 材料详情页验证 System A PPT 图片和 System B 自动解释图都出现在对应正文 section 附近
- [x] 9.4 在桌面宽度下验证图片、caption、cite hover、提问入口和文本润色入口均正常
- [x] 9.5 在移动宽度下验证正文图片不横向溢出，阅读流排版稳定
- [x] 9.6 验证 overlay 不存在时材料仍可加载
- [x] 9.7 验证图片资源缺失或 404 时页面不崩溃，正文至少保留 alt/caption 或可诊断状态

## 10. 收尾

- [x] 10.1 更新相关模块 docstring 或开发说明，说明 System A PPT 插入与 System B 概念图 overlay 是两个独立 planner，共享 projection/patch 底座
- [x] 10.2 运行 `openspec validate add-system-b-material-enrichment-overlay --strict`
- [x] 10.3 运行相关 Python 单元测试和必要的前端测试
- [x] 10.4 检查日志与 diagnostics 文案，确保失败原因能定位到 material、period、section、tool 和 action
