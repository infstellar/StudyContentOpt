## Context

当前系统已经具备三块与本次改动直接相关的基础能力：

1. `FAQStrategy` 可以为单个 period 生成多个 FAQ 片段，但这些片段当前只以通用 `content` 文本形式进入后续链路。
2. `StrategyFragment` 是策略层到渲染层之间的共享契约，但目前只承载 `content`，无法表达交互式问答结构。
3. 前端 `MarkdownContent` 已经把 `[cite:F0001,F0002]` 渲染为多个独立可点击 cite token，并能在点击单个 token 后展示对应来源详情。

这意味着本次变更不需要重做正文锚点机制。更合适的做法是沿用现有 cite 入口，把 FAQ 作为 cite 背后的结构化 companion 内容暴露给前端，同时保留现有 Markdown 文本链路作为兼容回退。

约束如下：

- 讨论目标是交互式 FAQ，不扩展到 quiz 的完整实现，但设计应为未来 quiz 预留通用承载位。
- FAQ 保持“一个 fragment 对应一个问答”，避免前端在 cite 面板内做二次拆分。
- 正文中的 FAQ 内容允许继续被融合与改写；cite companion 展示的是 fragment 自身的结构化结果，不要求正文保形。

## Goals / Non-Goals

**Goals:**

- 为 FAQ 片段增加结构化载荷，使其能稳定表达单个问答的 `question` 与 `answer`。
- 保留 `StrategyFragment.content` 作为兼容文本字段，但改由逻辑代码从结构化 FAQ 数据合成。
- 让 viewer/BFF 能把 FAQ 结构化载荷透传到 cite 来源 DTO 中。
- 让 cite 面板在遇到 FAQ 结构化载荷时优先渲染交互式 FAQ 组件，否则继续渲染 Markdown 来源详情。
- 保持非 FAQ 策略和现有 cite 行为不变。

**Non-Goals:**

- 不在本次变更中实现 quiz 交互组件。
- 不重写 within-period composition 的融合策略，也不强制 FAQ 在正文 section 中独立保留。
- 不改造 cite token 的基础交互模式，不引入新的正文锚点类型。

## Decisions

### 决策 1：在通用 `StrategyFragment` 上新增结构化载荷字段，而不是为 FAQ 建专用旁路对象

选择：

- 在 `StrategyFragment` 上新增可选结构化载荷字段，采用带 `kind` 判别的联合类型。
- 第一版只定义 `faq` 载荷，字段至少包含 `kind`、`question`、`answer`。

原因：

- FAQ 和未来 quiz 都属于“策略产物的交互式视图”，语义归属在 fragment 层，而不是 section 层或 viewer 临时拼装层。
- 通用 fragment 保持单一入口，便于后续 composition、viewer 适配和调试链路复用。

备选方案：

- 只在 FAQ 策略内部额外写一份专用 JSON 文件：会把 cite 关联链路拆成旁路，增加同步成本。
- 直接把 `question`、`answer` 平铺到 `StrategyFragment` 顶层：对 FAQ 可行，但对未来 quiz 不够可扩展。

### 决策 2：FAQ 的 `content` 由逻辑代码合成，LLM 只返回结构化问答字段

选择：

- FAQ 专用 schema 改为返回单条问答结构。
- 程序根据 `question`、`answer` 合成标准 Markdown，写入 `fragment.content`。

原因：

- 交互视图需要稳定的字段边界，不适合依赖 Markdown 文风去猜“哪里是问题、哪里是答案”。
- `content` 仍被现有 composition prompt、调试接口与 Markdown 回退展示复用，保留它能降低兼容风险。

备选方案：

- 让 LLM 继续直接返回 Markdown `content`：兼容最简单，但无法稳定支持“先看问题、再展开答案”的交互。
- 完全移除 `content`：会冲击现有通用链路，改动面过大。

### 决策 3：cite companion 以单个 `cite_id` 为渲染单位

选择：

- 复用现有 cite token 行为，用户点击哪个 `cite_id`，就查看该 `cite_id` 对应的来源详情或 FAQ companion。

原因：

- 当前前端已经把 `[cite:F1,F2]` 渲染成多个独立按钮，因此无需引入“一个面板同时解析多个 cite source”的新复杂度。
- “一个 FAQ fragment 对应一个问答”与“一个 cite_id 对应一个 companion 卡片”天然对齐。

备选方案：

- 点击整组 cite 后一次性展示多个来源：会改变现有交互模型，也会提高面板信息密度。

### 决策 4：viewer DTO 在 cite source 层透传结构化载荷，而不是在 section 层重组 FAQ

选择：

- 在 `ViewerCitationSource` 中新增结构化载荷字段。
- cite 面板根据单条 `ViewerCitationSource` 的 `source_tag` 和载荷类型决定渲染组件。

原因：

- FAQ companion 的消费入口是 cite 来源详情，而不是 section 主体。
- 把载荷放在 citation source 层，可避免 section 层重新聚合和推断 FAQ 归属。

备选方案：

- 在 `ViewerSection` 顶层附带 FAQ 列表：会让 FAQ 重新回到 section 维度，弱化 cite 作为上下文入口的定位。

## Risks / Trade-offs

- [共享模型变复杂] → 通过带 `kind` 的小型联合类型约束结构化载荷，避免退化为任意 JSON。
- [FAQ 的 `content` 与结构化载荷不一致] → 由单一逻辑代码路径合成 `content`，禁止 FAQ 策略直接自由生成 Markdown 正文。
- [前端 cite 面板分支变多] → 保持“FAQ 走交互组件，其他来源走现有 Markdown”这一条简单分发规则。
- [未来 quiz 需求与 FAQ 载荷耦合过早] → 本次只落通用承载位与 FAQ `kind`，不给 quiz 预设过多字段。

## Migration Plan

1. 扩展策略输出 schema 与 `StrategyFragment` 模型，支持结构化载荷。
2. 修改 FAQ 策略执行路径，使其输出单条问答结构，并由代码合成 `content`。
3. 扩展 viewer/BFF DTO，把 FAQ 结构化载荷透传到 `ViewerCitationSource`。
4. 前端 cite 面板接入 FAQ 交互组件，并为无载荷来源保留现有 Markdown 回退。
5. 使用现有 FAQ 产物与非 FAQ 产物做回归验证，确认 cite 详情与普通来源展示未退化。

回滚策略：

- 若交互式 FAQ 渲染出现问题，可前端先回退到忽略结构化载荷，统一继续显示 `full_text`。
- 若 FAQ 结构化输出不稳定，可后端继续保留由 `content` 驱动的现有 fallback，不阻断主阅读链路。

## Open Questions

- 当前实现已采用“默认折叠答案，用户手动展开”的 FAQ 交互策略，以保留“先思考再查看答案”的阅读节奏。
- 当前实现中，FAQ 类型的 cite 模态优先展示结构化交互视图，不与原始 Markdown 文本并列；原始 Markdown 继续作为无结构化载荷时的回退展示。
