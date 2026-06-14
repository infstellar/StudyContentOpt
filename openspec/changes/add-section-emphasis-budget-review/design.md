## Context

当前 System A assembly 链路已经先生成 `PeriodSectionPlan`，再执行 period 策略并把策略产物适配为 `SectionContribution`，最后由 `section_contribution_composition` 在固定 planned section 内组合正文。这个结构解决了 section 锚点不稳定的问题，但还没有把“老师真正强调了什么”变成策略执行前的硬约束。

真实产物中已经出现一种典型偏差：某个 section 只有少量字幕或一页 slide 作为来源，课堂语义更像练习等待、顺手提及或低信息过渡，却被多个策略共同扩写成长篇正文；反过来，老师反复推进的主线推导、例题或关键对比，可能没有获得足够策略覆盖。已有的 section planner prompt 和 validation issue 能提醒低信息 section，但不能阻止策略继续扩写。

本设计在 `build_period_section_plan` 之后、策略执行之前新增 `period_section_emphasis_review` LLM 审校层。它不重新切 section，而是逐 period 审阅既有 planned sections，并为每个 section 生成强调等级、证据强度、展开预算和允许策略集合。后续策略执行和 contribution 进入 composer 前必须遵守这份预算契约。

本变更新增 LLM operation_name：`period_section_emphasis_review`。实现时必须同步写入 `config/llm_route_chains.yaml` 和 `config/llm_route_chains.example.yaml`。本变更不涉及前端页面、交互、样式、路由或可视化；第一版只把审校结果作为诊断字段落盘，因此无需浏览器验证。

## Goals / Non-Goals

**Goals:**

- 在 section plan 完成后，增加 LLM 主导的 per-section emphasis budget review。
- 让每个 planned section 都拥有结构化的 `emphasis_level`、`evidence_strength`、`expansion_budget`、允许/禁止策略和简短理由。
- 将确定性规则限制为少数兜底场景，例如无合法来源、明确行政/闲聊/等待、已有 validation issue 指向低信息内容。
- 在策略执行前向 prompt 和上下文透传 review 结果，使策略主动少写或不写低预算 section。
- 在 contribution 进入 composer 前增加代码层过滤，防止越界策略产物被最终正文保留。
- 将 review 结果写入 `learning_material.json`，用于诊断、回归测试和后续调参。
- 为 `courses/64598` 暴露的问题补充回归测试，重点覆盖弱证据 section 不被多策略放大。

**Non-Goals:**

- 不重新设计 `PeriodSectionPlan` 的 section 切分逻辑。
- 不让确定性规则承担主要判断，不做复杂人工阈值打分器。
- 不改变 viewer 主阅读流，也不要求第一版展示审校字段。
- 不改变 period strategy orchestration 的全局默认策略语义；review 只约束具体 section 的策略落点和展开预算。
- 不为历史 `learning_material.json` 做迁移；缺少 review 字段时按旧流程兼容读取。

## Decisions

### Decision 1: review 节点插在 section plan 之后、策略执行之前

新增 `review_period_section_emphasis` 节点，输入当前 period、`PeriodSectionPlan`、period summary、chunk 摘要、section 来源范围、section plan validation issue、低信息 chunk 信号，以及整课层面的老师侧重点摘要。输出按 period 组织的 `PeriodSectionEmphasisPlan`。

备选方案是在 composer 前才让 LLM 判断哪些 contribution 该删。这个方案能减少前置改动，但策略已经消耗 token 并生成了低价值内容，composer 还会被迫在大量 contribution 中做取舍。因此选择在策略执行前建立预算契约，并在 composer 前再做一次代码过滤。

### Decision 2: review 不重切 section，只调整展开预算和策略边界

`period_section_emphasis_review` 必须逐个审阅现有 planned section，并为每个 section 输出：

- `section_id`
- `emphasis_level`: `high`、`normal`、`low`、`administrative`
- `evidence_strength`: `strong`、`medium`、`weak`
- `expansion_budget`: `full`、`normal`、`concise`、`one_paragraph`、`skip`
- `allowed_strategy_names`
- `disallowed_strategy_names`
- `rationale`

review 可以指出 section 应被压缩、跳过或只允许陈述型策略，但不得新增、删除、合并或重排 planned section。若模型认为切分本身有问题，应通过 warning 或 rationale 记录，交由后续 section planner 迭代处理。

备选方案是让 review 直接合并低价值 section。这个方案短期效果明显，但会破坏 section plan 的稳定锚点语义，并让策略、composer 和 viewer 的边界同时漂移。因此第一版只做预算约束。

### Decision 3: LLM 负责主判断，规则只做保守兜底

review prompt 必须明确要求模型区分“老师只是提了一嘴”和“老师反复推进的教学重点”。判断依据包括语义推进、反复强调、板书/slide 支撑、例题推进、纠错澄清、学生互动中的概念密度，而不是单纯按字幕数量或时长分配篇幅。

代码中的确定性规则只允许处理少量高置信场景：

