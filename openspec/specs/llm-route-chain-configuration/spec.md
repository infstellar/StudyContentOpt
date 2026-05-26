# llm-route-chain-configuration Specification

## Purpose
TBD - created by archiving change externalize-llm-route-chains. Update Purpose after archive.
## Requirements
### Requirement: 系统必须支持从结构化文件加载 LLM operation 路由链

系统 MUST 提供配置项指定 LLM operation 路由链文件路径，并在构造应用配置时把文件内容解析为 `llm_operation_route_chains`。文件顶层 MUST 表示 operation name 到有序路由列表的映射，路由项 MUST 使用与现有 `LLMOperationOverride` 一致的字段语义。

#### Scenario: 从 YAML 文件加载路由链

- **WHEN** 用户设置 `SCO_LLM_OPERATION_ROUTE_CHAINS_FILE` 指向一个合法 YAML 文件，且未设置 `SCO_LLM_OPERATION_ROUTE_CHAINS`
- **THEN** 系统必须把 YAML 中的 operation 路由列表加载到 `settings.llm_operation_route_chains`

#### Scenario: 保持路由顺序

- **WHEN** 路由链文件中某个 operation 配置了多个候选路由
- **THEN** 系统必须按文件中的顺序保留这些路由，第一项作为主路由，后续项作为 fallback 候选

#### Scenario: 从 JSON 文件加载路由链

- **WHEN** 用户设置 `SCO_LLM_OPERATION_ROUTE_CHAINS_FILE` 指向一个合法 JSON 文件，且未设置 `SCO_LLM_OPERATION_ROUTE_CHAINS`
- **THEN** 系统必须把 JSON 中的 operation 路由列表加载到 `settings.llm_operation_route_chains`

### Requirement: 显式环境变量必须整体覆盖文件配置

当 `SCO_LLM_OPERATION_ROUTE_CHAINS` 与 `SCO_LLM_OPERATION_ROUTE_CHAINS_FILE` 同时存在时，系统 MUST 使用 `SCO_LLM_OPERATION_ROUTE_CHAINS` 解析出的完整路由链作为最终配置。系统 MUST NOT 将环境变量和文件内容按 operation 或字段进行隐式合并。

#### Scenario: 环境变量覆盖文件

- **WHEN** 文件中为 `within_period_composition` 配置了 Gemini 主路由，且 `SCO_LLM_OPERATION_ROUTE_CHAINS` 为同一 operation 配置了 OpenAI 主路由
- **THEN** `settings.llm_operation_route_chains["within_period_composition"]` 必须只包含环境变量中的 OpenAI 路由链

#### Scenario: 环境变量为空对象时覆盖文件为空配置

- **WHEN** 用户同时设置了合法路由链文件和 `SCO_LLM_OPERATION_ROUTE_CHAINS={}`
- **THEN** 系统必须把最终 `settings.llm_operation_route_chains` 解析为空字典

### Requirement: 路由链文件错误必须在配置构造阶段显式失败

当用户设置了 `SCO_LLM_OPERATION_ROUTE_CHAINS_FILE`，但文件不存在、扩展名不受支持、内容无法解析或内容不符合 `dict[str, list[LLMOperationOverride]]` 结构时，系统 MUST 在应用配置构造阶段抛出明确错误。系统 MUST NOT 静默忽略错误并回退为空路由链。

#### Scenario: 文件不存在时报错

- **WHEN** `SCO_LLM_OPERATION_ROUTE_CHAINS_FILE` 指向不存在的文件
- **THEN** 系统必须抛出包含该路径的配置错误

#### Scenario: 文件格式无效时报错

- **WHEN** `SCO_LLM_OPERATION_ROUTE_CHAINS_FILE` 指向无法解析的 YAML 或 JSON 文件
- **THEN** 系统必须抛出说明解析失败的配置错误

#### Scenario: 文件结构无效时报错

- **WHEN** 路由链文件顶层不是对象，或某个 operation 的值不是路由项列表
- **THEN** 系统必须抛出说明结构校验失败的配置错误

### Requirement: 示例配置必须把路由策略与密钥配置分离

项目示例配置 MUST 展示使用结构化文件维护 operation 路由链，并继续通过 `.env` 维护 API key、base URL 和其他环境相关配置。示例 MUST NOT 在路由链文件中放置真实密钥。

#### Scenario: `.env.example` 使用文件路径示例

- **WHEN** 维护者查看 `.env.example`
- **THEN** 文件中必须展示 `SCO_LLM_OPERATION_ROUTE_CHAINS_FILE` 的使用方式，而不是维护超长单行路由链 JSON

#### Scenario: 路由链示例文件不包含密钥

- **WHEN** 维护者查看路由链示例 YAML 或 JSON 文件
- **THEN** 示例文件必须只包含 provider、model、credential_source、base_url 或 use_responses_api 等路由描述字段，不得包含 API key 字段

### Requirement: 新增 LLM 调用层必须显式维护路由链

当系统新增或重命名任何会触发 LLM 调用的层、`operation_name`、策略执行层或 provider 调用入口时，变更 MUST 同步维护 `config/llm_route_chains.yaml` 和 `config/llm_route_chains.example.yaml` 中的对应 operation 路由。OpenSpec 变更的 design MUST 列出新增或重命名的 operation name；tasks MUST 包含路由链检查与更新任务。若某个新增调用点有明确理由不进入路由链，变更 MUST 在 design 或 tasks 中记录原因。

#### Scenario: 新增 period 级 LLM 层时同步路由链

- **WHEN** 变更新增一个 period 级 LLM 调用层，例如 `period_section_plan`
- **THEN** 变更必须在路由链配置和示例配置中写入该 operation 的主路由或 fallback 路由
- **AND** tasks 必须包含路由链同步检查项，防止实现完成后遗漏配置入口

#### Scenario: 新增调用点无需进入路由链时记录原因

- **WHEN** 变更新增一个 LLM 调用点，但维护者判断它不应使用 operation 路由链
- **THEN** design 或 tasks 必须说明不写入 `llm_route_chains` 的原因
- **AND** 该原因必须足以让后续维护者判断这是有意设计，而不是遗漏配置
