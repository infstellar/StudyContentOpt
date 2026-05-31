## 1. Schema 与 Prompt

- [x] 1.1 调整策略编排结构化输出 schema，使新语义表达为 period-strategy 排除项，并包含非空排除原因。
- [x] 1.2 更新 `build_orchestration_prompt()`，明确系统默认全量分配，LLM-A 只负责声明例外排除项及原因。
- [x] 1.3 检查 `config/llm_route_chains.yaml` 与 `config/llm_route_chains.example.yaml` 中 `strategy_orchestration` 路由仍然存在；本变更不新增 operation_name，若无需修改路由配置，在任务完成记录中说明原因。

## 2. 默认分配与归一化

- [x] 2.1 在策略归一化前构造默认 period 策略计划，包含所有可自动离线执行的 `single_period` 策略。
- [x] 2.2 应用有效排除项：校验 period、strategy、input_scope、自动执行资格、非强制基线策略和非空原因后再移除默认策略。
- [x] 2.3 对未知 period、未知策略、全局策略、manual-only/on-demand 策略、强制基线策略和无理由排除项采取保守忽略，并记录 warning 或诊断信息。
- [x] 2.4 保持 `statement` 等强制基线策略在每个 period 中只出现一次且顺序稳定。

## 3. 诊断信息

- [x] 3.1 为生效的排除项保留 period、strategy 和 reason，供日志或产物诊断使用。
- [x] 3.2 确保新增诊断字段保持向后兼容，不破坏现有 viewer 读取和历史产物加载。

## 4. 测试与验证

- [x] 4.1 添加单元测试：无有效排除项时，每个 period 默认包含所有自动 `single_period` 策略。
- [x] 4.2 添加单元测试：有效排除项会移除对应策略并保留排除原因。
- [x] 4.3 添加单元测试：无理由、未知策略、未知 period、强制基线策略和非 single-period 策略排除项均被忽略。
- [x] 4.4 更新现有策略编排 prompt 测试，覆盖“默认全分配”和“LLM 只排除”的说明。
- [x] 4.5 运行相关测试集，例如 `pytest tests/test_assembly_nodes.py`，确认策略编排与执行契约未回退。

## 5. Optional 策略启用

- [x] 5.1 更新 proposal/design/spec，明确默认全分配只覆盖默认启用策略，optional 策略默认不分配。
- [x] 5.2 将 `faq` 标记为 optional 策略，保留注册表可见性但关闭默认自动分配。
- [x] 5.3 为 `strategy_orchestration` schema/model 增加 `period_inclusions`，记录 optional 策略启用原因。
- [x] 5.4 更新归一化逻辑：只接受带非空原因的 optional single-period inclusion，并忽略未知、无理由、默认启用或非 single-period inclusion。
- [x] 5.5 更新 orchestration prompt 和结构化输出示例，区分默认启用策略、optional 策略和全局策略。
- [x] 5.6 添加并运行相关测试，覆盖 FAQ 默认不启用、带理由启用和非法启用被忽略。
