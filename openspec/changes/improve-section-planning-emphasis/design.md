## Context

现有 assembly 链路已经在普通策略执行前生成 `PeriodSectionPlan`，并把 base section 作为 period 内稳定的学习主线锚点。当前 section planner 的主要判断依据是学习目标、推理步骤、解题阶段和来源范围，但对课堂中“老师强调了哪里”的使用规则还不够清晰。

本变更只影响 System A 的 section planning 阶段，不涉及前端页面、用户交互或浏览器流程，因此无需浏览器验证。验证重点在 prompt 文案、结构化输出约束和 validation issue。

## Goals / Non-Goals

**Goals:**

- 让 section planner 更明确地把 section 数量分配给老师真正推进的教学重点。
- 将讲授时长作为辅助证据，而不是 section 数量的硬规则。
- 让 `boundary_rationale` 能解释拆分依据，特别是长时间内容为什么拆或为什么不拆。
- 增加轻量 validation issue，帮助发现 section plan 可能过粗、来源不足或低信息内容被独立成主线 section。

**Non-Goals:**

- 不引入复杂的 `emphasis_score` 或独立强调度模型。
- 不根据分钟数、字幕数或 slide 数自动决定 section 数量。
- 不在 validation 中自动重切、合并或删除 section。
- 不改变 `PeriodSectionPlan`、viewer DTO 或学习材料持久化格式。

## Decisions

### Decision 1: 通过 prompt 引导语义判断，而不是预处理裁决

在 `build_period_section_planning_prompt()` 中增加明确规则：老师花费时间较多的内容，应检查是否包含多个学习动作，例如概念定义、推理推导、例题应用、纠错澄清或总结收束；若时间主要来自重复表达、课堂互动、行政事务、等待、闲聊或低信息密度表达，则不得仅因时长增加 section。

备选方案是先计算每个 chunk 的强调分数，再让 planner 按分数分配 section。该方案看起来可控，但容易把课堂噪声误当重点，也会让调参成本高于收益。因此第一版让 LLM 保持语义判断主导，只把时长信号的使用边界说清楚。

### Decision 2: `boundary_rationale` 承担解释责任

每个 planned section 的 `boundary_rationale` 应说明该 section 为什么是独立学习锚点。对于长时间内容，rationale 应体现它内部是否有独立教学动作；如果长时间内容没有拆分，也应能说明它仍然只是同一学习动作的重复、铺垫或低信息密度表达。

备选方案是新增字段记录 `emphasis_reason`。目前没有下游强依赖，新增字段会扩大数据契约和前端 DTO，因此先复用已有 `boundary_rationale`。

### Decision 3: validation 只产生非阻断 issue

在 `_normalize_period_section_plan()` 中补充轻量提醒：

- period 字幕较多或持续时间较长但只有一个 section 时，提示可能忽略了重点分配。
- 单个 section 覆盖当前 period 大部分字幕时，提示可能过粗。
- section 没有任何合法字幕或 PPT 来源时，提示来源依据不足。
- 若能通过 chunk 覆盖关系识别某个 section 主要来自 `administrative`、`classroom_chatter` 或 `transition`，提示它可能不应作为 base section。

这些 issue 不阻断流程，也不改写 LLM 输出。它们用于测试、调试和后续观察。

### Decision 4: 低信息内容校验保持保守

低信息类型判断只在有足够 chunk 覆盖关系时触发。若 section 的来源无法稳定映射到 chunk，系统不应凭空判断其低信息程度。这样避免 validation 过度干预 planner 的语义结果。

## Risks / Trade-offs

- [Risk] prompt 增强后模型仍可能过度依赖时长。→ Mitigation: 通过单元测试确保 prompt 明确写入“时长是弱信号”和低信息场景约束，并通过 validation issue 暴露异常结果。
- [Risk] validation issue 可能产生噪声。→ Mitigation: 所有新增校验均为非阻断，并使用较保守阈值；后续根据真实课程产物调阈值。
- [Risk] 复用 `boundary_rationale` 可能让字段承载更多语义。→ Mitigation: 只要求简短说明，不新增机器依赖；如果后续需要结构化调试，再单独扩展字段。

## Migration Plan

1. 更新 section planning prompt。
2. 扩展 section plan normalization 的 validation issue。
3. 补充单元测试覆盖 prompt 约束、过粗 section、来源为空和低信息 section 提醒。
4. 回滚时只需恢复 prompt 和 validation 逻辑；产物格式没有变化。

## Open Questions

当前无开放问题。
