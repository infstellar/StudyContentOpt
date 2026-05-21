## Context

当前 `build_period_section_planning_prompt()` 会把 `SinglePeriodStrategyContext`、原始资料解释层 companion、普通课件参考块和原始字幕拼接文本一起喂给 section planner。这个 prompt 既包含“给用户看的解释性内容”，又包含“给模型做规划的结构信号”，边界不够清晰。结果是 planner 容易吸收过多自由文本，输出更像材料复述而不是稳定的 base section plan。

这个变更只影响 section planning 这一个规划入口，不改变 `PeriodSectionPlan`、`PlannedSection`、viewer DTO 或最终学习材料的结构化格式。它的目标是把 section planner 收回到“最小必要规划上下文”的职责里。

## Goals / Non-Goals

**Goals:**
- 让 period section planner 只接收规划所需的最小上下文。
- 拆出 `SectionPlanningContext`，用类型边界区分 section planning 与普通策略生成上下文。
- 去掉原始资料解释层、PPT 逐页解说、课件参考和原始字幕拼接文本这类重复或面向展示的输入。
- 保留带内容的合法 provenance 证据清单，让模型仍能基于 `subtitle_id` / `slide_id` 做受限规划。
- 让相关规范、测试和实现保持一致。

**Non-Goals:**
- 不改变原始资料解释层本身的建模或 viewer 展示方式。
- 不改变普通策略的 provenance 结构化契约。
- 不重构 section planner 的输出 schema。
- 不新增“section 数量过少”的专项质量测试；本次只收紧输入边界，不引入新的产出数量监控。
- 不引入新的 LLM 调用或新的外部依赖。

## Decisions

1. **把 section planner 输入收敛为“规划上下文 + 可引用证据清单”**
   - 选择保留 `period summary`、`chunk 摘要`、当前 period 元信息以及带内容的 `subtitle_id` / `slide_id` 可引用证据清单。
   - 选择移除原始资料解释层、原始字幕拼接文本和普通课件参考块，因为这些是额外自由文本块；可引用清单本身仍应携带字幕文本和 PPT 轻量内容，供 planner 判断来源是否支撑 section。
   - 备选方案是继续保留这些自由文本，但只在 prompt 中降权；这个方案实现简单，却无法真正解决上下文污染和 token 冗余，所以不选。

2. **把原始资料解释层的职责继续限定在展示与 cite 解释，不再参与 base section planning**
   - 保留原始资料解释层用于 viewer companion 和 cite 详情。
   - 让 planner 只看结构化的规划输入，而不是解释性长文本。
   - 备选方案是给 planner 保留一段“解释层摘要”；这会继续混淆层级，不符合这次的收口目标。

3. **通过 specs 明确“最小必要输入”契约，而不是只改 prompt 文案**
   - 新增 `period-section-plan-context` capability，明确 planner 可接收与不可接收的上下文。
   - 轻微修改 `raw-material-explanation-layer` 规范，补上“不得作为 section planning 输入”的限制。
   - 备选方案是只在实现里删字段，不更新 spec；这会让后续维护再次把展示层塞回去，所以不选。

4. **新增 `SectionPlanningContext`，不再让 planner 复用 `SinglePeriodStrategyContext`**
   - `SinglePeriodStrategyContext` 仍服务普通教学策略，允许携带策略生成所需的原始字幕、字幕单元、slide 图片开关和 section plan 等字段。
   - `SectionPlanningContext` 只服务 base section planner，字段应围绕 period 元信息、period summary、chunk 摘要和可引用来源证据组织。
   - 备选方案是在 prompt 渲染函数里继续接收 `SinglePeriodStrategyContext`，但只挑选部分字段；这个方案改动较少，却无法从类型层阻止后续把策略层字段重新传入 planner，所以不选。

## Risks / Trade-offs

- [风险] planner 因上下文变少而更保守，容易产出单 section → [缓解] 保留 `chunk 摘要`、`period summary` 和带内容的合法来源证据清单。
- [风险] 去掉原始字幕拼接全文后，planner 可能缺少细粒度锚点 → [缓解] 在可引用字幕清单内保留逐条字幕文本，在可引用 PPT 清单内保留轻量课件内容，而不是额外传自由文本块。
- [风险] 新增上下文对象带来少量模型和构造函数重复 → [缓解] 只抽取 planner 专用的最小字段，不复制普通策略上下文的完整能力。
- [风险] 规范和实现不同步 → [缓解] 同步更新 prompt 构造、相关单测和 OpenSpec spec，确保 contract 一致。

## Migration Plan

1. 先新增 `SectionPlanningContext` 及其构造函数，把 planner 输入从 `SinglePeriodStrategyContext` 中拆出。
2. 再更新 section planner 的 prompt 构造逻辑，改为接收 planner 专用上下文并删掉冗余上下文。
3. 同步更新相关单测，确认 prompt 中不再出现原始资料解释层、PPT 逐页解说、课件参考和原始字幕拼接块。
4. 最后补齐 OpenSpec specs，保证这个收口不会在后续被无意放宽。
5. 如需回滚，只要让 planner 重新使用原输入组合即可；产物结构与落盘格式不需要迁移。
