## Why

当前 viewer 中的 FAQ 内容主要以普通 Markdown 正文或 cite 来源详情的形式出现，用户很难在阅读到具体困惑点时，以交互式方式查看“问题-答案”解释。现在已经有可点击的 cite 入口和 FAQ 策略产物，适合把 FAQ 从“静态文本”升级为“与正文锚点关联的交互式 companion”，为后续 quiz 等交互模块打基础。

## What Changes

- 新增 cite companion FAQ 能力：用户点击正文中的 cite 后，可以在引用详情区域看到与该 cite 对应的 FAQ 交互内容，而不只是原始 Markdown 文本。
- 调整 FAQ 策略输出契约：保持“一个 FAQ fragment 对应一个问答”，由 LLM 返回结构化的 `question` 与 `answer` 字段。
- 在通用 `StrategyFragment` 上增加结构化载荷字段，用于承载 FAQ 等交互式策略的结构化数据，同时保留由逻辑代码合成的 `content` 作为兼容文本视图。
- 更新 viewer/BFF DTO 与前端渲染逻辑：当 cite 对应来源是 FAQ 且带有结构化载荷时，优先走 FAQ 交互组件；否则继续回退到现有 Markdown 来源详情。

## Capabilities

### New Capabilities
- `cite-companion-faq`: 支持通过 cite 入口打开与当前阅读锚点关联的 FAQ 交互内容，并为 FAQ 策略提供结构化问答载荷。

### Modified Capabilities

无。

## Impact

- 受影响后端模块：`system_a.graphs.assembly` 的 FAQ 策略、片段 schema 与 viewer DTO 适配逻辑。
- 受影响前端模块：cite 弹层/模态中的来源详情展示逻辑与 FAQ 专用交互组件。
- 对现有 Markdown 链路的影响：FAQ 将新增结构化载荷，但仍保留 `content` 作为兼容字段，减少对现有融合、调试和回退展示链路的冲击。
