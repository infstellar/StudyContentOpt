## Context

当前 System A assembly 已经有可插拔教学策略、statement baseline、section plan、普通 fragment provenance 和正文融合链路。`statement` 负责基础正文，`intuitive_explanation` 负责直观图景与类比，`worked_example` 负责把抽象概念落到小而具体的步骤示例，FAQ、rhetorical question 和 quiz 则偏向困惑澄清与理解检查。

这些策略能回答“是什么”“怎么理解”“怎么用”“哪里容易错”，但对“为什么此刻需要引入这个概念”覆盖不稳定。概念动机策略的职责是前移到正式定义和主体解释之前，围绕概念本身说明它试图解决的问题、旧表达方式的局限，以及新概念把哪些关系、现象或判断压缩成一个可讨论对象。

现有基础设施对该能力比较友好：

- 普通 `StrategyFragment` 已支持 `target_section_id`、`contribution_role`、`source_subtitle_ids`、`source_slide_ids` 和默认正文融合。
- 非 `statement` 策略已经可以读取 statement baseline，适合约束概念动机只做前置动机补充，不重复主线定义。
- 普通策略 prompt 已要求 fragment 绑定 base section，并返回 provenance。
- `worked_example` 已证明新增正文融合型策略不需要新增 viewer DTO 或交互块。

本变更不涉及前端页面、用户交互、样式、路由或浏览器操作流程，因此不需要浏览器验证。验证重点在后端单元测试、prompt 文本约束、正文融合位置、route chain 覆盖和 OpenSpec 行为契约。

## Goals / Non-Goals

**Goals:**

- 新增 `concept_motivation` 策略，为适合补充动机的新概念、定义、术语、公式或方法生成前置动机说明。
- 让概念动机作为普通正文 fragment 进入 article composition，而不是独立交互块。
- 让概念动机绑定到 section plan 中的相关 section，并复用现有 `contribution_role="supplement"`；第一版通过 `strategy_name="concept_motivation"`、integration hint 和 composer prompt 表达其前置动机语义。
- 让策略说明“概念为了解决什么问题而提出”，包括旧视角局限、新概念作用、概念带来的压缩/区分/统一/命名价值，以及它和当前材料主线的关系。
- 允许策略引入材料之外的学科背景、典型问题、概念发展逻辑和必要补充知识，以更好地辅助理解。
- 不在策略 prompt 中单列历史事实动机限制，由 LLM 根据概念和上下文自行决定是否使用相关背景。
- 让策略读取 statement baseline，避免重复基础定义、主线推导和已充分解释的概念内容；无明显价值时返回空 fragments。
- 继续复用普通 fragment provenance、cite 分配和现有 section composer。
- 明确新增 LLM operation name 与 route chain 配置检查范围。

**Non-Goals:**

- 不新增 viewer 组件、交互卡片、折叠块或前端 DTO。
- 不新增概念动机专用 structured payload；第一版使用普通策略 fragment schema。
- 不改变 `statement`、`intuitive_explanation`、`worked_example`、FAQ、Quiz 的既有职责和输出形态。
- 不要求所有新概念都必须生成概念动机；仍由 LLM-A 根据策略目录和适用性提示选择。
- 不实现跨 period 的概念史梳理、课程级概念谱系或用户个性化动机生成。

## Decisions

### 决策 1：概念动机是独立普通策略，而不是扩展 `statement`

选择：

- 新增 `ConceptMotivationStrategy`，策略名为 `concept_motivation`。
- `input_scope="single_period"`，`output_placement="within_period"`。
- `composition_mode` 使用默认 `compose_into_article`。
- `source_tag` 使用 `concept_motivation`。

原因：

- `statement` 的职责是主线正文，若继续要求它负责概念动机，会让基础解释膨胀，也难以单独评估动机质量。
- 概念动机的最佳位置通常在定义或主体解释之前，而 `statement` 更偏正式展开；独立策略更容易通过 strategy name 和 integration hint 影响融合位置。
- 独立策略能让 LLM-A 只在概念引入突兀、术语抽象或学生可能不理解“为什么需要它”时分配，避免所有 period 都增加前置段落。

