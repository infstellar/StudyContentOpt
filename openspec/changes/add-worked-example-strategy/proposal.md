## Why

当前学习材料已经具备主线陈述、直观解释、FAQ 和 Quiz，但遇到新概念、抽象定义、流程方法或公式符号首次出现时，正文仍缺少一种稳定的“跟着走一遍”的 worked example。新增 step-by-step 举例策略可以在正文阅读流中为合适的概念补充小而完整的示例，帮助学生把抽象概念映射到具体过程。

## What Changes

- 新增 `worked_example` 教学策略，用于为单个 period 中适合举例的新概念、流程、算法、公式或抽象结构生成 step-by-step 示例。
- worked example 作为正文融合型普通 fragment 输出，进入现有 LLM-B / section composer 主正文融合链路，而不是作为 quiz/FAQ 类交互块展示。
- 每个 worked example fragment 必须绑定到已有 base section，并使用 `contribution_role="example"` 或等价语义标记，帮助 composer 将其放在相关概念解释之后。
- 策略 prompt 必须要求示例小而具体、步骤清楚、每一步说明与抽象概念的对应关系，并在结尾回扣可迁移的概念模式。
- 策略必须读取 statement baseline，避免重复基础定义、主线推导或已有充分示例；当当前 period 不适合补充示例时允许返回空 fragments。
- worked example 继续复用普通策略的 citation provenance 机制，输出 `source_subtitle_ids`、`source_slide_ids` 并保留可追溯来源。

## Capabilities

### New Capabilities
- `worked-example-strategy`: 定义 worked example 策略的适用条件、正文融合行为、step-by-step 示例结构、section 绑定、baseline 互补和 provenance 要求。

### Modified Capabilities

## Impact

- 后端 assembly：新增 worked example 策略类、策略注册项、prompt 任务说明和相关测试。
- 后端 orchestration：LLM-A 策略目录将出现 `worked_example`，需要通过描述与 applicability hint 引导其只在合适 period 分配。
- 后端 composition：沿用现有正文融合路径，不新增交互块或 viewer DTO；需要确保 example role 可被 composer 识别并自然融合。
- 后端 provenance：沿用普通策略 fragment 的字幕/PPT 来源字段和 cite 分配流程。
- 配置：可能需要检查 LLM route chain 示例是否需要新增 `strategy_execution_text_worked_example` / `strategy_execution_vision_worked_example` 的显式路由；默认路由可覆盖时不强制新增配置。
- 测试：覆盖策略注册、prompt 约束、空结果边界、`contribution_role="example"`、baseline 互补要求和普通 provenance 兼容行为。
