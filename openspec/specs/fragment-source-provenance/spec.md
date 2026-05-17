# fragment-source-provenance Specification

## Purpose
TBD - created by archiving change add-fragment-source-provenance. Update Purpose after archive.
## Requirements
### Requirement: 普通教学策略生成的 fragment 必须保存结构化字幕与 PPT 来源
系统 MUST 为普通单 period 教学策略生成的每个 `StrategyFragment` 提供可选的 `source_subtitle_ids` 与 `source_slide_ids` 等价结构化字段，用于表达该 fragment 在生成时参考的原字幕与 PPT 页面来源。该 provenance 结果 MUST 以结构化字段落盘，而不能仅存在于 fragment 正文的自然语言描述中。

#### Scenario: 普通策略 fragment 落盘字幕与 PPT 来源
- **WHEN** `statement`、`faq`、`multi_perspective` 或 `rhetorical_question` 为某个 period 生成 fragment
- **THEN** 系统为该 fragment 保存结构化的字幕与 PPT 来源字段
- **AND** 这些字段可以为空列表，但必须使用可机器读取的结构，而不是仅依赖正文文本

#### Scenario: FAQ 与其他普通策略共用同一 provenance 契约
- **WHEN** `faq` 生成普通教学策略 fragment
- **THEN** 系统必须按与其他普通策略一致的 provenance 字段、prompt 约束与校验规则处理该 fragment
- **AND** 系统不得仅因为策略类型是 `faq` 就切换到独立的 provenance 契约

#### Scenario: provenance 与 fragment 一起进入最终学习材料产物
- **WHEN** assembly 阶段写出 `learning_material.json`
- **THEN** fragment 的结构化字幕与 PPT 来源必须随 fragment 一起持久化到最终产物中

### Requirement: fragment provenance 只能引用当前 period 的合法字幕与 PPT 标识
系统 MUST 只接受当前 fragment 所在 period 可见范围内的 `subtitle_id` 与 `slide_id` 作为 provenance。对于模型返回的未知 id、跨 period id 或非法空值，系统 MUST 丢弃这些无效项，并记录可用于排查的 validation issue，而不得原样暴露给下游 viewer。

#### Scenario: 非法 subtitle id 被过滤并记录问题
- **WHEN** 普通策略 fragment 返回了当前 period 不存在的 `subtitle_id`
- **THEN** 系统不得把该 id 写入 fragment provenance
- **AND** 系统必须记录该 provenance 非法的 validation issue

#### Scenario: 非法 slide id 被过滤并记录问题
- **WHEN** 普通策略 fragment 返回了当前 period 不存在的 `slide_id`
- **THEN** 系统不得把该 id 写入 fragment provenance
- **AND** 系统必须记录该 provenance 非法的 validation issue

### Requirement: `raw_material_restatement` 不得被纳入普通 fragment provenance 契约
系统 MUST 将 `raw_material_restatement` 视为独立的原始资料重述链路，而不是普通教学策略 provenance 的一部分。该策略不得被要求返回新的 `source_subtitle_ids` 或 `source_slide_ids` 字段，也不得因为缺少这些字段而被判定为不合法。

#### Scenario: 原始资料重述策略保持现有独立输出形态
- **WHEN** `raw_material_restatement` 为某个 period 生成 fragment
- **THEN** 系统继续接受其现有输出契约
- **AND** 系统不要求该 fragment 填充普通策略 provenance 字段

#### Scenario: 普通策略 provenance 不影响原始资料重述展示
- **WHEN** 最终 section 中包含 `raw_material_restatement` 对应的内容
- **THEN** 系统继续按现有原始资料重述链路展示该内容
- **AND** 不因为本次 provenance 能力而改变其正文角色

### Requirement: section 正文引用必须继续保持 fragment 级语义
系统 MUST 继续使用 fragment 级 `cite_id` 表达 section 与来源之间的关系。最终 section 正文不得因为 fragment provenance 的引入而要求出现字幕级或 PPT 级 cite；section 到底层字幕 / PPT 的访问 MUST 通过“section cite -> fragment -> provenance”链路完成。

#### Scenario: section 仍通过 fragment cite 连接来源
- **WHEN** 组合阶段为某个 section 生成正文与 cite 关系
- **THEN** 系统继续只在 section 层使用 fragment 级 `cite_id`
- **AND** 系统不要求在正文中直接写入字幕级或 PPT 级 cite

#### Scenario: section 可以通过 fragment provenance 下钻到底层来源
- **WHEN** 下游系统根据某个 section 的 `source_fragment_ids` 查找来源详情
- **THEN** 它必须能够从对应 fragment 中继续获得该 fragment 的字幕与 PPT provenance

### Requirement: viewer cite 来源详情必须显示 fragment 对应的字幕与 PPT 来源
viewer/BFF MUST 在 cite 来源详情 DTO 中透传 fragment provenance，使前端在用户点击 fragment 级 cite 后，能够查看该 fragment 引用的字幕与 PPT 来源明细。若某个 fragment 不包含 provenance，viewer MUST 回退为现有的 fragment 文本详情展示，而不得导致接口失败。

#### Scenario: cite 弹窗展示 fragment 的字幕与 PPT 来源
- **WHEN** 用户点击一个普通策略 fragment 对应的 cite
- **THEN** viewer 返回的 citation source 必须包含该 fragment 的字幕与 PPT 来源明细
- **AND** 前端无需再从 fragment 正文中解析这些来源

#### Scenario: cite 弹窗不展示其他 fragment 的 provenance
- **WHEN** 用户点击某个 `cite_id` 打开 cite 弹窗
- **THEN** 系统只返回该 `cite_id` 对应 fragment 的 provenance 明细
- **AND** 系统不得自动附带同一 section 中其他 fragment 的 provenance 聚合结果

#### Scenario: 历史产物缺少 provenance 时保持兼容
- **WHEN** viewer 读取的历史 `learning_material.json` 中 fragment 不包含 provenance 字段
- **THEN** cite 来源详情仍必须可正常显示 fragment 的现有文本信息
- **AND** 系统不得因为缺少 provenance 字段而报错

