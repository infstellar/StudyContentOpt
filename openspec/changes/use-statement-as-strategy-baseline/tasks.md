## 1. 策略计划归一化

- [x] 1.1 将 `statement` 配置为每个 period 的 mandatory single-period 策略，并确保归一化后的策略列表中只出现一次。
- [x] 1.2 确保 `statement` 在每个 period 的策略列表中排在其他 single-period 策略之前。
- [x] 1.3 增加策略计划归一化测试，覆盖 LLM-A 未选择 statement、已选择 statement 和重复选择 statement 的场景。

## 2. Baseline 上下文模型与 prompt

- [x] 2.1 扩展 `SinglePeriodStrategyContext`，增加同一 period 的 statement baseline 片段字段，并保持默认空值兼容现有调用。
- [x] 2.2 增加 baseline 渲染函数，将 statement fragments 以紧凑、可读、带策略标识的形式放入非 statement 策略 prompt。
- [x] 2.3 更新普通策略 prompt，要求非 statement 策略围绕 baseline 提供互补内容，避免重复 definition、推导、段落结构和主线解释。
- [x] 2.4 更新 FAQ 和 Quiz prompt，使问答与练习围绕 statement baseline 做澄清、误区辨析和理解检查，而不是重写正文。
- [x] 2.5 增加 prompt 单元测试，确认 statement 自身不携带 baseline，非 statement prompt 包含 baseline、互补要求、避免重复要求和允许必要承接的表述。

## 3. 两阶段策略执行

- [x] 3.1 重构 `execute_strategies()` 的 single-period 策略执行流程，先构建并并行执行所有 period 的 `statement` 任务。
- [x] 3.2 按 period 收集并归一化 statement fragments，再用这些 fragments 构建非 statement 策略上下文。
- [x] 3.3 保持非 statement 策略之间并行执行，不引入彼此输出依赖。
- [x] 3.4 复用现有 provenance 规范化、失败处理、结果排序和 section contribution 构建逻辑，确保最终 fragment 顺序稳定。
- [x] 3.5 增加执行层测试，覆盖 statement 先执行、非 statement 策略收到 baseline、非 statement 策略仍并行、statement 空结果和 statement 失败仍按核心策略失败处理。

## 4. LLM 路由与配置检查

- [x] 4.1 检查本变更没有新增或重命名 `operation_name`，仍使用现有 `strategy_orchestration`、`strategy_execution_text_<strategy_name>` 和 `strategy_execution_vision_<strategy_name>`。
- [x] 4.2 检查 `config/llm_route_chains.yaml` 与 `config/llm_route_chains.example.yaml` 是否需要更新；若无需更新，在实现记录或任务完成说明中注明原因。
- [x] 4.3 确认 LLM cache 输入会自然包含 baseline prompt 内容，避免非 statement 策略复用旧的无 baseline 缓存结果。

## 5. 回归验证

- [x] 5.1 运行 assembly 相关测试，重点覆盖策略编排、策略执行、FAQ、Quiz、composition 和 section contribution。
- [x] 5.2 运行项目现有后端测试中与 System A 相关的测试集，确认两阶段执行没有破坏现有产物协议。
- [x] 5.3 抽查一次真实或样例课程生成日志，确认所有 period 都执行 statement，且其他策略的 prompt 包含同 period 的 statement baseline。
