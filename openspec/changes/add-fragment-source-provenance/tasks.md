## 1. Fragment provenance 模型与校验

- [x] 1.1 在 `src/study_content_opt/system_a/graphs/assembly/models.py` 中为普通 `StrategyFragment` 新增可选的 `source_subtitle_ids` 与 `source_slide_ids` 字段，并保持历史产物可兼容读取。
- [x] 1.2 在 `src/study_content_opt/system_a/graphs/assembly/schemas.py` 中扩展普通策略结构化输出 schema，使 fragment 可同时返回正文与 provenance id 列表。
- [x] 1.3 在 assembly 执行路径中加入 provenance 合法性校验，只保留当前 period 可见的字幕 / PPT id，并为非法 id 记录 validation issue。

## 2. 普通策略 prompt 与执行链路

- [x] 2.1 调整普通单 period 策略 prompt，使模型显式看到可引用的 `subtitle_id` 与 `slide_id` 列表，并要求返回最小必要 provenance。
- [x] 2.2 更新普通策略执行逻辑，把结构化 provenance 写回 `StrategyFragment`，同时保持 fragment 正文生成链路不变。
- [x] 2.3 明确保留 `raw_material_restatement` 的现有独立链路，不让其进入普通 fragment provenance 契约或新增校验路径。

## 3. Viewer cite 来源详情透传

- [x] 3.1 在 `src/study_content_opt/webapp/models.py` 中为 cite 来源详情新增 fragment provenance DTO，表达字幕与 PPT 引用明细。
- [x] 3.2 在 `src/study_content_opt/webapp/service.py` 中把 fragment provenance 透传到 `ViewerCitationSource`，并在缺失字段时安全回退到现有 fragment 文本详情。
- [x] 3.3 更新前端 API 类型，使 cite 来源详情可以消费新的字幕 / PPT provenance 字段。

## 4. 弹窗展示与回归验证

- [x] 4.1 调整 cite 弹窗或来源详情视图，在普通 fragment cite 下展示其引用的字幕与 PPT 明细，同时保留原有 fragment 文本信息。
- [x] 4.2 为 assembly / webapp 增加测试，覆盖普通策略 provenance 落盘、非法 id 过滤、`raw_material_restatement` 排除和历史产物兼容。
- [x] 4.3 为前端 cite 来源展示补充验证，确认正文仍只保留 fragment 级 cite，而字幕 / PPT 仅在 cite 弹窗中显示。
