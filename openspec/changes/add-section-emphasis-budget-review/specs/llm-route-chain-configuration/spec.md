## MODIFIED Requirements

### Requirement: 新增 LLM 调用层必须显式维护路由链

当系统新增或重命名任何会触发 LLM 调用的层、`operation_name`、策略执行层或 provider 调用入口时，变更 MUST 同步维护 `config/llm_route_chains.yaml` 和 `config/llm_route_chains.example.yaml` 中的对应 operation 路由。OpenSpec 变更的 design MUST 列出新增或重命名的 operation name；tasks MUST 包含路由链检查与更新任务。若某个新增调用点有明确理由不进入路由链，变更 MUST 在 design 或 tasks 中记录原因。

#### Scenario: 新增 period section emphasis review 时同步路由链

- **WHEN** 变更新增 `period_section_emphasis_review` 这一 LLM 调用层
- **THEN** 变更必须在 `config/llm_route_chains.yaml` 和 `config/llm_route_chains.example.yaml` 中登记该 operation 的主路由或 fallback 路由
- **AND** design 必须明确列出 `period_section_emphasis_review`

#### Scenario: 新增调用点无需进入路由链时记录原因

- **WHEN** 变更新增一个 LLM 调用点，但维护者判断它不应使用 operation 路由链
- **THEN** design 或 tasks 必须说明不写入 `llm_route_chains` 的原因
- **AND** 该原因必须足以让后续维护者判断这是有意设计，而不是遗漏配置
