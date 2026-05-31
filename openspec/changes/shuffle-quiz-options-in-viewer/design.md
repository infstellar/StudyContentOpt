## Context

Quiz interactive block 已经通过 viewer API 提供结构化单选题载荷。当前前端组件直接遍历 `question.options` 渲染选项，后端和 quiz 策略也按 LLM 返回顺序透传，因此如果模型习惯把正确选项放在固定位置，用户会逐渐获得非内容性的答案线索。

本变更只处理 viewer 的展示顺序。结构化载荷中的 `option_id` 和 `correct_option_id` 是现有判题契约，必须保持可追踪、可测试、可与 citation source 中的原始 payload 对齐。

## Goals / Non-Goals

**Goals:**

- 在 Quiz 练习卡中稳定打乱每个小问的选项展示顺序。
- 保持同一题在同一数据上下文下的展示顺序稳定，避免 Vue 重渲染、切换 period 或重新打开页面时产生无意义跳动。
- 保持现有判题逻辑基于 `option_id` 工作，不要求后端重写 `correct_option_id`。
- 增加自动化测试和浏览器验证，确认显示顺序、作答反馈和提示解析仍然正常。

**Non-Goals:**

- 不改变后端 viewer API、System A quiz 生成 schema 或 artifacts 存储格式。
- 不要求 LLM 生成时随机分配正确答案位置。
- 不为用户提供“重新洗牌”按钮，也不按每次作答重新随机。
- 不新增 LLM 调用层、operation_name、策略执行层或 provider 调用入口，因此无需修改 `config/llm_route_chains.yaml` 与 `config/llm_route_chains.example.yaml`。

## Decisions

1. 在前端展示层做稳定 shuffle。

   原因：问题来自展示时的位置线索，前端处理可以避免重跑课程生成、迁移旧 artifacts 或改变 API 契约。后端保持原始顺序，便于调试 LLM 输出和对比结构化载荷。

   备选方案：在 System A 生成 quiz fragment 后打乱并重写 payload。该方案会影响 artifacts 和兼容文本，且需要保证 `correct_option_id` 与合成 Markdown 同步，改动面更大。

2. 使用确定性 seed，而不是每次调用 `Math.random()`。

   seed 应由稳定字段组合得到，例如 `block.block_id`、`block.period_id`、`question.question_id` 和选项 id/text 摘要。组件根据 seed 生成展示用选项数组。

   原因：普通随机会在组件重新挂载或响应式更新时改变顺序，用户已经选择的答案可能看起来“换位置”，体验不可信。确定性 seed 可以同时避免固定答案位置和渲染跳动。

   备选方案：只在组件 `setup()` 中随机一次。该方案在同一挂载周期内稳定，但重新进入页面后会变，测试和用户感知都不够稳定。

3. 保留原始 `option_id` 标签展示。

   原因：`option_id` 是现有判题和反馈字段，也是用户看到的选项代号。打乱展示顺序后，A/B/C 的视觉顺序可能不再按字母排列，但选择值仍然清晰，判题无需重写。

   备选方案：展示时重新编号为 A/B/C，并建立显示 id 到原始 id 的映射。该方案对用户更像传统试卷，但实现和可解释性更复杂，容易让反馈、测试和 cite 调试出现双重 id。

## Risks / Trade-offs

- 选项数量较少时，确定性 shuffle 可能偶尔得到原顺序 -> 接受该情况；测试应使用能稳定产生顺序变化的样例，同时需求只要求展示层具备随机化能力，不保证每题必然改变。
- 显示顺序不按 A/B/C 排列可能让少数用户觉得不自然 -> 通过保留清晰的选项标签和布局降低困惑；后续如果需要，可另立变更做展示编号映射。
- seed 字段选择不当可能导致不同题顺序相同 -> seed 必须包含 block、question 和选项内容，降低重复概率。

## Browser Verification

实现后需要先运行 `./run_dev_stack_in_tmux.sh --no-attach` 重启前后端联调环境，再使用当前最新一次有效运行生成的 artifacts 打开 viewer。

浏览器验证范围：

- 包含 Quiz interactive block 的 period 阅读流。
- Quiz 选项显示、单选作答、答对/未答对反馈、提示展开和解析展示。
- 切换 period 后回到同一 Quiz，确认同一题展示顺序稳定。
- 刷新页面后再次打开同一材料，确认顺序仍稳定且不会破坏 cite/source 展示。
