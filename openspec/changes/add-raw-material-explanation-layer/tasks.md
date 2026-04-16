## 1. 原始资料解释层建模

- [x] 1.1 在学习材料产物与 viewer DTO 中新增独立的原始资料解释层通道，明确它与正文 section、raw provenance 的边界。
- [x] 1.2 从当前 `raw_material_restatement` 逻辑中拆出字幕 explanation units 与 period companion 视图输入，移除其作为强制策略的注册与编排位置。
- [x] 1.3 明确 slide canonical semantics 的职责边界，保证 `vlm_summary`、`visual_entities`、`formula_notes` 继续作为下游唯一 slide 语义来源。

## 2. Cite 与 Companion 展示

- [x] 2.1 调整 viewer/BFF 的 cite source 适配逻辑，使其能够按 `subtitle_id`、`slide_id` 把原始来源与解释层内容 join 到同一份引用详情中。
- [x] 2.2 更新前端 cite companion 展示，在同一界面中清晰分组显示原始内容与解释内容，并覆盖字幕与 slide 两类来源。
- [x] 2.3 保留 period 开头 companion block 的展示位置，但改为消费原始资料解释层的独立视图，而不是正文主线 section。

## 3. 正文统计与兼容回退

- [x] 3.1 调整 period metadata 统计逻辑，只统计正文层 section，显式排除原始资料解释层及其派生 companion 视图。
- [x] 3.2 为历史产物增加兼容回退：当缺失解释层数据时，viewer 仍可显示 raw-only 引用详情并正常打开页面。
- [x] 3.3 为学习材料落盘、加载与 DTO 适配补充测试，覆盖“正文层 + 解释层并存”与“仅历史 raw 来源”两类产物。

## 4. 回归验证

- [x] 4.1 补充后端测试，验证正文策略继续 raw-grounded，且字幕 explanation units 不会反向进入正文生成输入。
- [x] 4.2 补充后端与前端测试，验证 slide 仍只依赖单次 canonical semantics 输出，不新增第二份用户解释结果。
- [x] 4.3 使用 sample material 做端到端验证，确认 cite companion、period companion block、输出字数与预测用时口径同时符合新要求。
