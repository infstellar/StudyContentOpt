## ADDED Requirements

### Requirement: 系统必须在最终学习材料产物中省略空可选字段
系统 MUST 在写出新的 `learning_material.json` 时，省略所有值为 `None` 的可选字段，而不得把这些字段序列化为显式 `null`。该规则只改变输出 JSON 形态，不改变字段在内部模型中的 optional 语义。

#### Scenario: 新产物中的空可选字段不再写出为 null
- **WHEN** assembly 为某个学习材料写出新的 `learning_material.json`
- **THEN** 值为 `None` 的可选字段必须从输出 JSON 中省略
- **AND** 已有实际值的字段必须继续按原字段名正常写出

### Requirement: viewer typed API 必须省略值为 None 的可选字段
viewer/BFF MUST 在返回 typed JSON 响应时省略值为 `None` 的可选字段，使接口输出与新的最终学习材料产物保持一致。该要求适用于基于响应模型返回的 viewer 数据接口，而不强制要求 raw 调试接口改写历史磁盘内容。

#### Scenario: viewer 详情接口省略空可选字段
- **WHEN** `/api/materials/{material_key}` 返回某个学习材料的 typed 详情
- **THEN** 响应中值为 `None` 的 optional 字段必须被省略
- **AND** 前端仍然能够按缺省 optional 字段语义正常渲染页面

#### Scenario: 材料列表接口保持同一省略规则
- **WHEN** `/api/materials` 返回材料摘要列表，且其中存在值为 `None` 的 optional 字段
- **THEN** 这些 optional 字段必须在响应 JSON 中被省略，而不是写成显式 `null`

### Requirement: 历史显式 null 产物必须继续可读
系统 MUST 继续兼容读取历史 `learning_material.json` 中已经存在的显式 `null` 字段。对于这些历史产物，后端解析、viewer 详情构造和前端渲染都不得因为字段值为 `null` 或字段缺失而失败。

#### Scenario: viewer 继续兼容历史显式 null 产物
- **WHEN** viewer/BFF 读取历史 `learning_material.json`，其中某些 optional 字段显式写为 `null`
- **THEN** 系统必须仍能成功完成解析与详情构造
- **AND** 前端页面不得因为这些字段是 `null` 或缺失而报错
