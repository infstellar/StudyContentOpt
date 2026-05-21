## Context

quiz 策略现在输出带 `structured_payload.kind == "quiz"` 的 `StrategyFragment`，并使用 `composition_mode == "preserve_as_interactive_block"` 标记它不应进入正文融合。当前 assembly 仍会把这类 fragment 转换为普通 `AdaptivePeriodBlock`，无锚点时 placement 为 `period_supplement`；viewer 又会从同一 fragment 构造结构化 `interactive_blocks`。结果是同一 quiz 在阅读流中出现两次：一次是普通 markdown 补充块，一次是可作答的练习卡。

本变更接受不兼容处理，不为历史产物增加 viewer 过滤或前端隐藏逻辑。历史 JSON 如果已经包含 quiz adaptive block，需要重新生成或手动清理。

## Goals / Non-Goals

**Goals:**
- 让新生成的 quiz 只通过 `interactive_blocks` 呈现。
- 保留 quiz fragment 作为 viewer interactive block、引用来源和 provenance 的数据来源。
- 用最少代码收紧 assembly 阶段的通道契约。

**Non-Goals:**
- 不兼容清理已生成产物中的 quiz adaptive block。
- 不新增 viewer 层去重或过滤逻辑。
- 不修改前端渲染分支和 DTO 字段结构。
- 不改变 FAQ、drawing explanation、rhetorical check 等其他策略的当前行为。

## Decisions

### 1. 在 assembly 源头跳过结构化 quiz adaptive block

`_build_adaptive_blocks_from_fragments()` 在处理 `preserve_as_interactive_block` fragment 时，若 fragment 的 `structured_payload.kind` 为 `quiz`，直接跳过，不创建 `AdaptivePeriodBlock`。

选择原因：
- 这是重复展示的源头，代码改动最小。
- viewer 已经能从 fragments 构造 quiz interactive block，不需要额外数据通道。
- 前端继续按 API 数据无脑渲染，避免把通道契约泄漏到 UI 层。

备选方案：
- viewer 层过滤 quiz adaptive block：能兼容历史产物，但会增加长期分支，与“不保留兜底”的约束冲突。
- 前端隐藏 `interaction_type == "quiz"`：改动也小，但错误数据仍在 API 中传播，边界不清晰。

### 2. 保持 interactive block 由 viewer 从 fragments 构造

本变更不引入新的 System A `InteractiveBlock` 产物模型。quiz 的持久化来源仍是 `StrategyFragment`，viewer 继续负责把它映射成 `ViewerQuizInteractiveBlock`。

选择原因：
- 当前 viewer 结构已经存在并有测试覆盖。
- 只需要移除重复通道，不需要扩展持久化 schema。

## Risks / Trade-offs

- **历史材料仍可能重复显示** → 本变更明确不处理历史产物；需要重新生成材料或手动清理旧 JSON。
- **未来新增结构化交互类型时可能再次进入 adaptive block** → 当前只处理 quiz，后续如果增加 flashcard、poll 等结构化 payload，应同步扩展跳过规则或抽象为统一集合。
- **测试语义变化** → 原有“交互型 fragment 进入 adaptive block”的测试需要收窄为非 quiz 行为，quiz 测试应断言不产生 adaptive block。
