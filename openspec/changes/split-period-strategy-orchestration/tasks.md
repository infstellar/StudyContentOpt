## 1. Schema 与 Prompt 拆分

- [x] 1.1 新增 period 级策略编排结构化输出 schema，只包含当前 period 的 `period_exclusions` 与 `period_inclusions`。
- [x] 1.2 新增全局策略编排结构化输出 schema，只包含 `global_strategy_names`。
- [x] 1.3 拆分 `build_orchestration_prompt()`，新增 period 级 prompt 构造函数，输入为单个 period brief、默认 single-period 策略目录和 optional single-period 策略目录。
- [x] 1.4 新增全局策略 prompt 构造函数，输入为整课 period brief 列表和 all-periods 策略目录。
- [x] 1.5 更新结构化输出示例，分别覆盖 period 级 exclusions/inclusions 和全局 global strategy 输出。

## 2. 编排流程改造

- [x] 2.1 改造 `plan_strategies_with_llm()`，遍历 period brief 并为每个 period 调用 `period_strategy_orchestration`。
- [x] 2.2 使用现有 `providers.parallel.run_parallel()` 并发执行 period 级编排任务，并发数沿用 `settings.llm_max_parallel_calls`。
- [x] 2.3 确保 worker 只返回当前 period 的编排响应，最终由主线程统一归一化和合并，避免并发阶段修改共享策略计划。
- [x] 2.4 确保 period 级响应中跨 period 的输出被忽略，不得影响其他 period 的策略计划。
- [x] 2.5 新增全局策略编排分支，仅当注册表存在 `all_periods` 策略时调用 `global_strategy_orchestration`。
- [x] 2.6 将所有 period 级响应和全局响应汇总为现有 `StrategyPlan`，保持下游 `execute_strategies()` 核心消费方式不变。
- [x] 2.7 保留并复用现有默认全分配、强制基线排序、无效排除忽略和 optional 启用校验逻辑。
- [x] 2.8 更新日志与缓存 payload，使 period 级调用记录包含当前 `period_id`，全局调用记录不混入 period 级响应字段。

## 3. 路由配置

- [x] 3.1 在 `config/llm_route_chains.yaml` 中新增或改写 `period_strategy_orchestration`，并配置为 `provider: openai`、`model: gpt-5.5`。
- [x] 3.2 在 `config/llm_route_chains.yaml` 中新增或改写 `global_strategy_orchestration`，并配置为 `provider: openai`、`model: gpt-5.5`。
- [x] 3.3 同步更新 `config/llm_route_chains.example.yaml` 中的两个 operation 路由和调用画像注释。
- [x] 3.4 从 `config/llm_route_chains.yaml` 和 `config/llm_route_chains.example.yaml` 中彻底删除旧 `strategy_orchestration` 路由项，不保留历史兼容路由或注释。
- [x] 3.5 检查代码中不再以 `strategy_orchestration` 作为编排流程的 operation_name；若仍有引用，必须改为拆分后的 operation 或说明非调用性历史文本。

## 4. 测试

- [x] 4.1 增加或更新 orchestration 单元测试，验证多个 period 会触发多个 `period_strategy_orchestration` 调用。
- [x] 4.2 增加或更新 orchestration 单元测试，验证 period 级编排通过 `run_parallel()` 执行并使用 `settings.llm_max_parallel_calls` 作为最大并发数。
- [x] 4.3 增加测试覆盖 period 级响应包含其他 period id 时会被忽略。
- [x] 4.4 增加测试覆盖没有 `all_periods` 策略时跳过全局 LLM 调用。
- [x] 4.5 增加测试覆盖存在 `all_periods` 策略时只由 `global_strategy_orchestration` 决定 `global_strategy_names`。
- [x] 4.6 增加测试覆盖无效排除、强制基线排除和无理由 optional 启用仍按保守规则忽略。
- [x] 4.7 增加配置或静态检查测试，确认两个路由配置文件不再包含旧 `strategy_orchestration` 路由项。

## 5. 验证

- [x] 5.1 运行与 assembly orchestration 相关的单元测试。
- [x] 5.2 运行 `openspec status --change split-period-strategy-orchestration`，确认 proposal、design、specs、tasks 均处于完成状态。
- [x] 5.3 运行项目可用的 OpenSpec 校验命令，确认 `strategy-period-orchestration` spec delta 格式有效。
- [x] 5.4 确认本变更不涉及前端页面、交互、样式、路由、可视化或用户操作流程，因此无需浏览器验证。
