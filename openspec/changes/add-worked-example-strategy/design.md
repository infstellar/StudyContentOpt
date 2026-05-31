## Context

当前 System A assembly 已经有可插拔教学策略、statement baseline、section plan、普通 fragment provenance 和正文融合链路。`statement` 负责基础正文，`intuitive_explanation` 负责直观图景和类比，`quiz` 作为交互块负责理解检查；但在新概念首次出现时，系统缺少一种稳定的 worked example，用一个小例子把抽象结构逐步映射到具体过程。

现有基础设施对该能力比较友好：

- 普通 `StrategyFragment` 已支持 `target_section_id`、`contribution_role`、`source_subtitle_ids`、`source_slide_ids` 和默认正文融合。
- `ContributionRole` 已包含 `example`，section contribution 适配层也可以保留该角色。
- 非 `statement` 策略已经可以读取 statement baseline，适合约束 worked example 只做互补示例，不重复主线定义。
- 普通策略 prompt 已要求 fragment 绑定 base section，并返回 provenance。

本变更只新增正文融合型 worked example 策略，不涉及前端页面、用户交互、viewer DTO 或 period interactive block，因此不需要浏览器验证。验证重点在后端单元测试、prompt 文本约束和 OpenSpec 行为契约。

## Goals / Non-Goals

**Goals:**

- 新增 `worked_example` 策略，为适合举例的新概念、抽象定义、流程、算法或公式提供 step-by-step 示例。
- 让 worked example 作为普通正文 fragment 进入 article composition，而不是独立交互块。
- 让 worked example 绑定到 section plan 中的相关 section，并以 `contribution_role="example"` 表达其教学角色。
- 让策略读取 statement baseline，避免重复基础正文；如果没有明显互补价值，则返回空 fragments。
- 继续复用普通 fragment provenance、cite 分配和现有 section composer。
- 明确新增 LLM operation name 与 route chain 配置检查范围。

**Non-Goals:**

- 不新增 viewer 组件、交互卡片、折叠块或前端 DTO。
- 不实现题目、作答反馈、评分或练习状态管理；这些继续属于 quiz/problem 类能力。
- 不新增 worked example 专用 structured payload；第一版使用普通策略 fragment schema。
- 不改变 `statement`、`intuitive_explanation`、FAQ、Quiz 的既有输出形态。
- 不实现跨 period 的示例累计、示例库、示例复用或用户偏好驱动的示例选择。
- 不要求 LLM-A 对所有 period 固定分配 worked example；仍由策略目录和适用性提示引导选择。

## Decisions

### 决策 1：worked example 是独立普通策略，而不是扩展 `statement` 或 `intuitive_explanation`

选择：

- 新增 `WorkedExampleStrategy`，策略名为 `worked_example`。
- `input_scope="single_period"`，`output_placement="within_period"`。
- `composition_mode` 使用默认 `compose_into_article`。
- `source_tag` 使用 `worked_example` 或等价稳定标签。

原因：

- `statement` 的职责是主线正文，若继续把示例写进 statement，会难以控制“哪些 period 需要额外示例”和“示例是否重复主线”。
- `intuitive_explanation` 的职责是图景、类比和直觉，不等同于完整的 step-by-step worked example。
- 独立策略能让 LLM-A 按适用性选择，也能在调试和 citation source 中清楚区分来源。

备选方案：

- 扩展 `statement` prompt 要求遇到概念都举例：实现简单，但会让正文膨胀，也难以单独评估举例质量。
- 扩展 `intuitive_explanation`：短期少一个策略，但会模糊“直观图景”和“跟着走一遍”的教学动作。

### 决策 2：复用普通 fragment schema，不新增结构化载荷

选择：

- 继续使用 `LLMStrategyFragmentResponse` 和 `StrategyFragment`。
- prompt 要求模型返回 `section_id`、`contribution_role="example"`、`content` 和 provenance。
- worked example 的 step-by-step 结构由 Markdown content 表达。

原因：

- worked example 最终要进入正文融合，composer 只需要可读内容、section 绑定和角色信息，不需要机器判题字段。
- 新增 payload 会增加 viewer 和落盘 schema 复杂度，但第一版没有稳定消费方。
- 普通 schema 已覆盖该策略需要的关键字段。

备选方案：

- 新增 `WorkedExampleStructuredPayload` 表达概念、步骤和映射关系：机器可读性更强，但当前没有必要的渲染或交互需求。
- 使用 quiz interactive block：可以保留步骤结构，但会打断用户要求的正文自动融合。

### 决策 3：worked example 必须绑定 base section 并使用 example 角色

选择：

- 如果上下文提供 section plan，worked example fragment 必须选择一个合法 `section_id`。
- fragment 的 `contribution_role` 应为 `example`。
- 如果某个示例无法明确服务任何 section，应返回空 fragments。

