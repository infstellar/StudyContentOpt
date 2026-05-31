## Context

当前 assembly 策略编排由 `strategy_orchestration` 调用 LLM-A，返回 `period_assignments` 和 `global_strategy_names`。归一化逻辑只过滤非法策略并补齐强制基线策略，因此普通策略是否覆盖某个 period 主要取决于 LLM-A 的一次性选择。这个模式会让结果缺少解释性：当某个 period 没有 `quiz` 或 `multi_perspective` 时，产物无法说明是内容不适合、模型漏选，还是随机偏好；当 `faq` 出现在每个 period 时，又容易生成重复正文价值不高的问答噪声。

本变更把决策边界前移到代码：系统先构造“所有默认启用的自动 single-period 策略覆盖所有 period”的默认计划，再让 LLM-A 返回带理由的排除项；默认关闭的 optional 策略则默认不进入计划，只有 LLM-A 返回带理由的启用项时才加入。这样可预测性由程序保证，LLM 负责判断例外并解释原因。

本变更不新增 LLM operation_name，继续使用 `strategy_orchestration`。实现时需要确认 `config/llm_route_chains.yaml` 和 `config/llm_route_chains.example.yaml` 中已有该 operation_name，无需新增路由键。

## Goals / Non-Goals

**Goals:**

- 默认把所有默认启用、可自动执行的 `single_period` 策略分配给每个 period。
- 让 LLM-A 只输出需要排除的 period-strategy 组合，并为每个排除项提供原因。
- 让 LLM-A 只在明确需要时输出 optional 策略启用项，并为每个启用项提供原因。
- 对无效、无理由或无法解析的排除项采取保守策略：保留默认分配。
- 对无效、无理由或无法解析的启用项采取保守策略：不加入 optional 策略。
- 保持 `statement` 等强制基线策略排序稳定，并避免 manual-only/on-demand 策略被自动分配。
- 在日志或 `StrategyPlan` 附属诊断中保留排除与启用原因，便于分析策略覆盖。

**Non-Goals:**

- 不改变单个策略的生成 prompt、composition prompt 或 viewer 展示规则。
- 不强制 FAQ/quiz 进入正文；它们仍按现有交互块规则处理。
- 不把所有策略都变成 optional；默认启用策略仍保持全 period 覆盖。
- 不新增新的 LLM 路由或 provider。
- 不做成本预算器或按 token 动态裁剪策略。

## Decisions

### Decision 1: 默认计划由代码生成

系统根据 `StrategyRegistry` 构造默认 period 策略列表：选择 `input_scope == "single_period"`、属于自动离线生成链路且 `automatic_assignment_enabled != False` 的策略，应用到每个 period。`statement` 等强制策略仍通过现有 mandatory 逻辑保证顺序。

备选方案是只强化 prompt，让 LLM 输出“全部策略，除非特殊情况”。该方案改动小，但仍把稳定性寄托在模型遵循指令上，无法消除随机少分配问题。

### Decision 2: LLM 输出从“分配列表”改为“排除列表”

`strategy_orchestration` 的结构化 schema 应从正向 `period_assignments` 语义调整为排除语义，例如 `period_exclusions`，每项包含 `period_id`、`strategy_name` 和 `reason`。归一化时先生成默认计划，再逐条应用有效排除。

为了降低实现风险，可以保留旧字段兼容读取，但新 prompt 和测试应以排除语义为准。

### Decision 3: Optional 策略通过 inclusion 主动启用

默认关闭但仍注册的 `single_period` 策略，例如 `faq`，不进入默认 period 策略计划。`strategy_orchestration` 可以返回 `period_inclusions`，每项包含 `period_id`、`strategy_name` 和 `reason`。归一化时只允许 `input_scope == "single_period"` 且 `automatic_assignment_enabled == False` 的策略通过 inclusion 加入对应 period。

这个决策保留了 LLM 对特殊答疑场景的判断能力，但不会让 FAQ 在所有 period 中默认产生重复问答。

### Decision 4: 排除与启用都必须可解释且保守生效

只有满足以下条件的排除项才能生效：period 存在、策略存在、策略是可自动 single-period 策略、策略不是强制基线策略、reason 非空且能说明内容过少/过渡/策略不适用等原因。否则记录 warning 并保留默认分配。

只有满足以下条件的启用项才能生效：period 存在、策略存在、策略是 optional single-period 策略、reason 非空且能说明答疑补充、误区澄清或其他明确需要。否则记录 warning 并保持 optional 策略不分配。

这个决策会让默认产物更丰富，也会让“为什么没跑某策略”有明确证据。

### Decision 5: 诊断信息优先走兼容字段

实现可以新增轻量模型保存排除和启用记录，也可以先通过 `generation_warnings` 或日志记录。若写入 `learning_material.json`，字段应向后兼容，避免破坏 viewer 读取。

## Risks / Trade-offs

- [Risk] 默认全分配会增加 LLM 调用量和生成时间。→ Mitigation：允许 LLM 对寒暄、过渡、内容极少 period 给出排除理由；后续可再引入成本预算。
- [Risk] LLM 可能过度排除。→ Mitigation：无效或理由不足的排除不生效，并用测试覆盖。
- [Risk] LLM 可能随意启用 optional 策略。→ Mitigation：只接受 optional 策略的带理由 inclusion，默认启用策略不能通过 inclusion 重复加入。
- [Risk] schema 调整影响历史缓存命中。→ Mitigation：继续使用 `strategy_orchestration` operation_name，但缓存输入 prompt/schema 变化后自然产生新缓存；不复用旧响应。
- [Risk] manual-only 策略被误纳入默认计划。→ Mitigation：默认策略集合必须来自自动离线策略注册信息，并用测试覆盖 on-demand/manual-only 不进入默认分配。
