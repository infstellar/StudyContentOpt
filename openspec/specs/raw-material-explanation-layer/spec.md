# raw-material-explanation-layer Specification

## Purpose
定义原始资料解释层的独立建模、引用展示与正文隔离规则，确保字幕解释与 slide canonical semantics 能服务 viewer 解释展示，但不反向污染正文策略生成。

## Requirements
### Requirement: 系统必须将原始资料解释层与正文策略层硬分离
系统 MUST 将原始资料解释相关数据建模为独立的原始资料解释层，而不能继续把它作为必选教学策略、正文融合输入或正文 section 核心对象的一部分。正文策略层 MUST 继续以原始字幕与 canonical slide semantics 为生成依据；原始资料解释层 MUST 通过稳定的 `period_id`、`subtitle_id` 与 `slide_id` 与原始来源建立关联，但不得反向作为正文生成输入。

#### Scenario: 同一 period 同时存在正文层与解释层
- **WHEN** 某个 period 同时生成正文 section 和原始资料解释内容
- **THEN** 系统必须把两者写入不同的语义通道
- **AND** 正文融合链路不得把原始资料解释层当作普通策略片段再次编排

#### Scenario: 正文策略继续直接消费原始来源
- **WHEN** 正文策略为某个 period 生成 fragment
- **THEN** 系统必须继续以原始字幕与 canonical slide semantics 作为输入依据
- **AND** 系统不得要求正文策略读取字幕解释单元作为额外生成前置条件

### Requirement: 系统必须为字幕产出独立解释单元
系统 MUST 为当前 period 中的每条可解释字幕提供独立的解释单元，并通过 `subtitle_id` 与原始字幕建立一一对应的锚点关系。每个字幕解释单元 MUST 至少表达“解释文本”或“omission 原因”之一，以支持 viewer 在 cite companion 中按原始字幕定位解释内容。

#### Scenario: 字幕解释单元按原始字幕锚点组织
- **WHEN** 某个 period 包含多条字幕记录
- **THEN** 系统必须能够按 `subtitle_id` 返回对应的解释单元
- **AND** 每个解释单元都必须能回指到原始字幕文本与时间范围

#### Scenario: 某条字幕不适合展开时记录 omission
- **WHEN** 某条字幕被判定为重复、寒暄、过渡或不值得展开
- **THEN** 系统必须为该字幕保留可读取的 omission 信息
- **AND** viewer 不得把这类缺省解释误判为数据缺失或系统错误

### Requirement: 系统必须将 slide 的 canonical semantics 作为唯一解释底座
系统 MUST 保留现有 slide 理解产物作为单页 slide 的 canonical semantics，并将其同时用于下游策略消费与 viewer 中的 slide 解释性展示。系统 MUST NOT 为同一页 slide 再引入第二份独立的 LLM“用户解释”结果，以免出现解释冲突。

#### Scenario: 下游策略与 viewer 复用同一份 slide semantics
- **WHEN** 某页 slide 已经拥有 `vlm_summary`、`visual_entities` 与 `formula_notes`
- **THEN** 正文策略必须继续复用这些字段作为课件参考
- **AND** viewer 在展示 slide 解释时也必须复用同一份语义结果，而不是依赖另一份生成文本

#### Scenario: slide 解释展示不新增第二次 LLM 调用
- **WHEN** viewer 需要展示某页 slide 的解释内容
- **THEN** 系统必须基于已有 canonical slide semantics 组织展示
- **AND** 不得仅为用户展示目的再额外生成第二份 slide 解释结果

### Requirement: viewer 必须在 cite companion 中同时展示原始内容与解释内容
当正文引用命中字幕或 slide 原始来源时，viewer MUST 在引用详情中同时呈现原始内容与对应解释内容，并用清晰的分组或布局区分两者的角色。系统 MUST 允许字幕解释与 slide 解释在语义上重复存在；这种重复不得被视为错误。

#### Scenario: 引用字幕时同时显示原始字幕与解释
- **WHEN** 用户点击一个引用了某条原始字幕的 cite token
- **THEN** viewer 必须显示该字幕的原始文本与时间范围
- **AND** viewer 必须同时显示与该 `subtitle_id` 对应的解释内容或 omission 信息

#### Scenario: 引用 slide 时同时显示原始 slide 与解释投影
- **WHEN** 用户点击一个引用了某页 slide 的 cite token
- **THEN** viewer 必须显示该 slide 的原始文字信息或等价原始锚点
- **AND** viewer 必须同时显示由 canonical slide semantics 投影得到的解释内容

#### Scenario: 历史产物缺失解释层时保持原始来源回退
- **WHEN** viewer 读取的历史产物仍只包含原始来源信息而不包含新的原始资料解释层
- **THEN** viewer 必须继续显示原始来源详情
- **AND** 页面不得因缺失解释内容而报错或中断阅读

### Requirement: period 开头 companion block 必须作为解释层派生视图存在
系统 MAY 保留当前 period 开头的 companion block 展示位，但该 block MUST 被视为原始资料解释层的独立派生视图，而不是正文核心 section。其展示位置可以保持不变，但其存在与否不得改变正文 section 的组织语义。

#### Scenario: period 页面保留 companion block 展示位
- **WHEN** 当前 period 存在可展示的原始资料解释内容
- **THEN** viewer 可以在 period 开头保留 companion block 的展示位置
- **AND** 该 block 的内容必须来自原始资料解释层，而不是通过正文 section 再次回推

#### Scenario: companion block 不再被当作正文主线
- **WHEN** 系统计算正文层结构或下游读取正文 section 列表
- **THEN** companion block 不得被当作正文主线 section 的一部分
- **AND** 依赖正文 section 的后续逻辑不得把 companion block 视作等价正文
