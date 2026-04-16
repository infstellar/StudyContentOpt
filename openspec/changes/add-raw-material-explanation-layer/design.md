## Context

当前系统中的 `raw_material_restatement` 已经表现出明显的“身份冲突”：

1. 在编排阶段，它被当作强制插入的 period 策略。
2. 在组合阶段，它被机械保留为 period 最前面的特殊 section。
3. 在 viewer 中，它又更像一个默认折叠的 companion block，而不是正文主线。
4. 在 period metadata 中，它仍会被统计进输出字数和预测用时。

与此同时，cite 阅读体验也暴露出新的边界问题：正文 fragment 的 provenance 仍然 raw-grounded，这没有问题；但用户点开引用后，当前界面更偏“审计视角”，主要展示原始字幕和原始 slide 信息，缺少与这些原始锚点对应的解释性内容。我们已经收敛出两个关键约束：

- 正文策略继续直接消费原始字幕与 slide 的 canonical semantics，不把解释层反向喂给正文生成。
- slide 不新增第二份“用户解释”LLM 结果，现有单次 slide 理解产物就是系统与 viewer 共用的 canonical semantics。

因此，本次设计的核心不是再造一条正文链，而是把“原始资料解释”正式抽成独立层：字幕有显式 explanation units，slide 复用现有 canonical semantics 做解释性展示，period 开头 companion block 退化为一个派生视图。

## Goals / Non-Goals

**Goals:**

- 把 `raw_material_restatement` 从教学策略链路中拆出，形成独立的原始资料解释层。
- 为字幕建立以 `subtitle_id` 为锚点的解释单元集合，并在 viewer/cite 中可直接消费。
- 保持 slide 只调用一次 LLM；现有 `vlm_summary` 等 slide semantics 同时服务下游策略与 viewer 解释展示。
- 让 cite companion 在同一界面中同时展示原始内容与解释内容。
- 让 period 开头 companion block 继续存在，但明确其只是解释层派生视图。
- 让 period metadata 只统计正文层，彻底切断解释层对输出字数与预测用时的影响。

**Non-Goals:**

- 不让正文策略改为消费字幕解释单元。
- 不为 slide 引入第二份“面向用户”的 LLM 输出。
- 不在本次变更中重新设计正文策略种类或正文融合方式。
- 不要求历史产物回填完整解释层数据；缺失时允许 viewer 回退为只显示原始来源。

## Decisions

### 决策 1：把原始资料解释从策略对象改为独立解释层，而不是继续用“特殊策略 + 特殊 section”堆规则

选择：

- 取消 `raw_material_restatement` 作为强制 period 策略的角色。
- 在 assembly 结果中增加独立的原始资料解释层通道，由它承载字幕解释单元、slide 解释展示所需的映射数据和 period companion 视图输入。

原因：

- 当前实现已经通过多处 `if raw_material_restatement` 特判承认它不是普通策略，只是数据模型尚未正式分层。
- 如果继续沿用策略语义，就会持续把“给用户看的伴读层”和“给系统生成正文的策略层”混在一起。

备选方案：

- 保留现有策略身份，只在 period metadata 统计时排除：实现成本低，但语义仍然混乱。
- 把 companion block 继续当正文 section，只靠 `source_tag` 区分：无法从根本上表达“它不是正文主线”。

### 决策 2：字幕解释是显式 explanation units，slide 解释是 canonical semantics 的 viewer projection

选择：

- 字幕侧保留显式 explanation units，因为当前系统没有独立的 subtitle semantics 层。
- slide 侧不再生成第二份“用户解释”，viewer 直接复用现有 `vlm_summary`、`visual_entities`、`formula_notes` 等 canonical semantics 做解释展示。

原因：

- 用户已经确认“用户需要的解释和 LLM 看的基本一致”，因此 slide 侧引入双输出会制造冲突而不是创造价值。
- subtitle 与 slide 的信息形态本来就不对称，没必要为了结构整齐强行制造第二份 slide explanation artifact。

备选方案：