备选方案：

- 扩展 `statement` prompt：实现简单，但职责混杂，且容易重复定义。
- 扩展 `intuitive_explanation`：短期少一个策略，但会混淆“为什么需要这个概念”和“如何形成直观图景”。
- 扩展 `worked_example`：示例解决的是“怎么落地”，不是“为什么这个概念有必要出现”。

### 决策 2：第一版复用 `supplement` contribution role

选择：

- 不扩展 `ContributionRole`、结构化响应 schema、通用策略 prompt 的 allowed role 文案和 role 归一化。
- 概念动机策略 prompt 要求 fragment 使用现有 `contribution_role="supplement"`。
- section contribution 适配层按现有 supplement 路径保留该 fragment；composer 通过 `strategy_name="concept_motivation"`、策略 description 和 integration hint 识别其前置动机语义。

原因：

- 当前插入正文的非主线策略大多已经通过 `supplement` 运作，概念动机第一版没有独立渲染、统计或 UI 消费需求。
- 策略名本身已经携带足够强的语义，能和 integration hint 一起告诉 composer 这类内容应作为概念前置导入处理。
- 避免为了一个融合位置偏好扩大 schema、受控枚举、prompt allowed values、role normalization 和历史产物兼容范围。

备选方案：

- 新增 `motivation` role：机器语义更明确，但需要扩展枚举、schema、prompt、归一化和测试；第一版收益不足。
- 新增 `placement_hint` 字段：更精细，但会扩大 schema、composer 和测试范围。
- 用 `content_type` 自由文本表达：对 LLM-B 不稳定，也不适合机器校验。

### 决策 3：prompt 采用“问题-局限-作用-回扣”的动机骨架

选择：

概念动机 prompt 应要求每个 fragment 围绕一个核心概念，覆盖以下动作：

1. 说明这个概念主要为了解决什么问题而提出。
2. 说明没有这个概念时，已有说法、变量、直觉或方法会在哪里变得模糊、啰嗦、难以判断或难以统一。
3. 说明新概念如何压缩、区分、统一、命名或组织关键结构。
4. 回到当前 period，说明本节引入它是为了支撑后续哪条推导、例题、公式、判断或方法。

同时应要求：

- 可以引入材料之外的学科背景、典型问题、概念发展逻辑和必要补充知识。
- 额外内容必须服务当前 period 的主线概念和学习目标。
- 不要把动机段落写成正式定义、完整推导、长篇历史介绍或 worked example。
- 不要重复 statement baseline 已经覆盖的定义、推导和主体解释。

原因：

- 学生困惑往往不是“不知道定义”，而是“不知道为什么要定义这个东西”。动机骨架让定义变成自然出现的工具。
- 明确允许材料外背景，能避免策略被原始教学材料困住，提升解释的教学丰富度。
- 不在 prompt 中单列历史事实动机限制，保留 LLM 根据概念和学科背景做取舍的自由。

备选方案：

- 只写“请说明学习动机”：更灵活，但输出容易变成泛泛鼓励或课程重要性介绍。
- 强制所有动机都从日常例子开始：生动但不稳定，且不适合高度理论化内容。
- 强制所有动机都追溯历史背景：可能过长，也不一定服务当前材料主线。

### 决策 4：复用普通 fragment schema，不新增结构化载荷

选择：

- 继续使用 `LLMStrategyFragmentResponse` 和 `StrategyFragment`。
- prompt 要求模型返回 `section_id`、`contribution_role="supplement"`、`content` 和 provenance。
- 动机结构由 Markdown content 表达。

原因：

- 概念动机最终进入正文融合，composer 需要的是可读内容、section 绑定、角色和来源，不需要专门字段。
- 新增 payload 会增加 viewer 和落盘 schema 复杂度，但第一版没有稳定消费方。
- 普通 schema 已覆盖该策略的关键字段。
- 不新增 role 能让第一版实现保持在新增策略、prompt 与 composer 提示的范围内。

