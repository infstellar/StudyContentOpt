## Context

当前 assembly 链路默认把 `within_period` 策略片段全部交给 LLM-B 做正文融合。这个模型适合 `statement`、`multi_perspective`、`rhetorical_question` 等主线阅读内容，但不适合 quiz：quiz 的价值在于让用户先作答、再看到反馈，答案和解析如果被融合进主正文，会破坏练习体验。

系统已经具备与本次变更相关的基础设施：

- `StrategyFragment` 已有 `structured_payload`，FAQ 已经验证过“结构化交互载荷 + 兼容 Markdown content”的模式。
- fragment 已经有 `cite_id`、`source_subtitle_ids`、`source_slide_ids` 和来源快照，可复用 citation source/provenance 链路。
- viewer 已经能在 cite 详情中消费结构化 FAQ，但 period 内还没有面向 quiz 的一等交互块承载位。

本次只设计并实现 quiz；FAQ 不在本次迁移范围内。但融合参与模式和 viewer 交互块接口应保持通用，避免未来 FAQ 退出正文融合时需要再次重构。

## Goals / Non-Goals

**Goals:**

- 新增 `quiz` 策略，用于生成快速理解检查，而不是长时间综合解题。
- 建立 quiz 结构化载荷，支持一个练习卡包含 1 到 4 个可独立作答的小问。
- 第一版仅支持单选题，降低前端交互、结构化输出和测试复杂度。
- 让 quiz 片段跳过正文融合，并在 viewer 的 period 阅读流中以交互卡片展示。
- quiz 继续拥有 cite/provenance，可追溯题目依据的原字幕和 PPT。
- 为未来 FAQ 迁移到 period interactive block 或退出正文融合保留通用接口。

**Non-Goals:**

- 不实现 problem/作业题/复杂解题系统。
- 不支持简答题自动评分、多选题、填空题或题库管理。
- 不强制规定 quiz 小问必须遵循固定的递进认知结构。
- 不在本次变更中迁移 FAQ 的展示方式或融合策略。
- 不在本次讨论中最终确定 quiz 兼容 `content` 的具体呈现细节。
- 不在本次讨论中最终确定 LLM-A 何时选择 quiz 的编排策略细则。

## Decisions

### 决策 1：quiz 是独立策略，不是 FAQ 或 problem 的变体

选择：

- 新增 `QuizStrategy`，策略名为 `quiz`。
- quiz 定位为 period 内快速理解检查，用户应能在短时间内读懂并完成。
- problem/长题、综合推导和作业式训练不纳入本次能力。

原因：

- FAQ 回答“哪里容易困惑”，quiz 检查“我是否已经掌握当前理解点”，二者学习行为不同。
- problem 往往需要较长推导、评分和解题过程管理，会显著扩大范围。

备选方案：

- 把 quiz 做成 FAQ 的特殊字段：短期复用较多，但会模糊“答疑”和“作答反馈”的产品语义。
- 一次性支持 problem：功能更完整，但会引入题型、评分和学习状态管理复杂度。

### 决策 2：一个 quiz fragment 对应一个 period 内练习卡

选择：

- 一个 `quiz` fragment 表示一个练习卡。
- 一个练习卡包含 1 到 4 个小问。
- 每个小问可独立作答，并独立展示提示、正确答案和解析。
- 小问之间是否递进由 LLM 自主判断，不写死固定结构。

原因：

- 练习卡是 period 内的学习动作，按卡片组织比把每个小问拆成 fragment 更符合阅读节奏。
- 1 到 4 个小问可以限制卡片体量，避免 quiz 抢占正文阅读。
- 不规定递进模板，可以让 LLM 根据 period 的真实内容决定是概念识别、误区辨析还是轻量应用。

备选方案：

- 一小问一个 fragment：cite/provenance 粒度更细，但 viewer 会出现过多零碎卡片。
- 固定递进结构：输出更可控，但容易让不适合递进的问题被硬套模板。

### 决策 3：引入通用融合参与模式

选择：

