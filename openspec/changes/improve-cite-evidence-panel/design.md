## Context

当前 cite 交互分为两层：

1. hover 预览：展示 cite 的简短摘要和来源计数；
2. pinned 弹层：展示 fragment 来源全文，以及按字幕 / PPT 分组的 provenance 明细。

现状存在三个结构性问题：

- 数学公式只在正文和 fragment 来源全文中走 Markdown + MathJax 渲染链，provenance 明细里的字幕解释、slide 抽取文字和公式线索仍以纯文本输出；
- cite 使用的 `ViewerCitationSlideSource` 只有文字语义，没有图片 URL，而 period `slides[]` DTO 已经具备图片资源映射能力；
- pinned 弹层虽然字段齐全，但信息层次仍偏“调试视角”，没有把“来源正文”“原始锚点”“解释内容”“视觉证据”组织成面向阅读的卡片。

这次变更不重新定义 raw-grounded provenance，也不改变 explanation layer 的数据边界。正文 fragment 依旧引用原始 `subtitle_id` / `slide_id`；viewer 仍然复用 canonical slide semantics。我们只升级 cite 场景下的 DTO 适配、渲染链和视觉包装。

## Goals / Non-Goals

**Goals:**

- 让 cite pinned 弹层成为可阅读、可核对的证据面板，而不是简单字段列表。
- 让字幕解释、slide 抽取文字、slide canonical semantics 和公式线索在 cite 场景中复用统一的 Markdown + MathJax 渲染规则。
- 为 cite slide 证据补齐图片锚点，支持用户在引用详情中直接看到对应页的 PPT 图像。
- 保持 hover 预览轻量，同时让 pinned 弹层具备更强的阅读包装和证据分层。
- 对历史产物保留回退：缺少图片、解释字段或新 DTO 字段时，弹层仍可正常打开。

**Non-Goals:**

- 不改变正文 fragment 的 provenance 生成方式，不把 explanation layer 反向写入 fragment。
- 不新增第二份 slide 用户解释结果，仍然只复用已有 canonical slide semantics。
- 不重做 period 侧边 slides 面板或 slide 独立预览的交互模型。
- 不把 cite hover 预览升级为完整 modal，只保持其轻量预览定位。

## Decisions

### 决策 1：在 cite DTO 中显式补齐 slide 可视锚点，而不是让前端自行去 period `slides[]` 反查

选择：

- 扩展 `ViewerCitationSlideSource`，为 cite 使用的 PPT 来源增加 `image_url`，必要时可保留 `source_file_url` 的扩展位。
- 在 BFF 适配层基于 `period_id + slide_id` 或等价稳定键，把 `learning_material.content_core.periods[].slide_units` 中已有的图片路径 join 到 citation DTO。

原因：

- cite 弹层本质是独立阅读上下文，不应依赖前端从 period 侧栏状态里二次反查图片。
- BFF 已经拥有 `_build_asset_url()` 与 slide DTO 组装能力，在服务端 join 更稳定，也更利于历史产物回退。

备选方案：

- 前端用 `slide_id` 去当前 period 的 `slides[]` 列表查图：实现表面简单，但会把 cite 面板和页面局部状态耦合在一起。
- 直接在 fragment provenance 中落图片 URL：会把 viewer 资源映射细节回写到 assembly 产物，边界不清晰。

### 决策 2：把 cite 证据项视为“可渲染内容块”，而不是普通字符串字段

选择：

- provenance 中的字幕解释、slide 抽取文字、slide 语义摘要、公式线索都按“Markdown 内容块”对待，统一复用正文现有的兼容清洗与 MathJax 渲染链。
- 纯计数、页码、时间戳等元数据仍保持普通文本展示。

原因：

- 对数学课程而言，`extracted_text`、`vlm_summary`、`formula_notes` 很可能直接承载公式正文；继续用裸 `<p>` 输出会让 cite 面板与正文出现能力断层。
- viewer 已经有一套保守的公式兼容链路，延用它比在 cite 场景单独造一套规则更稳。

备选方案：

- 只让 `vlm_summary` 走 Markdown，其他字段继续纯文本：会让公式能力继续碎片化。
- 后端把所有字段提前渲染成 HTML：会让前端失去统一 typeset 控制，且增加 HTML 安全边界复杂度。

### 决策 3：pinned cite modal 采用“来源正文 + 证据卡列表”的双层结构

选择：

- pinned 弹层顶部保留 cite 元信息和来源正文；
- 下半部分按证据卡组织，每张卡只表达一个原始锚点：
  - 字幕卡：时间范围、原始字幕、解释 / omission；
  - PPT 卡：页码、图片缩略图、抽取文字、语义摘要、公式线索。
- “原始”和“解释”继续同时展示，但在卡片内部使用明确标签和视觉层次，而不是一串顺序段落。

原因：

- 这更符合“用户在核对证据”的阅读路径，而不是“用户在读 DTO 字段”。
- 证据卡天然支持一条 cite 对应多条字幕 / 多页 PPT 的组合，也便于后续扩展更多证据类型。

备选方案：

- 继续沿用现有“字幕一组 / PPT 一组”的列表结构，只做样式美化：可以变好看，但信息结构仍然偏弱。
- 完全改成左右分栏复杂布局：信息密度高，但对当前 viewer 代码和移动端适配来说过重。

### 决策 4：轻量 hover 预览保留摘要定位，不复制完整证据阅读结构

选择：

- hover 预览继续只显示简短摘要、策略元信息和证据计数；
- 只有 pinned modal 才展示完整证据卡、图片和公式渲染内容。

原因：

- hover 的任务是“帮助判断要不要点开”，不是承载完整阅读；
- 把完整证据结构塞进 hover，会显著增加定位、遮挡和性能复杂度。

备选方案：

- hover 与 pinned 共享完整内容：交互上过重，且滚动定位会变差。

## Risks / Trade-offs

- [cite DTO 变胖] → 只为 slide citation 增加最小必要的图片锚点字段，不把 period slide 全量结构直接复制进 cite source。
- [公式渲染扩展后性能上升] → 仍保持 hover 预览轻量，把重内容限制在 pinned modal；同时复用现有保守公式判定规则，避免误 typeset 大量普通文本。
- [同一 slide 在侧栏与 cite 面板重复出现] → 接受这种重复，因为 cite 面板的目标是证据核对，不是替代 slides 面板。
- [历史产物缺少图片路径或 explanation 字段] → DTO 层允许字段为空，前端按 raw-only / text-only 回退，不把缺字段视为错误。

## Migration Plan

1. 扩展 webapp DTO 与 service 适配逻辑，为 cite slide 来源补齐图片 URL，并保持旧产物可空回退。
2. 把 cite pinned modal 中的证据项拆成可复用的内容块渲染结构，让 provenance 文本接入统一 Markdown + MathJax 链。
3. 重组 cite modal 模板与样式，形成“来源正文 + 证据卡列表”的展示层次。
4. 补充后端 DTO 测试与前端组件测试，覆盖数学内容、无图回退和历史 raw-only 数据。

回滚策略：

- 若图片 join 或 modal 结构不稳定，可先回退为 text-only cite 证据卡，但保留 DTO 的向后兼容字段。
- 若公式渲染在 cite 证据项中出现误判，可先让部分字段退回普通文本展示，不影响 cite 主路径可用性。

## Open Questions

- 当前无需再决定“PPT 图片是否支持点击放大预览”，本次先保证 cite 面板内可见即可，后续如有需要再扩展交互。