原因：

- worked example 的价值来自“紧贴概念解释”，而不是在 period 末尾堆一个泛泛例子。
- `example` 角色可以帮助 section composer 在局部组合时把示例放在定义、流程或公式解释之后。
- 合法 section 绑定可以复用现有 section contribution 和 provenance 校验路径。

备选方案：

- 不绑定 section，只按 period 级别融合：实现更宽松，但容易把示例放错位置。
- 新增 placement 字段表达“概念后”：更精确，但当前 section composer 已能通过 role 和内容提示处理。

### 决策 4：prompt 约束采用“小例子 + 映射 + 回扣”的固定教学骨架

选择：

worked example prompt 应要求每个 fragment 至少包含：

1. 一个小而具体的输入、场景或对象。
2. 2 到 5 个 step-by-step 步骤。
3. 每一步说明这一步在做什么、为什么这样做，以及对应抽象概念中的哪个部分。
4. 结尾回到概念，总结这个例子展示的可迁移模式。

同时应禁止：

- 引入老师主线之外的新知识点作为示例核心。
- 把示例写成长篇推导、综合题或作业题。
- 重复 statement baseline 已经完整覆盖的定义、推导或示例。

原因：

- worked example 的关键不是“生动”，而是让学生能沿着具体过程走一遍。
- 固定骨架能提高输出稳定性，并降低 composer 把示例当成主线正文重写的风险。

备选方案：

- 只写“请举例说明”：更灵活，但输出容易变成类比、故事或泛泛应用场景。
- 强制所有示例都按相同步骤标题输出：可控但机械，可能不适合不同学科内容。

### 决策 5：新增 LLM operation name，但不强制新增 route chain 配置

新增策略会触发与现有普通策略一致的 operation name：

- `strategy_execution_text_worked_example`
- `strategy_execution_vision_worked_example`

实现时必须检查：

- `config/llm_route_chains.yaml` 是否需要为本地环境显式配置上述 operation。
- `config/llm_route_chains.example.yaml` 是否需要同步展示示例路由。

如果当前配置支持按 `model_role` 或默认链路兜底，则不强制新增配置项；但实现任务必须记录检查结果，避免策略上线后找不到合适模型路由。

备选方案：

- 复用 `strategy_execution_text_intuitive_explanation` 等已有 operation：会混淆缓存、路由和观测语义，不推荐。
- 强制所有环境新增显式路由：可观察性更强，但会增加配置维护负担。

## Risks / Trade-offs

- [Risk] worked example 与 `intuitive_explanation` 产物重复。→ Mitigation: 在 description、applicability hint 和 prompt 中明确 worked example 关注“具体步骤和抽象映射”，intuitive explanation 关注“图景、直觉和类比边界”。
- [Risk] 示例导致正文过长。→ Mitigation: 限制每个 fragment 只服务一个概念，步骤控制在 2 到 5 步，返回 0 到 2 个 fragments。
- [Risk] 模型为了举例引入课程外新知识。→ Mitigation: prompt 要求例子围绕老师主线，只允许必要背景，并明确补充内容不是本节重点。
- [Risk] 示例位置不自然。→ Mitigation: 要求合法 `section_id` 和 `contribution_role="example"`，让 section composer 在相关 section 内融合。
- [Risk] 新策略增加 LLM 调用成本。→ Mitigation: 不设为 mandatory，由 LLM-A 根据适用性选择；不适用时允许空结果。
- [Risk] operation route 未配置导致运行失败或走错模型。→ Mitigation: 实现任务中检查本地与 example route chain，必要时补充显式路由或测试默认兜底。

## Migration Plan

1. 新增 `WorkedExampleStrategy` 并注册到默认策略注册表。
2. 编写策略 description、applicability hint、integration hint 和 task instruction。
3. 确保策略使用普通 fragment schema、默认正文融合模式和 `contribution_role="example"`。
4. 补充 prompt / registry / fragment 构造相关单元测试。
5. 检查 LLM route chain 配置对新增 operation name 的覆盖情况。
6. 运行 assembly 相关回归测试，确认现有策略、composition、provenance 和 interactive blocks 不受影响。

回滚策略：

- 若 worked example 输出质量不稳定，可从默认策略注册表移除该策略；已生成产物仍是普通 strategy fragment，不需要 schema 迁移。
- 若 route 配置存在问题，可临时让新增 operation 走默认 text/vision 路由或显式补充 route chain。

## Open Questions

当前无开放问题。后续如果希望 viewer 对示例做可折叠、步骤高亮或“换一个例子”的交互，应另提变更，因为那会从正文融合能力扩展到前端交互能力。
