## Why

当前 `orchestrate_strategies` 让 LLM-A 直接决定每个 period 分配哪些策略，结果缺少可解释的分配理由，并且容易出现看起来随机、过少或与预期不一致的策略覆盖。我们希望把默认行为改为稳定可预测：没有特殊情况时，所有默认启用的自动 single-period 策略都分配到所有 period，LLM 只负责指出需要排除的例外并给出原因；少数默认关闭的可选策略则必须由 LLM 带理由主动启用。

## What Changes

- 将策略编排语义从“LLM 选择要执行的策略”调整为“系统默认全量分配默认策略，LLM 只声明需要排除的默认策略或需要启用的可选策略”。
- 默认把所有已注册、默认启用且可自动执行的 `single_period` 策略分配给每个 period，并继续保证 `statement` 等强制基线策略排序稳定。
- 支持 `faq` 这类默认关闭的 optional `single_period` 策略，由 LLM-A 在明确需要时通过 inclusion 启用并给出原因。
- 要求 LLM-A 对每个排除项给出结构化原因，避免不可解释的少分配。
- 要求 LLM-A 对每个可选策略启用项给出结构化原因，避免 optional 策略被随机加入。
- 如果 LLM-A 没有给出有效排除理由，系统保留默认分配。
- 在策略计划或相关诊断信息中保留排除与启用原因，便于排查为什么某个 period 缺少或额外包含某个策略。

## Capabilities

### New Capabilities

- `strategy-default-assignment`: 约束自动策略编排的默认全分配行为、optional 策略 opt-in 行为、LLM 例外排除/启用语义、原因记录和归一化兜底。

### Modified Capabilities

- 无。

## Impact

- 影响 system A assembly 阶段的策略编排 prompt、结构化输出 schema、策略计划归一化逻辑和相关测试。
- 可能增加默认策略执行数量，从而提高 LLM 调用成本；但可通过明确排除规则保留跳过寒暄、过渡或内容极少 period 的能力。
- `faq` 不再默认进入每个 period，只在 LLM-A 明确认为需要答疑补充时执行。
- 不改变最终 viewer API 的主要结构；若新增排除诊断字段，应保持向后兼容。
