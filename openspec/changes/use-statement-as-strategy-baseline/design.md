## Context

当前 assembly 链路先由 LLM-A 为每个 period 选择策略，再把 single-period 策略作为一批并行任务执行。由于每个策略都直接读取 period 摘要、chunk 摘要、课件和原始字幕，`intuitive_explanation`、`multi_perspective`、`rhetorical_question`、`faq`、`quiz` 等策略容易重新解释 `statement` 已经覆盖的定义、推导和主线内容。

系统已有 LLM-B / section composer 负责最终结构融合和轻度去重，但如果重复在策略生成阶段已经形成，后续 composer 只能被动删改，既浪费模型调用，也会模糊策略职责。本变更把 `statement` 固定为所有 period 的 baseline，让其他策略在生成前看到该 baseline，并要求它们提供互补内容。

本变更只影响 System A assembly 的策略编排、策略执行上下文和 prompt，不涉及前端页面、用户交互或浏览器流程，因此无需浏览器验证。验证重点在单元测试和 prompt 行为约束。

## Goals / Non-Goals

**Goals:**

- 保证每个 period 都执行 `statement`，作为该 period 的基础正文。
- 让非 `statement` single-period 策略读取同一 period 的 statement 片段，并避免重复 statement 已覆盖的主线解释。
- 保持非 `statement` 策略之间并行执行，避免第一版引入复杂串行流水线。
- 保持 FAQ、Quiz 等交互型策略的输出形态和 composition 行为不变。
- 保持现有 LLM operation_name 不变，避免不必要的路由迁移。

**Non-Goals:**

- 不实现其他策略之间的累积上下文，例如 `intuitive_explanation -> multi_perspective -> faq` 的链式依赖。
- 不新增 coverage summary 生成模型或专门的去重 LLM 调用。
- 不改变 LLM-A 对非 mandatory 策略的选择职责。
- 不改变最终 viewer API、前端 DTO 或已落盘学习材料格式。
- 不让非 `statement` 策略因为 baseline 存在而完全禁止引用主线概念；它们可以简短承接必要概念，但不得重写主线。

## Decisions

### Decision 1: `statement` 作为 mandatory baseline，而不是交给 LLM-A 自行选择

`statement` 必须出现在每个 period 的 single-period 策略集合中，并且在执行顺序上先于其他策略。实现上可复用或调整现有 mandatory period strategy 机制，让 `statement` 在策略计划清洗阶段被补齐到每个 period。

备选方案是只在执行层临时追加 `statement`，不改变 `strategy_plan`。该方案会让计划对象和实际执行不一致，调试时难以解释为什么最终多出 statement。因此更推荐在策略计划归一化阶段明确补齐，让后续日志、测试和产物顺序都可观察。

### Decision 2: 执行层拆成两阶段，但非 `statement` 策略仍并行

single-period 策略执行拆成：

1. 为所有 period 构建 `statement` 任务，并按现有 `llm_max_parallel_calls` 并行执行。
2. 按 period 收集 statement fragments，构建带 baseline 的上下文。
3. 为每个 period 的其他策略构建任务，并继续按现有并行工具执行。

这样每个 period 的其他策略都能看到 statement baseline，同时避免把所有策略串成固定流水线。该方案的主要代价是多一个同步点：非 `statement` 策略必须等所有 statement 任务完成后再开始。考虑到 `statement` 是核心正文，这个同步点可接受，并且仍保留跨 period 并行。

备选方案是按 period 串行执行：每个 period 内先 statement 再其他策略，但 period 间并行。该方案实现上容易和现有任务排序、错误归并逻辑交织，且不一定比两阶段更清楚。第一版采用全局两阶段更直观。

### Decision 3: baseline 进入 `SinglePeriodStrategyContext`

