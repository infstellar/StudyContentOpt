## Context

当前系统里与 period 相关的数据分散在三层：
- 基础分段层的 `Period` 只负责表达教学时间段本身，包含 `start_ts/end_ts/title/subtitle_ids/slide_units` 等稳定字段。
- 最终产物 `LearningMaterial` 目前只有课程级 `source_coverage` 和 `generation_metadata`，没有 period 级派生统计。
- viewer DTO 的 `ViewerPeriod` 只承载标题、教学目标、标签、sections 和 slides，前端右侧 `Metadata` 卡片展示的还是课程级统计。

这次需求同时涉及产物协议、viewer/BFF DTO 和前端展示。如果只在前端临时计算，虽然能快速显示，但后续下游系统无法直接复用；如果直接把统计塞回基础 `Period` 领域模型，又会把 assembly 阶段才知道的派生值混入 segmentation 的稳定对象。因此需要一层新的、与最终产物同生命周期的 period 级 metadata/metrics 契约。

## Goals / Non-Goals

**Goals:**
- 为最终学习材料建立稳定的 period 级 metadata/metrics 结构，承载实际时长、输出字数和预测用时。
- 让 viewer 服务直接复用该结构，把 period 级指标透传到 `ViewerPeriod`，避免前端自行重复计算。
- 在前端右侧保留现有课程级 Metadata 卡片，同时新增独立 `Period Metadata` 卡片展示当前 period 指标。
- 明确输出字数统计和预测用时的计算口径，并把方法标识随数据一起输出，便于未来下游调用和版本演进。
- 保持对历史 `learning_material.json` 的兼容，避免旧产物因为缺失新字段而无法打开。

**Non-Goals:**
- 不在本次设计里重构现有 period/section 生成逻辑，也不修改教学策略输出内容。
- 不在本次设计里引入更复杂的阅读模型，如按段落类型、语言占比或公式密度动态估算阅读时长。
- 不新增独立 viewer 接口；本次继续复用现有材料详情接口。
- 不把课程级 Metadata 卡片替换掉；本次目标是新增 period 级卡片而不是改写现有课程级卡片语义。

## Decisions

### 决策一：新增独立的 period 级 metadata/metrics 结构，不回写基础 `Period` 领域模型

推荐在 `LearningMaterial` 层新增一组与 `period_id` 关联的派生指标结构，例如 `period_metadata` 或 `period_metrics` 列表，由 assembly 落盘时统一产出。viewer service 再按 `period_id` 将其挂到 `ViewerPeriod`。

这样做的原因是：
- `Period` 目前代表 segmentation 和 slide processing 阶段的稳定结果，职责是“这段课是什么、覆盖哪些字幕和 slides”。
- 输出字数与预测用时依赖最终 section 内容，只在 assembly 完成后才可准确计算。
- 独立结构更利于后续增加新指标，而不会污染基础领域模型。

备选方案：
- 直接把统计字段加到 `Period`。优点是引用方便；缺点是把后置派生数据塞进前置领域对象，职责混杂。
- 仅在 `ViewerPeriod` 临时生成字段。优点是改动小；缺点是 `learning_material.json` 与下游系统无法复用。

### 决策二：period 级指标采用“值 + 方法标识”的稳定契约

推荐 period 级结构至少包含以下信息：
- `period_id`
- `actual_duration_seconds`
- `output_text_unit_count`
- `estimated_duration_seconds`
- `text_count_method`
- `duration_estimation_method`

其中数值字段负责被程序消费，方法字段负责解释这些数值如何得到。这样未来即便统计口径调整，也可以通过新增方法版本而不是悄悄改变旧字段含义。

备选方案：
- 只保存纯数值。优点是最简洁；缺点是以后很难判断这些数值到底按什么规则算出来。
- 直接把字段命名为 `word_count`。优点是直观；缺点是中英混排场景下“字”和“word”不是同一单位，语义不稳定。

### 决策三：输出字数按“去标记后的混合文本单位”统计