备选方案：

- 新增 `ConceptMotivationPayload` 表达问题、局限、作用和回扣：机器可读性更强，但当前没有独立渲染或交互需求。
- 使用 raw material explanation 层生成：会偏材料解释，不适合参与 System A 的自动策略编排。

### 决策 5：新增 LLM operation name，但不强制新增 route chain 配置

新增策略会触发与现有普通策略一致的 operation name：

- `strategy_execution_text_concept_motivation`
- `strategy_execution_vision_concept_motivation`

实现时必须检查：

- `config/llm_route_chains.yaml` 是否需要为本地环境显式配置上述 operation。
- `config/llm_route_chains.example.yaml` 是否需要同步展示示例路由。

如果当前配置支持按 `model_role` 或默认链路兜底，则不强制新增配置项；但实现任务必须记录检查结果，避免策略上线后找不到合适模型路由。

备选方案：

- 复用其他策略 operation：会混淆缓存、路由和观测语义，不推荐。
- 强制所有环境新增显式路由：可观察性更强，但会增加配置维护负担。

## Risks / Trade-offs

- [Risk] 概念动机与 `statement` 重复定义。→ Mitigation: prompt 明确只解释“为什么需要这个概念”，并要求读取 statement baseline 后避免重复定义、推导和主体解释。
- [Risk] 概念动机与 `intuitive_explanation` 混淆。→ Mitigation: description 和 applicability hint 区分“提出动机”与“直观图景”；动机策略关注问题、局限和概念作用。
- [Risk] 概念动机变成泛泛重要性介绍。→ Mitigation: prompt 使用“概念为了解决什么问题而提出”的骨架，避免空泛地说“很重要”。
- [Risk] 额外背景发散过远。→ Mitigation: prompt 要求所有补充背景服务当前 period 的主线概念和学习目标，并回扣当前材料。
- [Risk] 复用 `supplement` 可能让 composer 忽略概念动机的前置位置。→ Mitigation: 在策略 integration hint 和 composer prompt 中明确 `concept_motivation` supplement 应优先放在正式定义、主体解释、例题或推导之前。
- [Risk] 新策略增加 LLM 调用成本。→ Mitigation: 不设为 mandatory，由 LLM-A 根据适用性选择；不适用时允许空结果。
- [Risk] operation route 未配置导致运行失败或走错模型。→ Mitigation: 实现任务中检查本地与 example route chain，必要时补充显式路由或测试默认兜底。

## Migration Plan

1. 新增 `ConceptMotivationStrategy` 并注册到默认策略注册表。
2. 编写策略 description、applicability hint、integration hint 和 task instruction，其中 integration hint 明确该 supplement 适合放在概念正式解释之前。
3. 确保策略使用普通 fragment schema、默认正文融合模式和 `contribution_role="supplement"`。
4. 更新 section composer prompt 或相关融合提示，使其识别 `strategy_name="concept_motivation"` 的前置动机语义。
5. 补充 prompt / registry / fragment 构造 / composition 相关单元测试。
6. 检查 LLM route chain 配置对新增 operation name 的覆盖情况。
7. 运行 assembly 相关回归测试，确认现有策略、composition、provenance 和 interactive blocks 不受影响。

回滚策略：

- 若概念动机输出质量不稳定，可从默认策略注册表移除该策略；已生成产物仍是普通 strategy fragment，不需要 schema 迁移。
- 若 supplement 前置融合效果不稳定，可后续另提变更新增 `motivation` role 或更通用的 placement hint；当前产物仍是普通 supplement fragment，不需要 schema 迁移。
- 若 route 配置存在问题，可临时让新增 operation 走默认 text/vision 路由或显式补充 route chain。

## Open Questions

当前无开放问题。后续如果希望 viewer 对“为什么引入这个概念”做可折叠导读、概念谱系或历史背景侧栏，应另提变更，因为那会从正文融合能力扩展到前端交互能力。
