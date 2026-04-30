## ADDED Requirements

### Requirement: viewer API 必须提供 cite 短类别标签
系统 MUST 在 viewer citation source 中为可识别的 fragment 来源提供面向正文展示的短类别标签。该标签 MUST 是稳定、简短、面向用户的中文类别，而不是直接暴露内部策略名称。

#### Scenario: 可识别策略返回短类别
- **WHEN** viewer API 构造某个 section 的 `citation_sources`
- **AND** 对应 fragment 的策略或来源标签属于系统已知类别
- **THEN** 该 citation source 必须包含短类别标签
- **AND** 该标签必须适合在正文 inline cite token 中展示

#### Scenario: 未知策略保守回退
- **WHEN** viewer API 遇到未知策略、未知来源标签或无法确定类别的历史 fragment
- **THEN** 系统不得编造短类别标签
- **AND** citation source 必须仍然保留原有 `cite_id`、策略元信息和来源详情

### Requirement: 正文 cite token 必须同时展示短类别和 cite id
viewer 前端 MUST 在正文 inline cite token 中优先展示 citation source 提供的短类别标签与原始 `cite_id`。短类别只影响展示文本，不得改变点击、hover、pinned 弹窗定位所使用的 `cite_id`。

#### Scenario: 单个 cite 展示类别和 id
- **WHEN** 正文内容包含 `[cite:F0001]`
- **AND** `F0001` 对应 citation source 的短类别标签为 `问答`
- **THEN** viewer 必须把该 inline cite token 展示为包含 `问答 F0001` 的可点击标记
- **AND** 点击该 token 时必须继续以 `F0001` 打开对应 cite 来源详情

#### Scenario: 多 cite 分别展示各自类别
- **WHEN** 正文内容包含 `[cite:F0001,F0002]`
- **AND** `F0001` 和 `F0002` 分别拥有不同短类别标签
- **THEN** viewer 必须在同一 cite 组内分别展示每个 cite 的短类别和 `cite_id`
- **AND** 每个 cite token 必须继续独立点击并定位到自己的 citation source

#### Scenario: 缺少短类别时显示裸 cite id
- **WHEN** 正文内容包含某个 cite id
- **AND** 前端无法从 `citation_sources` 中取得该 cite 的短类别标签
- **THEN** viewer 必须回退显示该 cite id 本身
- **AND** 不得因为短类别缺失导致正文渲染失败或 cite token 不可点击

### Requirement: cite 存储与解析协议必须保持稳定
系统 MUST 继续使用 `[cite:F0001]` 和 `[cite:F0001,F0002]` 作为 `content_with_cite`、LLM composition 输出和 citation span 解析的规范语法。短类别标签 MUST NOT 写入 `content_with_cite` 的 cite 标记内部。

#### Scenario: content_with_cite 保持原始 cite 语法
- **WHEN** 系统生成或读取最终 section 的 `content_with_cite`
- **THEN** cite 标记必须继续只包含 fragment `cite_id`
- **AND** 不得要求出现 `[cite:问答:F0001]`、`[cite:FAQ-F0001]` 或其他包含展示类别的新语法

#### Scenario: citation span 继续使用原始 cite id
- **WHEN** 系统解析带 cite 的 Markdown 并生成 `citation_spans` 与 `source_fragment_ids`
- **THEN** 解析结果必须继续以原始 `cite_id` 表达来源关系
- **AND** 短类别标签不得参与 provenance 主键、span 偏移或来源查找计算
