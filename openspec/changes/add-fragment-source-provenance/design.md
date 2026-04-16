## Context

当前系统已经稳定具备两层引用关系：

1. assembly 在策略执行完成后为每个 fragment 分配稳定的 `Fxxxx` 级 `cite_id`；
2. section 组合阶段通过正文中的 fragment cite 恢复 `section -> fragment` 的来源关系。

但普通教学策略的 fragment 目前只保存自由文本，不保存“该 fragment 参考了哪些原字幕、哪些 PPT 页”。这使得 cite 弹窗虽然能定位到 fragment，却无法继续下钻到 fragment 背后的原始来源。与此同时，`raw_material_restatement` 本身就是原始资料重述型内容，已经在正文中显式展示原字幕与 PPT 页，不适合混入本次“普通策略 fragment provenance”模型。

本次设计需要在不破坏现有 section-fragment cite 机制的前提下，把 provenance 进一步下沉到 fragment 层，并让 viewer 在 cite 来源详情中显示这些底层来源。

## Goals / Non-Goals

**Goals:**

- 为普通单 period 教学策略生成的 `StrategyFragment` 增加结构化 provenance 字段，记录其引用的 `subtitle_id` 与 `slide_id`。
- 让普通策略 prompt / schema 显式暴露可引用的字幕与 PPT 标识，避免模型只能依据自由文本隐式“参考”来源。
- 保持 section 组合与 section 级 cite 语义不变，继续只使用 fragment 级 `cite_id` 连接正文与来源。
- 在 viewer cite 来源 DTO 中透传 fragment 的字幕与 PPT provenance，使弹窗可以显示“这个 fragment 参考了哪些字幕 / slides”。
- 对非法 provenance id、缺失引用和历史产物缺少新字段的情况提供稳定兼容行为。

**Non-Goals:**

- 不为最终 section 引入 `Sxx` / `Pxx` 级正文 cite，也不改变 section 内部的 cite 解析协议。
- 不要求 `raw_material_restatement` 输出或消费新的 fragment provenance 字段。
- 不在本次变更中设计新的正文交互锚点，只增强已有 fragment cite 弹窗的详情内容。
- 不强制实现“最优最少引用”算法，只定义合法、可展示、可校验的 provenance 契约。

## Decisions

### 决策 1：provenance 归属在 fragment，而不是直接归属在 section

选择：

- 把 `source_subtitle_ids` 与 `source_slide_ids` 作为 `StrategyFragment` 的可选字段落盘。
- section 继续只保存 `source_fragment_ids`，不直接成为字幕 / PPT 的主责任边界。

原因：

- fragment 才是策略真正生成语义内容的最小单元，字幕 / PPT 是 fragment 的依据，而不是 section 的直接生成单元。
- 当前 section 与 fragment 的连接方式已经稳定，继续沿用能避免重写 composition 协议。

备选方案：

- 直接让 section 保存 `source_subtitle_ids` / `source_slide_ids`：会把“融合后的展示结果”和“策略生成依据”混在一起，弱化 fragment 作为 provenance 中间层的意义。

### 决策 2：普通策略显式接收“可引用列表”，并通过结构化输出返回 provenance

选择：

- 扩展普通策略的 prompt，让模型看到按 id 展开的字幕与 PPT 引用列表。
- 扩展策略输出 schema，使每个 fragment 除 `content_type`、`content` 外，还可返回 `source_subtitle_ids` 与 `source_slide_ids`。

原因：

- 仅向模型提供拼接字幕和粗粒度 slide 摘要，无法稳定要求其返回可追踪 provenance。
- provenance 属于结构化数据，不应通过解析自由 Markdown 文本来猜测。

备选方案：

- 只增强 prompt，不改 schema：模型可能会在正文中提及字幕/PPT，但后端无法稳定提取结构化引用。
- 由程序根据 chunk/period 自动推断全部来源：实现简单，但会让每个 fragment 过度引用整个 period，降低弹窗价值。

### 决策 3：`raw_material_restatement` 显式排除在 fragment provenance 契约之外

选择：

- `raw_material_restatement` 继续走现有独立链路，不要求填充新的 `source_subtitle_ids` / `source_slide_ids`。
- 普通策略 provenance 仅适用于 `statement`、`faq`、`multi_perspective`、`rhetorical_question` 等解释型 fragment。

原因：

