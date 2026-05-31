## Why

当前 viewer 的 Quiz 练习卡会按结构化载荷中的 `options` 原顺序展示选项，而 Quiz 生成示例和 LLM 输出很容易让正确答案长期出现在固定位置，降低练习的真实检查效果。

这个问题适合在前端展示层解决：既能减少“正确答案总在 A/B”的位置提示，又不改变后端结构化载荷、判题字段和既有 artifacts。

## What Changes

- viewer 渲染 Quiz 单选题时，对每个小问的选项使用稳定随机顺序展示。
- 选项打乱只影响展示顺序，不改写 `option_id`、`correct_option_id` 或 API 返回的原始 payload。
- 同一个 material、period、block 和 question 在一次数据不变的情况下展示顺序保持稳定，避免重渲染或切换视图时选项跳动。
- 判题、提示、解析、cite 来源展示和现有 quiz interactive block 插入位置保持不变。
- 增加前端单元测试和浏览器验证，覆盖选项打乱、稳定性和判题正确性。

## Capabilities

### New Capabilities

- `quiz-option-ordering`: 定义 viewer 中 Quiz 选项展示顺序的稳定随机化行为，确保选项位置不泄露答案，同时保留结构化判题契约。

### Modified Capabilities

- 无。

## Impact

- 代码：主要影响 `frontend/render-basic/src/components/QuizInteractiveBlock.vue` 及其测试；如需要，可新增前端小型工具函数承载稳定 shuffle 逻辑。
- API：不修改 viewer API schema，不修改后端 DTO，不迁移已有 artifacts。
- 数据：不改写原始 `structured_payload.questions[].options`，仅在前端生成展示用顺序。
- 依赖：不新增外部依赖。
- 运行：不新增 LLM 调用，不涉及 `config/llm_route_chains.yaml` 或示例配置。