在 `SinglePeriodStrategyContext` 增加 statement baseline 字段，例如 `baseline_fragments` 或等价结构，存放同一 period 已生成的 statement 片段。prompt 渲染层负责把 baseline 以紧凑文本形式展示给非 `statement` 策略。

`statement` 自身执行时 baseline 为空；非 `statement` 策略执行时 baseline 必须来自同一 period 的 statement 结果。该字段不进入最终学习材料 schema，不改变 viewer DTO。

备选方案是在执行器中拼接额外 prompt 文本，不改上下文模型。该方案短期改动小，但会绕开已有 `build_strategy_execution_prompt()`、FAQ prompt 和 Quiz prompt 的统一渲染边界，后续难以测试。将 baseline 纳入上下文模型更清晰。

### Decision 4: prompt 约束强调“互补”而不是“完全不许重复”

非 `statement` 策略 prompt 应明确说明：

- statement 已覆盖基础正文和主线解释。
- 当前策略需要贡献自身独有的教学价值，例如直观图景、边界条件、误区辨析、问题引导、练习检查。
- 可以简短承接 statement 中的必要概念，但不得重复定义、推导、段落结构或整段解释。
- 如果当前策略无法提供明显互补价值，可以返回空 fragments。

这样避免模型为了“不重复”而过度避让、输出变薄或跑偏。

### Decision 5: LLM operation_name 不新增、不重命名

本变更不会新增 LLM 调用层，也不重命名现有 operation_name。仍使用：

- `strategy_orchestration`
- `strategy_execution_text_statement`
- `strategy_execution_vision_statement`
- `strategy_execution_text_<strategy_name>`
- `strategy_execution_vision_<strategy_name>`

执行顺序变化会改变非 `statement` 策略的 prompt 输入，因此缓存键应自然包含 baseline 渲染内容。无需新增 `config/llm_route_chains.yaml` 或 `config/llm_route_chains.example.yaml` 路由项，但实现任务必须检查并记录这一点。

## Risks / Trade-offs

- [Risk] 生成延迟增加。→ Mitigation: 只增加一个 statement 同步点，statement 和非 statement 两个阶段内部都继续使用现有并行上限。
- [Risk] statement 失败会阻断更多策略。→ Mitigation: `statement` 是核心策略，失败应继续按核心失败处理，而不是降级跳过；这比让其他策略基于缺失 baseline 生成更可控。
- [Risk] baseline prompt 过长导致非 statement 策略成本上升。→ Mitigation: 第一版只注入同一 period 的 statement fragments；若真实产物过长，后续可增加裁剪或 coverage summary，但不在第一版引入额外模型调用。
- [Risk] 非 statement 策略过度避让导致内容贫乏。→ Mitigation: prompt 使用“互补”约束，而不是绝对禁止承接主线概念；测试检查 prompt 文案同时包含避免重复和允许必要承接。
- [Risk] mandatory statement 改变 LLM-A 原本对低信息 period 的策略稀疏性。→ Mitigation: `statement` 策略自身仍可在不适用时返回空 fragments；后续可结合低信息 period 过滤另行优化。

## Migration Plan

1. 在策略计划归一化阶段确保每个 period 都包含 `statement` 且排序在最前。
2. 扩展 `SinglePeriodStrategyContext`，支持携带同一 period 的 statement baseline fragments。
3. 将 single-period 策略执行拆为 statement 阶段和非 statement 阶段，并复用现有并行、排序、失败处理与 provenance 规范化逻辑。
4. 更新普通策略、FAQ 和 Quiz prompt，把 baseline 渲染到非 `statement` 策略上下文，并加入互补和避免重复约束。
5. 补充单元测试并检查 LLM route chain 配置无需新增项。
6. 回滚时可恢复 mandatory statement 配置、两阶段执行逻辑和 baseline prompt 渲染；产物格式没有迁移负担。

## Open Questions

当前无开放问题。后续如仍出现非 `statement` 策略之间互相重复，可另提变更引入轻量 coverage 累积上下文。