- `raw_material_restatement` 的正文本身已经直接展示原字幕和 PPT 页，若再叠加 fragment provenance，会造成来源语义重复。
- 把“证据展示型”内容和“解释型”内容分开，前端弹窗和后续扩展都会更清楚。

备选方案：

- 让所有策略统一强制返回 provenance：语义上不统一，还会增加 `raw_material_restatement` 的无效重复数据。

### 决策 4：cite 弹窗只展示当前被点击 fragment 的 provenance

选择：

- 在 `ViewerCitationSource` 中新增面向 fragment provenance 的字段，直接透传 fragment 对应的字幕与 slide 引用详情。
- cite 弹窗以当前被点击的单个 `cite_id` 为展示单位，只展示该 fragment 及其底层来源。

原因：

- 这符合现有 cite 交互模型：用户点开的不是“整个 section 的来源”，而是某个具体 fragment 的来源。
- 把 provenance 放在 citation source 层最贴近现有交互入口，也能避免把 section 错误地建模为字幕 / PPT 的直接拥有者。

备选方案：

- 在 `ViewerSection` 顶层追加聚合后的字幕 / slide 列表，或在弹窗中同时展示 section 级聚合视图：都会混淆 `section -> fragment -> provenance` 的责任边界。

### 决策 5：FAQ 与其他普通策略共用同一 provenance 契约

选择：

- `faq` 与 `statement`、`multi_perspective`、`rhetorical_question` 一样，统一视为普通教学策略 fragment。
- FAQ 不设置专属的 provenance prompt 规则，也不单独限制引用数量上限。

原因：

- FAQ 在本次能力中并不是特殊来源类型，而是与其他普通策略同级的 fragment。
- 统一契约可以降低 prompt、schema、校验和前端展示的分支复杂度，避免过早把 FAQ 做成特例。

备选方案：

- 为 FAQ 设置单独的引用数量上限或专属 prompt：短期可能更“保守”，但会增加额外分支，并削弱“普通策略统一建模”的一致性。

### 决策 6：对 provenance 做合法性校验，并对未知 id 走保守降级

选择：

- fragment provenance 只能引用当前 period 可见的 `subtitle_id` / `slide_id`。
- 若模型返回未知 id，系统必须丢弃未知项并记录 validation issue，而不是原样透传。
- 若历史产物缺少 provenance 字段，viewer 继续回退为仅显示 fragment 文本详情。

原因：

- provenance 一旦进入弹窗，就会成为用户可见事实，不能容忍无效或跨 period 乱指向。
- 历史产物兼容是 viewer 当前设计的一贯要求，新增字段必须保持可选。

备选方案：

- 未知 id 直接报错中断：对生成链路太脆弱，不利于渐进上线。

## Risks / Trade-offs

- [模型过度引用整个 period] → 通过 prompt 强调“最小必要来源”，并在测试中覆盖小范围引用场景。
- [策略 schema 变复杂] → 保持 provenance 字段扁平化，只返回 id 列表，不在第一版引入 span 级映射。
- [viewer 弹窗信息量增加] → 继续以 fragment 为单元分组展示，避免直接把所有字幕和 slides 混成一层列表。
- [FAQ 被误当成特殊策略继续分叉] → 明确 FAQ 与其他普通策略完全共用同一 provenance 契约，不增加 FAQ 专属规则。
- [历史产物无 provenance] → 明确字段可选，服务层缺失时回退为现有 `preview_text/full_text` 展示。
- [与 FAQ companion 变更产生交叉] → 保持 FAQ companion 只消费 fragment 级 cite，本变更只负责为 citation source 增加 provenance 数据，不绑定具体交互组件实现。

## Migration Plan

1. 扩展 assembly 侧 fragment 模型、策略 schema 与普通策略 prompt，支持 provenance 字段。
2. 为普通策略执行路径增加 provenance 合法性校验，并把结果落到 `learning_material.json`。
3. 扩展 webapp DTO 与 service，把 fragment provenance 适配为 cite 来源详情字段。
4. 前端 cite 弹窗按新 DTO 渐进显示字幕与 PPT 来源；若字段缺失则回退旧展示。
5. 用普通策略产物、`raw_material_restatement` 产物和历史无 provenance 产物做回归验证。

回滚策略：

- 若 provenance 生成不稳定，可后端暂时停止向 viewer DTO 透传新字段，保留 fragment 文本详情不变。
- 若某个策略的 provenance 质量差，可只对该策略关闭 prompt 注入与 schema 填充，不影响其他策略和 section cite 主链路。

## Open Questions

- 当前无。
