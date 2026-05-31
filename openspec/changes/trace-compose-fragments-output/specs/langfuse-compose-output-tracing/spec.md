## ADDED Requirements

### Requirement: compose_fragments 写入完整业务 output

系统 SHALL 在启用 Langfuse tracing 的系统 A 主 pipeline 中，为 `compose_fragments` 组合阶段写入完整、结构化的业务 output。

#### Scenario: 成功组合后写入 sections

- **WHEN** `compose_fragments` 成功生成最终 sections
- **THEN** Langfuse 中对应业务 observation 的 output MUST 包含最终 sections 列表、section 数量、`composition_failed` 状态和 validation issues

#### Scenario: section output 包含正文和来源

- **WHEN** 系统构造 `compose_fragments` 的 Langfuse output
- **THEN** 每个 section MUST 包含可用于排查的正文、顺序、placement、period、引用 span、来源片段和策略来源信息

#### Scenario: 不直接写入完整 GraphState

- **WHEN** 系统构造 `compose_fragments` 的 Langfuse output
- **THEN** output MUST NOT 直接序列化完整 GraphState、API key、图片 base64 或完整原始字幕全集

### Requirement: compose_fragments 失败路径仍写入 output

系统 SHALL 在 `compose_fragments` 失败或部分失败时仍写入可排查的 Langfuse output，避免 observation output 显示为 `undefined`。

#### Scenario: 组合阶段部分失败

- **WHEN** 单个 period 组合失败但 `compose_fragments` 返回包含 partial sections 的状态
- **THEN** Langfuse output MUST 包含已生成的 partial sections、`composition_failed`、validation issues 和失败阶段信息

#### Scenario: 组合阶段抛出异常

- **WHEN** `compose_fragments` 在写出最终状态前抛出异常
- **THEN** 系统 MUST 尝试向 Langfuse output 写入异常类型、异常消息、已知 partial output 和失败阶段，并保持原异常语义不变

### Requirement: tracing 安全降级不影响业务结果

系统 SHALL 保证 `compose_fragments` 的 Langfuse output 写入失败不会改变课程生成结果。

#### Scenario: Langfuse 未启用

- **WHEN** Langfuse tracing 未启用或缺少凭据
- **THEN** `compose_fragments` MUST 保持现有业务行为，且不得要求 Langfuse SDK 可用

#### Scenario: Langfuse 写入失败

- **WHEN** 写入 `compose_fragments` observation output 时 Langfuse SDK 抛出异常
- **THEN** 系统 MUST 安全降级并继续返回或抛出原本的业务结果

### Requirement: 缓存命中路径仍记录业务 output

系统 SHALL 在没有真实 LLM generation observation 的情况下仍记录 `compose_fragments` 的业务 output。

#### Scenario: 组合过程复用缓存结果

- **WHEN** `compose_fragments` 内部的结构化 LLM 调用命中缓存，未触发真实模型 generation
- **THEN** Langfuse output MUST 仍包含最终组合 sections 和来源信息

#### Scenario: 全部片段机械保留

- **WHEN** `compose_fragments` 不需要触发 LLM composition 即可生成 sections
- **THEN** Langfuse output MUST 仍包含机械生成的最终 sections