当前最终 section 内容含有 Markdown 标题、引用标记 `[cite:...]`、可能存在公式和中英混排。推荐统计口径为：
- 基于每个 period 的全部 `within_period` section 聚合正文；
- 优先使用 `content_with_cite` 作为统计输入，再在统计前去掉 cite 标记与 Markdown 展示标记；
- 中文按单字计数，英文和数字序列按词计数；
- 统计结果输出到 `output_text_unit_count`，并标记为类似 `plain_text_mixed_units_v1` 的方法名。

这样做的原因是：
- 能最大程度贴近用户看到的阅读正文，而不是原始 Markdown 语法噪声。
- 避免把“字数”硬编码成仅适用于纯中文或纯英文的概念。
- 为后续升级到更复杂统计规则预留版本空间。

备选方案：
- 直接对原始 Markdown 字符串做 `len()`。优点是实现最简单；缺点是标题符号、cite 标记和公式语法会显著污染结果。
- 只统计中文字符数。优点是贴近日常“字数”表达；缺点是当前产物大量中英混排，结果失真。

### 决策四：预测用时使用可配置的固定阅读速率，并显式声明其为估算值

推荐 `estimated_duration_seconds` 通过统一的固定速率换算得出，例如 `output_text_unit_count / <configured_units_per_second>`，并通过 `duration_estimation_method` 记录类似 `fixed_rate_plain_text_mixed_units_v1` 的方法标识。该速率应来自配置层，便于后续调参，但本次不要求引入复杂个性化模型。

这样做的原因是：
- 本次需求的核心是提供稳定、可复用的估算指标，而不是构建高精度阅读预测系统。
- 固定速率实现简单、可测试、易解释。
- 显式标识“estimated”可以避免被误解为课堂真实讲授时长。

备选方案：
- 用 period 实际时长反推阅读速率。优点是贴近课程数据；缺点是会把“老师讲解速度”和“用户阅读速度”混为一谈。
- 引入更复杂的动态模型。优点是理论上更准确；缺点是当前需求和数据基础都不足。

### 决策五：viewer 右侧同时保留课程级和 period 级两张 Metadata 卡片

前端右侧现有的 `Metadata` 卡片继续展示课程级 `source_coverage`，新增独立 `Period Metadata` 卡片展示当前选中 period 的 metadata/metrics。这样可以保持现有调试视图价值，同时让用户明确区分“整门课统计”和“当前 period 统计”。

备选方案：
- 用当前 period metadata 替换课程级卡片。优点是布局更紧凑；缺点是会丢失现有课程级调试信息。
- 把 period metadata 混进正文顶部。优点是离内容更近；缺点是和当前右侧辅助信息区的布局语言不一致。

## Risks / Trade-offs

- [统计口径与用户直觉中的“字数”存在差异] → 在字段层使用 `output_text_unit_count` 与方法标识，在 UI 层可继续显示“输出字数”文案，但需要以实现注释和设计文档固定真实口径。
- [历史产物没有新字段，viewer 直接读取可能报错] → 将新字段设计为可选，service 缺失时回退为 `null`/空展示，确保旧产物仍可打开。
- [阅读用时估算容易被误解为真实讲课时长] → 字段命名和 UI 文案都明确使用“预测/估算”语义，并同时保留 `actual_duration_seconds` 作为真实课堂时长。
- [统计依赖正文清洗规则，若前后端各自实现会漂移] → 在 assembly 或 service 层集中实现统计逻辑，并把结果随产物落盘，前端只负责展示。

## Migration Plan

1. 在 assembly 产物模型中新增 period 级 metadata/metrics 结构，并让 `learning_material.json` 支持该可选字段。
2. 在 assembly 落盘阶段根据 period 与 within-period sections 统一生成指标。
3. 在 webapp DTO 和 service 中透传 period 级 metadata，保证新旧产物都能被兼容读取。
4. 在前端右侧新增 `Period Metadata` 卡片，同时保留现有课程级 Metadata 卡片。
5. 若上线后需要回滚，前端可以先隐藏新卡片，后端保留可选字段不会破坏旧接口消费。

## Open Questions

- 固定阅读速率的默认值需要在实现前最终敲定；本设计只要求其必须配置化并带方法标识，不阻塞先完成契约与展示接线。
