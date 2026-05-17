## Why

当前 assembly 链路里，最终 section 只保留了 fragment 级 `cite_id`，而普通教学策略生成 fragment 时并不会把“自己实际参考了哪些原字幕、哪些 PPT 页”作为结构化 provenance 保存下来。这导致正文虽然可以通过 cite 弹窗定位到 fragment，但弹窗内仍然只能看到 fragment 文本本身，无法继续下钻到对应的字幕与课件来源。

## What Changes

- 为普通单 period 教学策略生成的 `StrategyFragment` 新增结构化来源字段，用于记录该 fragment 参考的 `subtitle_id` 与 `slide_id` 列表。
- 调整普通策略的 prompt / schema 契约，让模型在生成 fragment 正文时同时返回最小必要的字幕与 PPT 引用，而不是只返回自由文本。
- 明确 `raw_material_restatement` 不参与本次 provenance 扩展，继续保持其现有“原始资料重述”独立链路。
- 保持 section 正文与 section 级 cite 语义不变：正文仍只通过 fragment 级 cite 建立 section 到 fragment 的关系，不直接暴露字幕级或 PPT 级 cite。
- 扩展 viewer/BFF 的 cite 来源详情，使前端在点击 fragment cite 后，可以看到该 fragment 对应的原字幕与 PPT 引用明细。
- 为上述 provenance 约束补充测试，覆盖 fragment 生成、section 聚合、viewer DTO 透传与历史兼容行为。

## Capabilities

### New Capabilities
- `fragment-source-provenance`: 为普通教学策略生成的 fragment 记录可下钻的字幕与 PPT 来源，并在 cite 弹窗中展示这些来源明细。

### Modified Capabilities
- 无

## Impact

- 受影响代码：
  - `src/study_content_opt/system_a/graphs/assembly/models.py`
  - `src/study_content_opt/system_a/graphs/assembly/prompts.py`
  - `src/study_content_opt/system_a/graphs/assembly/schemas.py`
  - `src/study_content_opt/system_a/graphs/assembly/strategies/`
  - `src/study_content_opt/webapp/models.py`
  - `src/study_content_opt/webapp/service.py`
  - 相关 assembly / webapp 测试
- 受影响数据：
  - `learning_material.json` 中的 fragment 与 cite 来源详情结构将新增 provenance 字段
- 受影响系统：
  - 普通策略 fragment 生成链路
  - section 到 fragment 的 cite 弹窗详情展示链路
  - 后续消费 fragment cite companion 的前端交互能力
