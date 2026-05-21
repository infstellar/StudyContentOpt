## Context

viewer 左侧栏当前由两个 `panel-block` 组成：`Materials` 负责材料切换，`Periods` 负责教学主线导航。行政安排、作业提醒、考试通知等内容虽然来自课程字幕，但不属于教学主线；若直接混入 periods，会让“教学段落”和“课程事务”语义混乱。

现有数据链路已经有 `ChunkType.ADMINISTRATIVE`，chunk 也保留 `subtitle_ids`。但最终 `LearningMaterial.content_core` 不保存完整字幕正文；可展示的字幕原文、时间范围主要来自已有 `raw_material_explanation_layer`。因此本次变更应复用现有 chunk 标记与原始资料解释层，不新增一套行政安排生成层。

## Goals / Non-Goals

**Goals:**

- 在左侧栏 `Periods` 下方新增独立辅助区，用于承载非 period 的课程内容入口。
- 首版提供“行政安排”入口，集中展示行政标记字幕。
- 行政安排条目保留原始字幕、时间范围、period 归属和来源标记。
- 点击辅助入口后，在主内容区展示对应列表或空状态。
- 保持 periods、sections、course overview 和提问锚点语义不变。

**Non-Goals:**

- 不新增行政安排 LLM 抽取链路。
- 不把行政安排建模为新的课程语义层。
- 不解析自然语言日期、DDL、提醒或日历待办。
- 不做跨课次或跨课程的行政安排汇总。
- 不重设计 `Materials` 与 `Periods` 的现有导航结构。

## Decisions

### 1. 辅助区作为左侧栏第三个 `panel-block`

左侧栏保持从上到下的三段结构：`Materials`、`Periods`、`附加内容`。`附加内容` 使用独立标题和入口列表，不作为 period card 的一部分。

这样能保持用户心智清晰：periods 表示教学主线，Other 表示课程相关但不属于主线的内容。备选方案是把“行政安排”作为特殊 period 卡插入 periods 列表；这会污染 period 数量、选中状态和阅读流语义，因此不采用。

### 2. 行政安排由 administrative chunks 与原始资料解释层交叉生成，并按 subtitle 逐条展示

后端 viewer 适配层从 `learning_material.content_core.chunks` 中筛选 `chunk_type == administrative` 的 chunks，再用这些 chunks 的 `subtitle_ids` 到 `raw_material_explanation_layer` 中查找字幕原文与时间范围。首版前端以 subtitle 为最小展示单元逐条渲染，不先把多个字幕强行折叠成更少的卡片。

若某条 subtitle id 找不到对应原文，首版跳过该条并保持页面可用；若整份材料缺少原始资料解释层，则返回空入口或空状态。这样避免为行政安排新增第二套字幕存储，也避免重新读取原始 transcript 文件。

### 3. 在 viewer material DTO 中新增 material-level 辅助入口 payload

详情接口随 `ViewerMaterial` 返回辅助入口数据，前端无需额外请求。建议结构保持通用：

- `auxiliary_sidebar.label`: 左侧辅助区标题，例如“其他”。
- `auxiliary_sidebar.entries[]`: 辅助入口列表。
- `entry_id`: 稳定入口 id，例如 `administrative_arrangements`。
- `title`: 用户可见标题，例如“行政安排”。
- `kind`: 入口类型，例如 `marked_subtitles`。
- `items[]`: 当前入口下的字幕条目。

行政字幕条目至少包含 `subtitle_id`、`period_id`、`period_title`、`start_ts`、`end_ts`、`text`、`marker`、`source_chunk_id` 与可选 `source_chunk_summary`。后续新增其它入口时复用同一个 entries 容器。

### 4. 辅助入口选中状态不复用 `activePeriodId`

前端新增独立的辅助入口选中状态，例如 `activeAuxiliaryEntryId`。用户点击 period 时清空辅助入口选中状态；点击辅助入口时不改写 `activePeriodId`，只让主内容区切换到辅助视图。

这种方式能让用户从辅助视图返回 period 时恢复原有阅读上下文。备选方案是把辅助入口伪装成一个 period id；这会影响 period summary、slide 选择和后续提问锚点，因此不采用。

### 5. 视觉上保持低干扰

`附加内容` 区块复用现有 `panel-block`、`panel-label` 和按钮节奏，但入口样式应比 period 卡更轻，避免把行政安排做成强警示区。主内容区展示行政安排时使用 subtitle 列表卡片，按 period 标签和时间辅助扫描。

## Browser Validation

- 验证页面：viewer 主页面左侧栏、主内容区辅助视图、period 阅读流。
- 关键主流程：打开包含行政字幕的材料；确认左侧栏在 `Periods` 下方显示 `Other`；点击“行政安排”；确认主内容区展示行政字幕列表；再点击任一 period，确认阅读流恢复。
- 边界场景：无行政字幕材料显示空状态；历史材料缺少辅助 payload 不报错；行政字幕按 period 和时间排序；窄屏下左侧栏、主内容区和右侧栏不互相遮挡。
- 验证前必须先运行 `./run_dev_stack_in_tmux.sh --no-attach` 重启前后端联调环境，并使用当前最新一次有效运行生成的 artifacts，不得直接复用旧产物。

## Risks / Trade-offs

- [行政 chunk 分类不够精准] → 首版展示原始字幕而不是生成摘要，让用户能看到真实来源；后续再考虑更强抽取。
- [条目过多导致列表冗长] → 首版按 period 与时间排序，必要时后续补折叠或搜索。
- [历史材料缺少原始资料解释层] → 返回空状态，不阻断材料加载。
- [“附加内容”命名过宽] → 首版先接受，若后续入口稳定增多，再改为“课程事务”或更明确的分组名。

## Migration Plan

无需迁移历史 `learning_material.json`。后端适配层在读取材料时动态构造辅助入口；缺少 chunks、administrative 标记或原始资料解释层时返回空入口或空状态。回滚时可隐藏左侧 `Other` 区块，已新增的可选 DTO 字段不需要破坏性清理。

## Open Questions

- 辅助区的最终展示文案是否长期固定为“附加内容”，还是后续改为“课程事务”。
