## Context

当前 assembly 链路的 section 边界由 LLM-B 在 period 级融合时临场生成。这个方式保留了较强自由度，但也让 section 的系统语义变得不稳定：同样长度和复杂度的 period 可能被切成多个主题 section，也可能被压成一个包含多个 Markdown 小标题的大 section。与此同时，策略 fragment 已经携带来源和策略信息，viewer、提问、文本润色、绘图解释等交互又都在 section 上锚定，因此 section 需要比普通段落更稳定。

本设计引入一个位于策略填充之前的 `PeriodSectionPlan` 层，把 section 定义为 period 内默认主线学习目标锚点。策略不再只对整个 period 生成待融合 fragment，而是可以读取 section plan 后选择性填充 section-scoped contribution。最终组合器按 section 局部融合，避免重新划分整个 period。

同时，为避免稳定 section plan 变成结构牢笼，本设计引入 `AdaptivePeriodBlock` 层。个性化澄清、补充练习、跨 section 总结或前置知识补丁可以作为 block 挂载到 section 内、section 之间或 period 级补充区，只有少数确实形成新主线学习目标的内容才创建 derived section。

## Goals / Non-Goals

**Goals:**

- 让 base section 成为 period 内稳定、可复用、可追踪的学习目标锚点。
- 让策略可以按 section 判断是否填充内容，减少“每个策略都揉进每个 section”的默认倾向。
- 将最终 composition 的职责收窄为 section 内组合与润色，而不是重新切分 period。
- 为后续个性化层提供非破坏性 adaptive block 挂载方式，避免频繁新增或删除 base section。
- 保持历史 `learning_material.json` 兼容，旧产物仍能按现有 sections 渲染。

**Non-Goals:**

- 不在本次变更中实现完整个性化推荐系统或学习者画像决策。
- 不要求所有策略第一版都具备复杂 section 选择能力；可以先适配核心策略并为其余策略提供兼容路径。
- 不把 section plan 设计成字幕、slide 或原始时间轴的机械切分。
- 不改变 citation 的基本显示模式：正文仍以 fragment 级 cite 为主要引用入口。

## Decisions

### Decision 1: section plan 作为一等 assembly 产物

在 `content_core`、period summary 和原始资料解释层之后，新增 `build_period_section_plan` 节点。该节点为每个 period 生成 `PeriodSectionPlan`，每个 section item 至少包含：

- `section_id`
- `period_id`
- `order`
- `title`
- `learning_goal`
- `section_role`
- `source_subtitle_ids`
- `source_slide_ids`
- `boundary_rationale`

备选方案是只在 LLM-B prompt 中要求“先规划再输出 sections”。该方案改动小，但 section plan 不可被策略、viewer 和个性化层复用，无法解决锚点不稳定问题。因此选择显式建模。

第一版 section planner 不读取 slide 原始图片。planner 输入使用字幕、period summary、`content_core`、原始资料解释层以及已有的 canonical slide semantics；`source_slide_ids` 用于保留来源锚点，但不要求 planner 直接做视觉理解。这样可以先把 section plan 的语义稳定性做出来，避免把图片理解误差和 section 划分质量耦合在一起。

section 数量不设置显式上限或下限，也不按 period 时长、字幕数或 slide 数做机械约束。planner 的判断标准是：每个 section 应当是完成 period 学习目标过程中的一个可解释锚点。若一个 period 的学习过程自然只有一个锚点，可以只有一个 section；若需要多个概念、推理步骤、方法阶段或例题应用共同完成目标，则应拆成多个 section，并在 `boundary_rationale` 中说明划分依据。

### Decision 2: section role 使用粗粒度受控枚举，topic label 和 facets 保持表达弹性

`section_role` 不做细粒度内容主题分类，只表达该 section 在学习流中的主要教学动作。第一版使用较小的受控枚举：

- `orientation`: 导入、定位、主线框架、学习目标。
- `exposition`: 概念、定义、原理、规则、条件的主体讲解。
- `reasoning`: 推导、证明、计算、因果解释。
- `procedure`: 方法、流程、建模步骤、作图步骤、解题框架。
- `application`: 例题、练习、案例、工程应用。
- `clarification`: 误区、边界、对比、易混点、反例。
- `synthesis`: 总结、串联、复盘、知识体系收束。

`title` 和可选 `topic_label` 继续允许中文自然短语；可选 `facets` 承载细分特征，例如 `visual_intuition`、`classification`、`boundary_condition`、`drawing_rule`、`quality_check`。例如“线型整理与成图规范”的 `section_role` 可以是 `procedure`，`topic_label` 是“线型整理与成图规范”，`facets` 包含 `drawing_rule` 和 `quality_check`。

这样既能让下游按稳定角色做交互和统计，又不会把 `section_role` 扩张成新版自由文本 `content_type`。细节由自然语言标签和可选 facets 表达，机器逻辑只依赖粗粒度主角色。

### Decision 3: 策略输出 section-scoped contributions

普通 single-period 策略读取当前 period 的 section plan，并输出 `SectionContribution`：

