## ADDED Requirements

### Requirement: Request bucket cache identity
LLM 缓存系统 SHALL 使用由 `cache_version`、`operation_name`、`schema_hash` 与归一化 `request` 构成的 request bucket identity 定位缓存候选集合。

#### Scenario: Same request enters same bucket across similar models
- **WHEN** 两次结构化 LLM 调用拥有相同 `cache_version`、`operation_name`、`schema_hash` 与归一化 `request`，但模型名不同
- **THEN** 系统 MUST 将两次调用定位到同一个 request bucket

#### Scenario: Different schema enters different bucket
- **WHEN** 两次结构化 LLM 调用拥有相同 `operation_name` 与归一化 `request`，但 `schema_hash` 不同
- **THEN** 系统 MUST 将两次调用定位到不同 request bucket

#### Scenario: Different operation enters different bucket
- **WHEN** 两次结构化 LLM 调用拥有相同 `schema_hash` 与归一化 `request`，但 `operation_name` 不同
- **THEN** 系统 MUST 将两次调用定位到不同 request bucket

### Requirement: Multiple cache candidates per request bucket
LLM 缓存系统 SHALL 支持在同一个 request bucket 下保存多条候选缓存条目，并 MUST 避免不同模型或路由写入互相覆盖。

#### Scenario: Distinct route writes append candidates
- **WHEN** 同一个 request bucket 已存在一个模型或路由的缓存条目，另一个不同模型或路由产生新的有效响应
- **THEN** 系统 MUST 保留已有条目并追加或保存新的候选条目

#### Scenario: Candidate metadata is persisted
- **WHEN** 系统写入一条缓存候选
- **THEN** 候选条目 MUST 保存足以进行命中策略判断的元数据，至少包括 provider、model、model_role、credential_source、base_url、schema_name、schema_hash 与 response

### Requirement: Conservative default cache matching
LLM 缓存系统 SHALL 在未配置宽松命中策略时，仅复用与当前调用路由精确匹配且校验通过的候选条目。

#### Scenario: Exact candidate is reused
- **WHEN** request bucket 中存在 provider、model、model_role、credential_source 与 base_url 均匹配当前调用的候选条目
- **THEN** 系统 MUST 在 schema 校验和业务级校验通过后返回该缓存响应

#### Scenario: Different model is not reused by default
- **WHEN** request bucket 中只有 model 不同的候选条目，且未配置允许该模型差异的命中策略
- **THEN** 系统 MUST 将本次调用视为缓存未命中并执行真实模型调用

### Requirement: Explicit strategy cache matching
LLM 缓存系统 SHALL 允许通过 env / `.env` 中的显式策略复用非精确匹配的候选条目，并 MUST 在策略判断后仍执行结构与业务校验。

#### Scenario: Equivalent model candidate is reused
- **WHEN** request bucket 中存在与当前模型属于同一显式等价组的候选条目，且其他策略约束满足
- **THEN** 系统 MUST 允许复用该候选条目，并记录本次命中使用了兼容模型策略

#### Scenario: Compatible operation is required
- **WHEN** 当前模型与候选模型属于同一显式等价组，但当前 `operation_name` 未配置允许使用该等价组
- **THEN** 系统 MUST NOT 复用该非精确候选条目

#### Scenario: Runtime config controls compatibility
- **WHEN** env / `.env` 配置变更了模型等价组或 operation 允许范围
- **THEN** 系统 MUST 使用当前运行时配置执行新的兼容命中判断，而不是使用缓存文件中的历史策略

#### Scenario: Implicit model similarity is ignored
- **WHEN** 两个模型名看起来相近但未被显式配置为等价
- **THEN** 系统 MUST NOT 仅凭名称相似复用候选条目

### Requirement: Cache entries store facts not policy
LLM 缓存系统 SHALL 在缓存候选条目中保存实际调用事实与响应，并 MUST NOT 将“是否允许兼容复用”的策略规则作为候选条目的一部分持久化。

#### Scenario: Candidate contains source facts
- **WHEN** 系统写入缓存候选条目
- **THEN** 候选条目 MUST 保存实际来源的 provider、model、model_role、credential_source、base_url、schema 信息与 response

#### Scenario: Candidate excludes compatibility policy
- **WHEN** 系统写入缓存候选条目
- **THEN** 候选条目 MUST NOT 保存模型等价组或 operation 允许范围等运行策略

### Requirement: Cache validation and bad candidate handling
LLM 缓存系统 SHALL 在返回任何候选缓存前验证响应结构，并在提供业务级 `response_validator` 时执行该校验。

#### Scenario: Structurally invalid candidate is ignored
- **WHEN** request bucket 中的候选响应无法通过目标 Pydantic schema 校验
- **THEN** 系统 MUST 忽略该候选并继续查找其他候选或执行真实模型调用

#### Scenario: Semantically invalid candidate is removed or ignored
- **WHEN** request bucket 中的候选响应通过 schema 校验但未通过业务级 `response_validator`
- **THEN** 系统 MUST 不返回该候选，并 MUST 避免该候选继续污染后续命中

### Requirement: Cache hit observability
LLM 缓存系统 SHALL 在命中缓存时记录命中条目的真实来源与命中策略。

#### Scenario: Exact hit logs source metadata
- **WHEN** 系统命中精确匹配缓存候选
- **THEN** 日志或调试信息 MUST 包含候选条目的 provider、model、credential_source、base_url 与 cache match strategy

#### Scenario: Compatible hit logs strategy
- **WHEN** 系统通过显式兼容策略命中非精确候选
- **THEN** 日志或调试信息 MUST 标明当前调用模型、缓存来源模型以及使用的兼容命中策略

### Requirement: Legacy cache non-compatibility
LLM 缓存系统 SHALL NOT 在新 request bucket 未命中时读取旧完整身份 key 缓存文件，并 MUST 将旧格式缓存视为自然失效。

#### Scenario: Legacy exact cache is ignored
- **WHEN** 新 request bucket 中没有可用候选，但旧完整身份 key 对应的缓存文件存在
- **THEN** 系统 MUST NOT 读取或复用该旧缓存文件，并 MUST 执行真实模型调用

#### Scenario: New response creates new bucket candidate
- **WHEN** 因旧格式缓存自然失效而执行真实模型调用并获得有效响应
- **THEN** 系统 MUST 将新响应写入 request bucket 候选条目，而不是迁移或修改旧缓存文件
