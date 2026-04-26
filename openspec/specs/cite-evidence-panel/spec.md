# cite-evidence-panel Specification

## Purpose
定义 viewer 中 pinned cite 详情与 hover cite 预览的证据展示契约，确保来源正文、字幕证据、PPT 证据和解释内容以稳定、可阅读的结构呈现。

## Requirements
### Requirement: viewer 必须把 pinned cite 详情展示为可阅读的证据面板
当用户固定打开某条 cite 的详情时，viewer MUST 以“来源正文 + 证据卡列表”的结构展示内容，而不能只把字幕和 PPT provenance 作为松散字段顺序罗列。来源正文 MUST 与证据列表同时可见，证据列表中的每一项 MUST 对应一个稳定的原始锚点。

#### Scenario: pinned cite 详情同时展示来源正文与证据列表
- **WHEN** 用户点击正文中的 cite token 并固定打开详情
- **THEN** viewer 必须显示该 cite 对应的 fragment 来源正文
- **AND** viewer 必须在同一弹层中显示与该 cite 关联的证据列表，而不是只显示单段来源全文

#### Scenario: 单个证据卡只表达一个原始锚点
- **WHEN** 某条 cite 同时引用多条字幕或多页 PPT
- **THEN** viewer 必须把这些来源拆成多个证据卡逐项展示
- **AND** 每个证据卡都必须能明确标识自己的字幕 id 或 slide id / page_index

### Requirement: viewer 必须在 cite 中同时展示原始锚点与解释内容
当 cite 命中字幕或 PPT 原始来源时，viewer MUST 在对应证据卡中同时展示“原始”内容与“解释”内容，并用清晰的标签或布局区分二者。缺少解释内容时，系统 MUST 回退为只展示原始锚点，而不得阻断该证据卡显示。

#### Scenario: 字幕证据卡同时展示原始字幕与解释
- **WHEN** 某条 cite 关联的字幕来源包含 explanation 或 omission 信息
- **THEN** 对应字幕证据卡必须显示原始字幕文本与时间范围
- **AND** 同一证据卡必须继续显示 explanation 或 omission 原因

#### Scenario: PPT 证据卡同时展示原始锚点与解释投影
- **WHEN** 某条 cite 关联的 slide 来源包含 `extracted_text`、`vlm_summary`、`visual_entities` 或 `formula_notes`
- **THEN** 对应 PPT 证据卡必须展示原始锚点内容与 canonical semantics 投影内容
- **AND** 字段在语义上允许重复存在，不得因为重复而省略其中一侧

#### Scenario: 缺少 explanation 时仍可展示原始证据
- **WHEN** 历史产物或当前 cite 仅提供原始字幕 / slide 锚点，而没有 explanation 字段
- **THEN** viewer 必须继续显示该原始证据卡
- **AND** 不得因 explanation 缺失而使 cite 弹层报错或空白

### Requirement: cite 中的 PPT 证据必须优先显示图片锚点
当 cite 命中 PPT 来源且 viewer 能取得对应 slide 图片时，viewer MUST 在该 PPT 证据卡中显示图片锚点，再展示抽取文字和语义摘要；若图片不可用，系统 MUST 回退为 text-only 证据卡，但不得改变其余信息结构。

#### Scenario: PPT 证据卡展示 slide 图片
- **WHEN** 某页 slide 的 cite 来源能够映射到可访问的图片 URL
- **THEN** 对应 PPT 证据卡必须显示该页图片锚点
- **AND** 该图片锚点必须与同卡中的 page_index 和 slide_id 保持一致

#### Scenario: 图片缺失时回退为 text-only 证据卡
- **WHEN** 历史产物或异常数据未提供 cite slide 的图片 URL
- **THEN** viewer 必须继续显示该页 PPT 的抽取文字、语义摘要或其他可用字段
- **AND** 不得因为图片缺失而隐藏整张 PPT 证据卡

### Requirement: hover cite 预览必须保持轻量摘要定位
hover cite 预览 MUST 继续承担“帮助用户判断是否点开”的职责，而不是复制 pinned 证据面板的完整内容。它可以展示来源摘要、策略元信息和证据计数，但 MUST NOT 强制加载完整证据卡结构。

#### Scenario: hover 预览只显示轻量信息
- **WHEN** 用户将鼠标移入正文中的 cite token
- **THEN** viewer 可以展示 preview_text、策略信息和证据数量摘要
- **AND** viewer 不得在 hover 预览中要求完整展开字幕 / PPT 证据卡列表
