## Why

当前学习材料已经能通过多种教学策略生成正文、FAQ 与来源证据，但还缺少一种轻量的即时理解检查机制。新增 quiz 策略可以在每个合适的 period 内提供快速可完成的小练习，让学生在阅读过程中确认自己是否真正理解了刚刚学习的内容。

同时，quiz 不适合像普通正文策略一样被融合进主文；它需要以交互卡片形式保留题目、答案、解析和引用依据。因此本次变更需要为策略片段增加“是否参与正文融合”的通用控制点，并为 period 内交互块预留 viewer 承载接口，为未来 FAQ 等交互策略退出正文融合保留演进空间。

## What Changes

- 新增 `quiz` 教学策略，用于为单个 period 生成快速理解检查练习。
- quiz 以“一个 fragment 对应一个 period 内练习卡”的粒度输出，每个练习卡包含 1 到 4 个可独立作答的小问。
- 第一版 quiz 小问仅支持单选题；小问之间是否递进由 LLM 根据 period 内容自主决定，不写死固定认知结构。
- quiz 使用结构化载荷保存题目、选项、正确答案、提示和解析；答案和解析不得进入主正文融合，兼容用 `content` 的具体呈现方式后续再定。
- 新增策略片段的融合参与模式，使 quiz 片段可以跳过正文 composition，并作为 period 内交互块展示。
- 新增 viewer period 内交互块承载位，第一版用于展示 quiz 练习卡；接口设计允许未来 FAQ 迁移到相同承载体系。
- quiz 片段仍保留 `cite_id`、字幕/PPT provenance 与 citation source 透传能力，用户可查看练习题依据的原始资料。

## Capabilities

### New Capabilities

- `quiz-strategy`: 定义 quiz 策略的生成粒度、题型边界、结构化载荷、答案隐藏规则和 provenance 要求。
- `period-interactive-blocks`: 定义可跳过正文融合的策略片段如何作为 period 内交互块透传到 viewer，并保留未来 FAQ 等交互策略的扩展接口。

### Modified Capabilities

无。

## Impact

- 后端 assembly：新增 quiz 策略、结构化 schema、结构化载荷模型、策略注册和执行链路。
- 后端 composition：需要按策略片段融合参与模式过滤输入，避免 quiz 的答案和解析进入 LLM-B 正文融合。
- 后端 result/viewer DTO：需要透传 period 内交互块，同时继续复用 citation source 与 provenance 数据。
- 前端 viewer：需要新增 quiz 练习卡组件，并在 period 阅读流中渲染交互块。
- 测试：需要覆盖 quiz payload、答案不泄露到正文融合、period interactive block DTO、前端作答反馈和非 quiz 策略兼容行为。
