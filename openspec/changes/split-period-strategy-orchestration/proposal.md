## Why

当前 `strategy_orchestration` 仍以整课为单位一次性读取所有 period brief，让模型同时判断每个 period 的策略例外和全局策略。这会让单个 period 的判断被整课上下文稀释，也让缓存、追踪和路由统计难以区分 period 级决策与全局决策。

随着 `period_summary`、`period_section_plan`、策略执行和 section composition 都逐渐转向 period 级处理，策略编排也应拆成逐 period 的单 period 策略编排，并由 GPT-5.5 负责更稳定的结构化决策。

## What Changes

- 将默认启用的 `single_period` 策略编排改为逐 period 调用：每次只判断一个 period 的排除项和 optional 策略启用项。
- 将全局 `all_periods` 策略判断从 period 编排中拆出，保留整课级调用，但只负责 `global_strategy_names`。
- period 级策略编排可以并发执行，并发数沿用现有 `llm_max_parallel_calls` 配置，不新增专用并发开关。
- 新增或重命名 LLM operation_name：
  - `period_strategy_orchestration`：每个 period 调用一次，负责 single-period 策略例外判断。
  - `global_strategy_orchestration`：整课调用一次，负责 all-periods 策略判断。
- 将上述两个 operation 的路由配置为 OpenAI `gpt-5.5`，并同步更新 `config/llm_route_chains.yaml` 与 `config/llm_route_chains.example.yaml`。
- 彻底删除旧 `strategy_orchestration` 路由项，不保留历史兼容路由或注释。
- 保留现有默认全 period 策略分配语义：代码先生成默认计划，LLM 只声明带理由的排除项或 optional 启用项。
- 保留对无效、无理由、未知 period/策略和强制基线策略排除的保守忽略逻辑。
- 更新 prompt、结构化输出 schema、缓存 payload、日志字段和测试，使 period 级与全局编排职责清晰分离。

## Capabilities

### New Capabilities

- `strategy-period-orchestration`: 约束策略编排必须以 period 级判断默认/optional single-period 策略例外，并将 all-periods 策略判断拆成独立全局编排调用。

### Modified Capabilities

- 无。

## Impact

- 影响 system A assembly 阶段的策略编排实现：
  - `src/study_content_opt/system_a/graphs/assembly/orchestration.py`
  - `src/study_content_opt/system_a/graphs/assembly/prompts.py`
  - `src/study_content_opt/system_a/graphs/assembly/schemas.py`
  - 相关模型、测试与日志。
- 影响 LLM 路由配置：
  - `config/llm_route_chains.yaml`
  - `config/llm_route_chains.example.yaml`
- LLM 调用数量会从整课一次 `strategy_orchestration` 增加为每个 period 一次 `period_strategy_orchestration`，另加一次可选的 `global_strategy_orchestration`；period 级调用可按现有并发配置执行，单次上下文更小，缓存粒度和失败定位更清晰。
- 旧的 `strategy_orchestration` operation_name 将不再作为新编排流程调用入口，且对应路由项必须从主配置与示例配置中删除。
