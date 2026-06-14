## Context

当前 assembly 的 `plan_strategies_with_llm()` 会把所有 period brief 拼接成一次 `strategy_orchestration` prompt，再由同一个结构化响应同时承载：

- 默认启用 `single_period` 策略的 period 级排除项。
- optional `single_period` 策略的 period 级启用项。
- `all_periods` 策略的全局启用列表。

这与系统近期的 period 级产物方向不一致：`period_summary`、`period_section_plan`、策略执行和 section composition 都已经按 period 建模。整课一次编排会增加单次上下文噪声，也会让某个 period 的策略例外判断难以独立缓存、重试和追踪。

本变更新增两个 LLM operation_name：

- `period_strategy_orchestration`：每个 period 调用一次，判断该 period 的 `single_period` 策略排除项和 optional 启用项。
- `global_strategy_orchestration`：整课调用一次，只判断 `all_periods` 策略是否执行。

两个 operation 都需要同步写入 `config/llm_route_chains.yaml` 和 `config/llm_route_chains.example.yaml`，并路由到 OpenAI `gpt-5.5`。旧 `strategy_orchestration` 不再作为新流程主调用入口。

本变更不涉及前端页面、交互、样式、路由、可视化或用户操作流程，因此不需要浏览器验证。

## Goals / Non-Goals

**Goals:**

- 将默认启用和 optional 的 `single_period` 策略编排改为逐 period 调用。
- period 级编排可以并发执行，并发数沿用现有 `settings.llm_max_parallel_calls` 配置。
- 将 `all_periods` 策略判断拆成独立全局调用，避免混入 period 级 schema。
- 保留现有默认全 period 分配语义：代码先生成默认计划，LLM 只声明例外。
- 保留对无效排除、无效启用、强制基线排除和未知 period/策略的保守忽略逻辑。
- 为新 operation 配置 GPT-5.5 路由，并保持示例配置同步。
- 让日志、缓存 payload 和测试能区分 period 级编排与全局编排。

**Non-Goals:**

- 不改变单个教学策略的生成 prompt。
- 不改变 section composition 或 viewer 展示规则。
- 不引入成本预算器或按 token 动态跳过 period 策略。
- 不改变 `StrategyPlan` 对下游执行节点暴露的核心字段语义。
- 不为历史缓存做迁移；prompt、schema 和 operation_name 变化后自然产生新缓存。

## Decisions

### Decision 1: period 编排每次只输入一个 period 的 brief

`plan_strategies_with_llm()` 应遍历 `build_period_briefs(content_core)` 的结果，并为每个 period 构造独立 prompt。period prompt 只包含当前 period 的 brief、默认启用 single-period 策略目录和 optional single-period 策略目录。

这样可以让模型只回答“这个 period 上哪些默认策略不适合、哪些 optional 策略需要启用”，避免整课上下文把判断扩散成课程级偏好。

备选方案是保留整课 prompt，但要求模型逐 period 分析。该方案改动小，但无法解决单次上下文噪声、单 period 重试和追踪粒度问题。

### Decision 2: period 编排通过现有并发工具执行

period 级编排任务之间没有共享写入依赖，应通过现有 `providers.parallel.run_parallel()` 并发执行，最大并发数沿用 `settings.llm_max_parallel_calls`。实现不新增专用并发配置，避免让同一类 LLM 并发限制分裂成多套开关。

并发 worker 只负责调用当前 period 的编排模型并返回结构化响应；主线程统一归一化和合并结果，避免并发阶段直接修改 `StrategyPlan` 或共享列表。

备选方案是串行执行所有 period 编排。该方案实现更直接，但 period 数量增加时会明显拉长 assembly 时间，且项目已有 `run_parallel()` 与 `llm_max_parallel_calls` 可复用。

### Decision 3: 全局策略使用独立 schema 和 operation

`all_periods` 策略不属于单 period 例外判断，应使用独立的 `global_strategy_orchestration` 调用。该 prompt 可以继续读取整课 period brief 列表和全局策略目录，但结构化输出只需要 `global_strategy_names`。

备选方案是在每个 period 编排响应里顺带返回全局策略，再由代码合并。该方案会让全局策略被重复判断，并增加去重与冲突解释成本。

### Decision 4: 下游仍消费同一个 `StrategyPlan`

拆分 LLM 调用不应要求 `execute_strategies()` 改变消费方式。实现应在编排阶段汇总所有 period 级响应，并复用或扩展现有归一化逻辑，最终仍返回：

- `period_strategy_map`
- `global_strategy_names`
- `period_exclusions`
- `period_inclusions`

这样可以把变更限制在编排模块、prompt/schema 和路由配置内。

### Decision 5: 新 operation_name 显式登记并路由 GPT-5.5

配置文件应新增：

- `period_strategy_orchestration`
  - 调用画像：中频，每个 period 约 1 次，中等 token。
  - 路由：`provider: openai`, `model: gpt-5.5`。
- `global_strategy_orchestration`
  - 调用画像：低频，整课约 1 次，中到大 token。
  - 路由：`provider: openai`, `model: gpt-5.5`。

旧 `strategy_orchestration` 路由必须从 `config/llm_route_chains.yaml` 和 `config/llm_route_chains.example.yaml` 中彻底删除，不保留历史兼容路由或注释。实现完成后代码中也不得再以 `strategy_orchestration` 作为编排流程的 operation_name。

### Decision 6: 保守校验规则继续由代码兜底

period 级响应仍必须经过归一化校验。只有 period 存在、策略存在、策略作用域匹配、reason 非空且不违反强制基线规则的排除或启用才生效。全局响应也必须校验策略存在且 `input_scope == "all_periods"`。

该决策延续现有“代码保证默认计划，LLM 只负责例外”的安全边界。

## Risks / Trade-offs

- [Risk] LLM 调用次数增加，运行时间可能变长。→ Mitigation：单次 prompt 缩小到一个 period，并通过现有 `run_parallel()` 和 `settings.llm_max_parallel_calls` 并发执行 period 级任务。
- [Risk] 新 operation_name 导致历史缓存不命中。→ Mitigation：这是预期行为，避免复用旧整课 schema 响应。
- [Risk] 全局策略调用在没有全局策略注册时产生无意义成本。→ Mitigation：当全局策略目录为空时直接返回空列表，不调用 LLM。
- [Risk] period 级模型可能对每个 period 产生风格不一致的理由。→ Mitigation：prompt 使用统一策略目录和固定结构化 schema，归一化只保留机器可用结果。
- [Risk] 旧 `strategy_orchestration` 路由残留造成配置认知负担。→ Mitigation：本变更要求彻底删除旧路由项，并用检查任务确认代码和两个配置文件均不再使用旧 operation_name。

## Migration Plan

1. 新增 period 级和全局级 prompt/schema。
2. 改造 `plan_strategies_with_llm()`，通过现有并发工具按 `settings.llm_max_parallel_calls` 并发执行 period 级调用，并汇总为现有 `StrategyPlan`。
3. 同步更新两个路由配置文件，将新 operation 指向 GPT-5.5。
4. 更新单元测试覆盖 period 级调用次数、全局调用分离和保守归一化。
5. 运行相关测试和 OpenSpec 校验。

回滚时可恢复旧 `strategy_orchestration` prompt 和一次性调用逻辑，并恢复旧路由项。

## Open Questions

- 无。