- section 没有任何合法字幕或 slide 来源时，最高只能给 `weak` 证据和低预算。
- section 明确落在 administrative、classroom chatter、等待、转场等低信息 chunk 上时，预算必须保守降级。
- `PeriodSectionPlan` 已有 validation issue 指出来源不足或低信息时，review 结果若仍给高预算，应记录 warning 并保守夹断到 `concise` 或 `one_paragraph`。

备选方案是构建 deterministic emphasis score。它会看起来更可控，但课程语义里的“重点”高度依赖老师表达和上下文，硬阈值容易把重复噪声误判为重点，也容易漏掉短而关键的提醒。因此采用 LLM 主导。

### Decision 4: expansion budget 同时约束策略集合和正文篇幅

`expansion_budget` 是下游最重要的机器契约：

- `full`: 允许多策略覆盖，适用于主线推导、核心例题、关键概念簇。
- `normal`: 允许常规策略覆盖，但不鼓励堆叠多个展开型策略。
- `concise`: 只允许 statement、必要澄清或短解释类策略。
- `one_paragraph`: 最终正文应被压缩到一个短段落，禁止 worked example、multi_perspective、quiz、长 FAQ 等展开型策略。
- `skip`: 不应生成主正文 contribution；只保留诊断或必要过渡。

实现时策略执行上下文应能读取 review，并在 prompt 中要求策略只为允许 section 产出 contribution。代码层还必须在 contribution 进入 composer 前过滤越界结果：策略不在 `allowed_strategy_names`、策略在 `disallowed_strategy_names`、预算为 `skip`，或 `one_paragraph` 下出现多条/长篇 contribution，都必须被丢弃、截断为低预算兼容形态或记录 warning。

### Decision 5: review 结果落盘为诊断字段，不改变主阅读流

`LearningMaterial` 增加可选 `period_section_emphasis_plans` 字段，保留每个 section 的 review 结果、兜底夹断信息和 warning。现有 `sections[]`、`period_section_plans[]`、`section_contributions[]` 保持兼容。

viewer 第一版不展示新字段。这样可以先把生成质量和可观测性做出来，避免把前端展示和生成策略调参绑在同一次变更里。

### Decision 6: operation 路由显式登记

新增 operation：

- `period_section_emphasis_review`
  - 调用画像：中频，每个 period 约 1 次，中等 token。
  - 建议路由：高质量文本模型，默认可与 `period_strategy_orchestration` 同级或略强。

实现必须同步更新 `config/llm_route_chains.yaml` 与 `config/llm_route_chains.example.yaml`。若实现期间调整 operation name，design、spec、tasks 和两个配置文件必须一起更新。

## Risks / Trade-offs

- [Risk] 新增每 period 一次 LLM review，运行成本和耗时增加。→ Mitigation: prompt 只输入必要摘要、section plan 和证据信号；可沿用现有 LLM 并发配置并缓存 operation payload。
- [Risk] LLM review 过度压缩短但关键的内容。→ Mitigation: prompt 明确短内容也可能是重点；测试覆盖“短而关键”的 high/normal 预算场景。
- [Risk] 规则兜底过强，违背“LLM 主判断”。→ Mitigation: 兜底只处理无来源、明确低信息、已被 validation 标记的高置信异常，并记录 clamp warning。
- [Risk] 策略 prompt 遵守不稳定，仍生成越界 contribution。→ Mitigation: 在 composer 前增加代码层过滤，不把合规责任完全交给 prompt。
- [Risk] `allowed_strategy_names` 与现有策略注册表不一致。→ Mitigation: normalization 阶段只保留已注册策略名，未知策略记录 warning 并忽略。
- [Risk] 低预算 section 被过滤后最终正文衔接变差。→ Mitigation: composer 对 `one_paragraph` 和 `skip` section 使用短过渡或空内容策略，并保留 section 诊断供后续调试。

## Migration Plan

1. 新增 review 数据模型和 LLM schema，保持字段可选，历史产物继续可读。
2. 新增 prompt 和 `review_period_section_emphasis` 节点，插入 `build_period_section_plan` 与策略执行之间。
3. 将 review lookup 透传到 strategy context，并调整核心 single-period 策略 prompt 使用预算约束。
4. 在 section contribution 归一化或 composer 前增加预算过滤与 warning 记录。
5. 将 `period_section_emphasis_plans` 写入 `learning_material.json`。
6. 同步更新两个 LLM route chain 配置文件。
7. 增加单元测试和 `courses/64598` 风格回归测试。

回滚时可以通过配置开关跳过 review 节点，并让策略执行和 composer 使用旧的 section plan/contribution 流程；新增落盘字段为可选字段，不影响历史读取。

## Open Questions

- 第一版是否需要为 `concise` 和 `one_paragraph` 设置硬性字符数上限，还是只用 contribution 数量与策略类型约束。建议实现阶段先使用策略类型、contribution 数量和 warning，避免不同课程文字密度下硬阈值误伤。
