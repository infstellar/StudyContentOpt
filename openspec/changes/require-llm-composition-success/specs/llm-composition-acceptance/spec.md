## ADDED Requirements

### Requirement: LLM-B composition must be accepted before final output

当一个 period 存在需要 LLM-B 组合的 composable fragments 时，系统 MUST 只接受通过业务校验的 LLM-B 组合结果。业务校验至少 MUST 确认响应包含一个或多个正文非空的 section，且这些 section 能被转换为最终 `ComposedSection`。

#### Scenario: LLM-B returns accepted sections

- **WHEN** period 内存在 composable fragments，且 LLM-B 返回至少一个正文非空并可解析为 `ComposedSection` 的 section
- **THEN** 系统 MUST 使用 LLM-B 返回的组合结果生成该 period 的最终 sections

#### Scenario: LLM-B returns empty sections

- **WHEN** period 内存在 composable fragments，且 LLM-B 返回 `sections: []`
- **THEN** 系统 MUST 拒绝该组合结果，并 MUST NOT 使用 composable fragments 的机械映射作为成功输出

#### Scenario: LLM-B returns only empty content

- **WHEN** period 内存在 composable fragments，且 LLM-B 返回的 sections 全部为空正文或仅包含空白字符
- **THEN** 系统 MUST 拒绝该组合结果，并 MUST NOT 使用 composable fragments 的机械映射作为成功输出

### Requirement: Composition failure must be explicit

当 LLM-B 组合结果未通过接受条件时，系统 MUST 记录可定位的失败信息，并使本次生成结果处于不可接受状态。失败信息 MUST 包含 period 标识和失败原因。

#### Scenario: Parser failure during LLM-B composition

- **WHEN** period 内存在 composable fragments，且 LLM-B structured output 解析失败
- **THEN** 系统 MUST 记录该 period 的 composition failure，并 MUST NOT 将 composable fragments 机械映射为成功 sections

#### Scenario: Cite validation failure during LLM-B composition

- **WHEN** LLM-B 返回的 section 包含未知 cite id、缺失必要 cite 或无法通过引用解析
- **THEN** 系统 MUST 记录该 period 的 composition failure，并 MUST NOT 接受该 LLM-B section 作为最终输出

#### Scenario: Mixed preserved and composable fragments

- **WHEN** period 同时存在 preserved fragments 和 composable fragments，且 composable fragments 的 LLM-B 组合失败
- **THEN** 系统 MUST 标记该 period composition 不可接受，并 MUST NOT 仅输出 preserved fragments 伪装为成功结果

### Requirement: Mechanical mapping boundaries are explicit

系统 MUST 仅在明确允许的路径中使用机械映射。before_all、after_all 和业务规则标记为 preserved 的 fragments 可以机械映射；within-period composable fragments MUST NOT 在 LLM-B 失败时机械映射为成功输出。

#### Scenario: Before-all fragments use mechanical mapping

- **WHEN** fragment 的输出位置为 before_all
- **THEN** 系统 MAY 使用机械映射生成 before_all sections

#### Scenario: After-all fragments use mechanical mapping

- **WHEN** fragment 的输出位置为 after_all
- **THEN** 系统 MAY 使用机械映射生成 after_all sections

#### Scenario: Preserved fragments use mechanical mapping

- **WHEN** within-period fragment 被业务规则标记为必须机械保留
- **THEN** 系统 MAY 使用机械映射保留该 fragment 的正文与 cite

#### Scenario: Composable fragments cannot fall back to mechanical mapping

- **WHEN** within-period composable fragments 的 LLM-B 组合未通过接受条件
- **THEN** 系统 MUST NOT 为这些 composable fragments 调用机械映射回退生成成功 sections

### Requirement: Compression ratio must not gate LLM-B acceptance

系统 MUST NOT 使用输入/输出长度比例作为 LLM-B composition 的独立接受条件。只要 LLM-B 组合结果通过结构、正文可用性和引用相关业务校验，系统 MUST NOT 因输出相对输入更短而拒绝该结果。

#### Scenario: LLM-B output is shorter than source fragments

- **WHEN** LLM-B 返回的 composition sections 明显短于输入 fragments，但通过结构、正文可用性和 cite 校验
- **THEN** 系统 MUST 接受该 LLM-B composition 结果

#### Scenario: Legacy compression threshold would have triggered

- **WHEN** LLM-B 返回结果低于历史压缩比例阈值，但仍通过当前 acceptance validator
- **THEN** 系统 MUST NOT 触发机械映射回退，也 MUST NOT 将该结果标记为 composition failure

### Requirement: Invalid LLM-B composition cache entries must not be reused

结构化缓存 MUST NOT 保存或复用 LLM-B composition 的业务无效响应，包括空 sections、仅空正文 sections 和无法通过 composition acceptance validator 的响应。

#### Scenario: Invalid response before cache write

- **WHEN** LLM-B 返回结构合法但业务无效的 composition 响应
- **THEN** 系统 MUST 在写入缓存前拒绝该响应

#### Scenario: Invalid cached response is encountered

- **WHEN** 系统命中已有缓存，但缓存中的 LLM-B composition 响应未通过业务校验
- **THEN** 系统 MUST 忽略或删除该缓存，并 MUST NOT 将其作为成功组合结果返回