- 为 slide 再生成一份专门的 viewer explanation：会引入双口径 slide 解释，破坏 canonical 性。
- 让 viewer 用逻辑代码从原始 slide 文本临时拼解释：会丢失现有 `vlm_summary` 的语义价值，也无法覆盖图形页。

### 决策 3：正文 provenance 继续 raw-grounded，viewer 在读取时把 raw 与 explanation join 到一起

选择：

- 正文 fragment 继续只记录 `source_subtitle_ids` / `source_slide_ids` 等 raw provenance。
- viewer/BFF 在构造 cite source 时，根据这些 raw ids 附加解释层内容，并在面板中同时展示“原始内容”和“解释内容”。

原因：

- 这样能保持正文生成依据不变，避免“引用解释层而不是原始来源”带来的可追溯性漂移。
- companion 层可以是附着式增强，而不是反向污染正文契约。

备选方案：

- 让正文 fragment 直接引用 explanation unit id：会让 explanation 层变成正文上游语义层，违背我们刚刚确定的边界。

### 决策 4：period 开头 companion block 作为派生视图保留，但不再是核心数据对象

选择：

- 保留 period 开头 companion block 的展示位置。
- 其内容由原始资料解释层聚合生成，不再作为正文 section 核心对象存在。

原因：

- 现有阅读流程已经形成“period 开头有一块伴读内容”的用户预期，直接移除会改变阅读节奏。
- 但从数据语义看，这块内容只是解释层的一种聚合视图，而不是正文主线的一部分。

备选方案：

- 完全移除 companion block：产品改动过大，且会损失 period 级概览价值。
- 继续把它落成正文 section：会让统计口径和对象边界再次模糊。

### 决策 5：period metadata 只统计正文层，解释层长度变化不得影响预测用时

选择：

- 在 period metadata 统计时显式只遍历正文层 section。
- 原始资料解释层和 period companion block 不进入 `output_text_unit_count` 与 `estimated_duration_seconds` 的输入集合。

原因：

- 用户已经明确“原始资料解释层不计入正文和课程预测用时”。
- 如果不从数据模型上切断，前端展示再怎么改名，统计口径仍然是错的。

备选方案：

- 沿用 `within_period` section 口径，再按 `source_tag` 排除：可用，但仍建立在解释层伪装成正文 section 的前提上。

## Risks / Trade-offs

- [数据模型从单通道变为多通道] → 通过保持“正文 raw-grounded、解释层附着式增强”的单向依赖，避免跨层双向耦合。
- [字幕与 slide 的解释对象不完全对称] → 接受这种异构：字幕是显式 explanation unit，slide 是 canonical semantics 的 projection；产品层统一即可。
- [历史产物缺失解释层字段] → viewer 保留 raw-only 回退，不要求历史数据回填。
- [period 开头 companion block 与 cite 面板内容重复] → 接受这种重复，因为字幕解释与 slide 解释本来就允许重复存在；重点是语义清晰而不是强行去重。

## Migration Plan

1. 在产物模型中引入独立的原始资料解释层通道，并为 viewer/BFF 增加读取适配。
2. 拆出当前 `raw_material_restatement` 的字幕解释与 period companion 生成职责，移除其策略注册与正文组合位置。
3. 保留 slide_processing 产出的 canonical semantics，不改变其生成入口，只调整 viewer/cite 如何组织展示这些字段。
4. 调整 period metadata 统计入口，使其仅遍历正文层。
5. 为历史产物保留 viewer 回退：缺失解释层时仍显示原始来源详情，不阻断页面。

回滚策略：

- 若解释层模型或 viewer join 出现问题，可先回退为 raw-only cite 展示，同时保留 slide canonical semantics 与正文生成链路不变。
- 若 companion block 新视图不稳定，可暂时隐藏该视图，但不影响正文与 cite 的主路径。

## Open Questions

- 当前无需再决定“slide 是否生成第二份用户解释”，因为该问题已经收敛为“不生成，viewer 直接投影 canonical semantics”。
- 实现阶段仍需决定：period companion block 是在后端直接聚合为独立 DTO，还是由前端根据 explanation units 组装；两者都不影响本次 proposal 的对象边界。
