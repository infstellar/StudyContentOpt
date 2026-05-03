## Context

当前系统把学习材料生成与 viewer 展示分成两层：System A 负责产出稳定的 `learning_material.json`，webapp 负责把离线产物转换为前端 DTO 并提供交互接口。现有 section、citation source 和 fragment 详情已经包含前端可直接展示的文字，但这些文字完全来自生成链路，表达质量受上游模型影响。

本变更希望把“更像人话”的表达优化放在 viewer 侧：用户只在需要时触发润色，web 后端负责调用模型并缓存结果，前端在原文与润色版之间切换。该能力不应进入 System A / LangGraph，也不应改变离线产物本身。

## Goals / Non-Goals

**Goals:**
- 为 viewer 新增按需文本润色能力，由前端触发、web 后端执行。
- 支持润色主阅读区 section 与用户点开的 fragment/source 文本。
- 只处理文字内容，不修改原始 DTO 的结构化字段、metadata、citation spans 或 structured payload。
- 复用现有 provider 路由能力，让润色模型可通过 operation 配置切换到 DeepSeek、OpenAI-compatible 或其他文本模型。
- 为润色结果提供服务端缓存，避免同一文本重复调用模型。
- 前端提供原文 / 润色版切换，润色失败时无损回退原文。

**Non-Goals:**
- 不把润色结果写回 `learning_material.json`。
- 不在 System A 生成图中新增润色节点。
- 不批量预润色整门课程或所有 fragment。
- 不在本次变更中重算润色文本的 citation spans。
- 不润色 quiz / FAQ 的结构化 payload、答案判定逻辑、metadata、标题或时间信息。

## Decisions

### 决策一：采用 viewer-side overlay，而不是修改 canonical artifact

润色结果只作为 viewer 展示层 overlay 存在。原始学习材料仍是唯一 canonical artifact，所有下游分析、导出、提问上下文和调试对照默认仍以原始产物为准。

备选方案：
- 在 System A 末端生成润色后的 canonical content。优点是产物单一；缺点是耦合 LangGraph，且会为整课提前付费。
- 在 artifact 中同时保存原文与润色版。优点是前端简单；缺点是产生两个长期正文来源，后续统计、引用和反馈管理复杂。

### 决策二：前端触发，web 后端执行模型调用

前端只负责发起请求、展示状态和切换版本；web 后端负责接收目标文本、计算 hash、调用模型、读写缓存和返回结果。这样可以避免 API key 暴露在浏览器，也能复用后端已有的 provider 与缓存设施。

备选方案：
- 浏览器直接请求模型 provider。优点是后端改动小；缺点是凭证安全、跨域和缓存管理都不合适。
- 后端在材料加载时主动润色全部内容。优点是切换快；缺点是开销高，违背“只润色用户能看到的部分”。

### 决策三：润色接口接受最小文本输入，并绑定 source hash

润色请求应包含 `material_key`、`target_type`、`target_id`、`source_text`、`source_hash` 和可选上下文字段。后端必须校验 `source_text` 非空，并用 `source_hash` 参与缓存 key，确保原文、模型或 prompt 版本变化时不会误用旧结果。

备选方案：
- 只传 target id，由后端重新从材料中查找文字。优点是前端更薄；缺点是 fragment/source 展开视图的文本来源较多，后端需要复制更多前端上下文选择逻辑。
- 只按文本 hash 缓存，不包含 target id。优点是可跨目标复用；缺点是调试定位与未来差异化 prompt 较困难。

### 决策四：首版不重算 citation spans，来源交互以原文为准

润色版可能改变字符长度，不能安全复用原始 `citation_spans` 做精确高亮。首版应明确：润色文本只用于阅读显示；引用来源详情、证据面板和精确 cite 高亮仍以原文结构为准。若未来需要完整 cite 交互，可新增要求模型保留 `[cite:...]` 并由后端重新解析。

备选方案：
- 强制模型保留 cite marker 并重算 spans。优点是体验更完整；缺点是实现和校验复杂，本次需求并不要求。
- 直接把原始 spans 套到润色文本。优点是改动最少；缺点是字符区间会错位，不应采用。

### 决策五：使用独立 operation 名称配置润色模型

后端模型调用使用独立 operation，例如 `viewer_text_polishing`。这样 `.env` 可以为润色单独配置 provider、model、base_url 和 fallback，不影响 segmentation、composition 等生成任务。

备选方案：
- 复用全局默认文本模型。优点是配置少；缺点是无法针对“表达润色”选择更合适或更便宜的模型。
- 为 DeepSeek 写死专用客户端。优点是路径短；缺点是破坏现有 provider 路由抽象。

## Risks / Trade-offs

- [润色文本与原始 cite 高亮不一致] → 首版 UI 明确润色版只替换阅读文字，来源交互仍以原文为准，不复用原始 spans 标注润色文本。
- [模型可能改写事实或删减关键信息] → prompt 明确禁止新增事实、删除关键信息或改变含义；MVP 先以用户主动触发和原文切换降低风险。
- [重复润色导致成本不可控] → 缓存 key 绑定 source hash、模型和 prompt 版本；前端只对用户可见目标请求润色。
- [前端状态管理复杂] → 按 `target_type + target_id + source_hash` 管理本地润色状态，不把润色文本合并进原始 material 对象。
- [后端缓存与现有结构化 LLM 缓存不完全同型] → 复用缓存目录、key 构造和模型路由思路，但允许新增轻量文本响应缓存函数。

## Migration Plan

1. 新增 viewer 文本润色配置项和 operation 名称，默认关闭或仅在配置可用时开启。
2. 新增 webapp 润色请求/响应 DTO 与 `POST /api/text-polish` 接口。
3. 新增后端润色服务，负责 prompt 构造、模型调用、缓存读写和失败响应。
4. 在材料详情 capabilities 中暴露文本润色能力开关。
5. 前端在 section 和展开的 citation source / fragment 文本处增加润色入口与原文/润色版切换。
6. 补充后端 API、缓存和前端交互测试。

回滚时可关闭能力开关或移除前端入口；已有学习材料产物无需迁移。

## Open Questions

- 是否需要为不同目标类型提供不同 prompt，例如 section 偏“学习材料正文”，fragment/source 偏“来源解释”。
- 润色版是否要参与后续用户提问的上下文，还是始终以原文作为问题上下文。
- UI 文案是否应明确标注“润色版仅优化表达，来源以原文为准”。