- 为策略或策略片段增加融合参与模式，至少区分：
  - `compose_into_article`：进入 LLM-B 正文融合，作为主线阅读内容。
  - `preserve_as_interactive_block`：跳过正文融合，作为 period 内交互块展示。
- 现有策略默认保持 `compose_into_article`。
- quiz 使用 `preserve_as_interactive_block`。

原因：

- `output_placement = within_period` 只说明位置，不说明是否应被 LLM-B 改写和融合。
- quiz 的答案/解析不能进入主正文融合，单独硬编码过滤 quiz 会让未来 FAQ 等策略迁移成本更高。

备选方案：

- 在 composition 中写死跳过 `strategy_name == "quiz"`：实现最小，但缺少可扩展语义。
- 把 quiz 伪装成普通 section：前端简单，但无法表达作答状态、提示和反馈。

### 决策 4：viewer 新增 period interactive blocks

选择：

- 在 viewer 的 period DTO 中新增交互块列表，第一版承载 quiz。
- interactive block 以 `kind` 或等价判别字段区分具体组件类型。
- quiz block 从 quiz fragment 派生，保留 fragment 的 `cite_id`、structured payload 和 provenance。

原因：

- quiz 是 period 阅读流中的一等学习动作，不应只隐藏在 cite 弹窗中。
- 交互块接口可以为未来 FAQ accordion、练习组或其他 companion 型策略提供承载位置。

备选方案：

- 只在 cite companion 中渲染 quiz：改动小，但 quiz 入口太弱，不像 period 内练习。
- 把 quiz 混入 `sections[]`：会让 Markdown section 和交互组件职责混杂。

### 决策 5：继续复用 cite/provenance 链路

选择：

- quiz fragment 仍参与 cite id 分配。
- quiz block 仍可透传 citation source、字幕来源和 PPT 来源。
- 用户可从练习卡查看题目依据的原始资料。

原因：

- quiz 题目需要可追溯，否则用户无法判断题目是否忠实于课程材料。
- 复用现有 fragment provenance 可以避免新增一条平行来源链路。

备选方案：

- quiz 不分配 cite id：数据模型更轻，但会失去来源一致性和调试能力。

## Risks / Trade-offs

- [策略模型变复杂] → 用少量枚举表达融合参与模式，现有策略默认值保持不变。
- [quiz 答案泄露到正文] → quiz 片段跳过正文融合，结构化载荷中的答案和解析只由交互组件展示。
- [LLM 输出题目过长或过难] → prompt 和 schema 限制为快速理解检查、1 到 4 个小问、第一版单选题。
- [interactive block 与 citation source 数据重复] → 以 fragment/cite_id 为中心派生 viewer DTO，避免创建独立旁路数据源。
- [未来 FAQ 迁移过早耦合] → 本次只保留通用接口，不修改 FAQ 当前行为。

## Migration Plan

1. 扩展策略模型与注册表，增加 quiz 策略和融合参与模式默认值。
2. 扩展 quiz 结构化 schema 与 `StrategyFragment.structured_payload` 联合类型。
3. 调整 composition 输入选择，仅将 `compose_into_article` 片段交给 LLM-B。
4. 为 viewer period 增加 interactive block DTO，并从 quiz fragment 构造 quiz block。
5. 前端新增 quiz 卡片组件，并在 period 阅读流中渲染 interactive blocks。
6. 补充后端和前端测试，覆盖 quiz 不进入正文融合、结构化载荷透传、作答反馈和 provenance 展示。

回滚策略：

- 若 quiz 策略输出不稳定，可从默认策略注册表中移除 `QuizStrategy`，保留数据模型扩展。
- 若前端 quiz 卡片渲染出现问题，可临时隐藏 `interactive_blocks`，不影响现有正文 section 展示。
- 若融合参与模式引发兼容问题，可让所有非 quiz 策略继续使用默认 `compose_into_article` 路径。

## Open Questions

- quiz 的兼容 `content` 应如何呈现：只包含题干和选项，还是完全作为调试/回退文本使用？
- LLM-A 何时选择 quiz：是否由编排器自主判断，还是后续引入更明确的适用性阈值？