- `contribution_id`
- `period_id`
- `section_id`
- `strategy_name`
- `contribution_role`
- `content`
- `source_subtitle_ids`
- `source_slide_ids`

策略可以为某个 section 输出 0 条、1 条或多条 contribution。第一版允许保留兼容模式：若某策略尚未适配 section plan，可先生成 period 级 fragment，再由兼容适配器根据 cite/provenance 或 LLM 轻量分类挂到最合适 section，但该路径应记录 warning，避免长期依赖。

### Decision 4: composer 只能在 section 内组合

`compose_within_period_fragments_with_llm()` 的职责拆为 `compose_section_contributions_with_llm()`。每次输入为一个 base section plan item 和该 section 的 contributions，输出一个 `ComposedSection`。composer 不得新增、删除或重排 base section，只能在当前 section 内组织主线、融合重复内容、补充过渡和生成最终 Markdown。

若 contribution 明显无法归入任何 section，系统不得强行塞入已有 section；它应进入 adaptive block 候选或 validation issue。

### Decision 5: adaptive block 是个性化和补充内容的默认扩展方式

新增 `AdaptivePeriodBlock`，支持个性化补充内容和交互型内容。FAQ、quiz、drawing explanation 等不进入 base section 主线正文，统一作为 interactive/adaptive blocks 挂载到 section 内、section 之间或 period 补充区。base section 负责稳定学习主线，interactive/adaptive block 负责提问、练习、图解追问、补充澄清等可选交互层。

`AdaptivePeriodBlock` 支持以下 placement：

- `inside_section`
- `between_sections`
- `period_supplement`
- `derived_section`

前三类不会改变 base section plan。`derived_section` 只用于新内容已经形成独立学习目标的情况，并且必须标记为 derived，保留 `base_section_ids` 或 `insertion_after_section_id`，不得伪装成 base section。语义上，`derived_section` 始终是 adaptive block，不进入 base section plan，也不写回 planner 产出的 base sections。

展示上，viewer 可以把 `derived_section` 内联渲染在阅读流中，表现为 section-like block，例如插入在某个 base section 之后。但它必须保留 derived 标记和来源关系，前端和下游 DTO 也必须能区分 base section 与 inline derived section。

对于交互型内容，block 还应声明 `interaction_type`，例如 `faq`、`quiz`、`drawing_explanation`、`rhetorical_check`。composer 可以引用这些 blocks 的存在来调整过渡，但不得把交互内容直接融合进 base section 正文。

### Decision 6: viewer 第一版以兼容展示为主

viewer 继续以 `sections[]` 渲染主阅读流。若产物包含 section plan，可在 DTO 中透传 base section 元数据；若包含 adaptive blocks，则按 placement 展示在 section 内、section 间、period 补充区或 inline derived section 位置。历史产物缺失这些字段时继续按现有逻辑展示。

浏览器验证范围包括：

- 打开包含 section plan 的新产物，确认 period 阅读流顺序、section 标题、cite 弹窗和侧栏 slide 仍可用。
- 打开历史产物，确认缺失 section plan/adaptive blocks 时页面不报错。
- 验证 inside_section、between_sections、period_supplement 三类 block 不遮挡正文和现有 section 操作按钮。
- 验证 `derived_section` 可以作为 section-like block 内联展示，但不会被识别为 base section。
- 验证长 period 不再被渲染成单个超长 section，至少能呈现 planner 给出的多个 base section。

## Risks / Trade-offs

- [Risk] section planner 切分质量不稳定，导致后续策略围绕错误边界填充。→ Mitigation: 为 section plan 增加来源范围、学习目标锚点解释、划分依据和 validation issue；保留人工/后续 agent 修订入口。
- [Risk] 过早固定 section 降低生成灵活性。→ Mitigation: 把 section 定义为默认主线锚点，并用 adaptive block 承载个性化和补充内容；derived section 作为显式例外。
- [Risk] 策略接口改动较大。→ Mitigation: 先引入兼容适配器，按策略逐步迁移到 section-scoped contribution。
- [Risk] 数据结构变多，viewer 和测试复杂度上升。→ Mitigation: 主阅读流仍保持 `sections[]`，新增字段以可选方式透传，历史产物兼容优先。
- [Risk] contribution 被错误挂载到不相关 section。→ Mitigation: contribution 必须保留 provenance；composer 校验 contribution 的来源范围与 section plan source scope 的重叠或合理关系。

## Migration Plan

1. 新增模型与 schema，但保持旧 `sections[]` 输出不变。
2. 新增 section planning 节点，并在最终产物中写入 section plan。
3. 将核心策略迁移到 section-scoped contribution；未迁移策略走兼容适配器。
4. 将 composition 改为按 section 局部执行，并继续生成现有 `ComposedSection`。
5. 新增 adaptive block 数据通道，但第一版只实现基础透传与展示，不引入复杂个性化决策。
6. 扩展 viewer DTO 与前端渲染，确保新旧产物均可打开。

回滚策略：保留配置开关，使 assembly 可回退到当前 period 级 composition；viewer 对新增字段采用可选读取，因此回滚后历史和旧格式产物仍可展示。

## Open Questions

当前无开放问题。
