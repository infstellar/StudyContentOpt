## Context

当前 `period_section_plans` 已经为每个 planned section 保存了 `source_subtitle_ids` 与 `source_slide_ids`，这些字段代表 section 的原始资料覆盖范围。`raw_material_explanation_layer` 也已经按 `period_id/subtitle_id` 保存字幕原文、时间范围、解释与 omission 原因。

缺口在最终阅读层：`ComposedSection` 与 viewer `ViewerSection` 只保留 fragment 级 provenance，例如 `source_fragment_ids` 与 `citation_sources`。当 section 没有任何 strategy contribution 时，它会被机械渲染成标题加学习目标，同时 `source_fragment_ids=[]`，前端无法就地展示该 section 对应的原始字幕解释。

## Goals / Non-Goals

**Goals:**

- 让最终 section 直接携带 `source_subtitle_ids` 与 `source_slide_ids`。
- 让 planned-section 组合路径即使没有 contribution，也能保留 section plan 中的来源范围。
- 让 viewer 可以基于 section 级字幕范围展示原始字幕和解释内容。
- 保持历史产物兼容，缺字段时默认为空列表。

**Non-Goals:**

- 不改变正文生成策略是否覆盖所有 planned sections 的决策。
- 不把 raw material explanation 作为正文策略生成输入。
- 不把正文 cite 从 fragment 级改成字幕级或 PPT 级。
- 不新增 LLM 调用生成 section 来源解释。

## Decisions

### Decision: `sections[]` 直接新增 `source_subtitle_ids/source_slide_ids`

最终 section 消费方最常拿到的是 `sections[]` 或 viewer `period.sections[]`，直接透传来源范围能避免前端反查 `period.section_plan.sections[]`。字段名沿用已有 provenance 命名，降低 DTO 认知成本。

备选方案是只在 viewer 层通过 `planned_section_id` 动态反查 section plan，不改 `ComposedSection`。该方案可以少改产物模型，但会让最终 JSON 和 viewer API 语义不一致，也无法让下游非前端消费者直接读取 section 来源范围。

### Decision: section 级来源范围来自 planned section，fragment cite 来源仍来自 fragment

`source_subtitle_ids/source_slide_ids` 在 section 上表示“这个 section 的原始资料覆盖范围”，不是“正文实际引用了哪些底层来源”。正文实际引用关系继续通过 `citation_spans -> source_fragment_ids -> fragment provenance` 表达。

这个区分可以避免一个误解：空壳 section 可能没有任何 fragment cite，但仍然有明确的原始资料范围。

### Decision: viewer 组装 section 级字幕解释列表

后端 BFF 应在 `_build_viewer_section()` 中基于 section 的 `period_id/source_subtitle_ids` 和 `raw_material_explanation_layer` 构造可展示的字幕来源详情。这样前端只需要渲染 DTO，不需要同时理解 learning material、section plan 和 raw material explanation 三套结构。

PPT 侧第一阶段只透传 `source_slide_ids`，并可复用现有 slide image/semantics 查找逻辑展示基础信息；不新增第二套 slide LLM 解释。

### Decision: 前端使用折叠来源框承载 section 原始资料

每个正文 section 下方可以提供一个默认折叠的“字幕与解释”区域，显示当前 section 的字幕条目。空壳 section 也能通过该框提供可读内容。浏览器验证需要覆盖：

- 普通有正文和 cite 的 section：正文与 cite companion 正常，来源框可展开。
- 空壳 section：标题和学习目标仍显示，来源框能展示对应字幕解释。
- 历史材料缺少新字段：页面不报错，来源框不显示或显示为空状态。

## Risks / Trade-offs

- [Risk] `source_subtitle_ids` 容易被误认为正文实际引用范围。→ 在模型注释、spec 和测试命名中明确其为 section 级覆盖范围。
- [Risk] 某些 section 的字幕 id 不是连续区间。→ API 必须保留显式 id 列表，不只存 first/last range。
- [Risk] 来源框可能让页面信息密度过高。→ 前端默认折叠，仅在用户需要追溯时展开。
- [Risk] 历史产物没有新字段。→ Pydantic 字段使用默认空列表，TypeScript 字段也按可空/默认空处理。
