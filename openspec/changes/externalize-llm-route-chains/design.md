## Context

当前 `AppSettings.llm_operation_route_chains` 通过 `SCO_LLM_OPERATION_ROUTE_CHAINS` 从 `.env` 读取一整段 JSON。该配置用于 provider 层按 operation 解析“主路由 + fallback 路由”的候选列表，是结构化策略配置，不包含 API key 等敏感值。随着配置的 operation 增多，单行 JSON 难以维护，也不利于在 review 中定位单个 operation 的路由变更。

本变更希望把大块路由策略移到独立配置文件中，让 `.env` 只保留密钥、URL、部署开关和文件路径等环境相关信息。

## Goals / Non-Goals

**Goals:**

- 支持通过一个新配置项指定 operation 路由链文件。
- 支持以 YAML 作为主要文件格式表达 `dict[str, list[LLMOperationOverride]]`。
- 保持现有 `SCO_LLM_OPERATION_ROUTE_CHAINS` 可用，并定义其相对文件配置的优先级。
- 复用现有 `LLMOperationOverride` 校验逻辑，确保文件和环境变量最终进入同一套类型约束。
- 更新示例配置，降低 `.env.example` 的阅读和维护成本。

**Non-Goals:**

- 不改变 provider 层的路由选择、fallback 触发条件、缓存隔离或日志行为。
- 不把 API key、fallback key 等敏感信息迁入路由链文件。
- 不引入运行时热加载；配置仍在应用启动或 settings 构造时解析。
- 不移除旧的 `SCO_LLM_OPERATION_ROUTE_CHAINS` 环境变量。

## Decisions

1. 新增 `llm_operation_route_chains_file: Path | None` 配置项

   `.env` 中使用 `SCO_LLM_OPERATION_ROUTE_CHAINS_FILE=config/llm_route_chains.yaml` 指向文件。路径为相对路径时，按当前工作目录解析，和现有 `.env` 中其他路径配置保持一致。

   替代方案是约定固定文件名并自动读取，例如 `config/llm_route_chains.yaml`。固定文件名更少配置，但会让不同部署环境难以显式禁用或替换，因此采用显式路径。

2. 文件内容直接映射 `llm_operation_route_chains`

   文件顶层 MUST 是 operation name 到路由列表的映射，每个路由项字段沿用 `LLMOperationOverride`：`provider`、`model`、`base_url`、`credential_source`、`use_responses_api`。这样 provider 层无需理解文件来源，只消费已经校验过的 settings 字段。

   替代方案是在文件中增加额外顶层键，例如 `route_chains:`。该方式更适合未来承载多类 LLM 配置，但会让当前迁移多一层样板。当前先保持文件只表达这一类配置。

3. YAML 作为推荐格式，JSON 作为兼容格式

   实现优先根据扩展名加载：`.yaml`/`.yml` 使用 YAML，`.json` 使用 JSON。若扩展名未知，可以报出明确错误，避免误读配置。

   YAML 便于多行、注释和 review，适合人工维护的路由策略；JSON 保留给自动生成或现有配置迁移。

4. 环境变量显式覆盖文件配置

   解析优先级为：`SCO_LLM_OPERATION_ROUTE_CHAINS` > `SCO_LLM_OPERATION_ROUTE_CHAINS_FILE` > 默认空字典。只要显式设置了 `SCO_LLM_OPERATION_ROUTE_CHAINS`，系统 MUST 使用该值作为最终路由链配置，而不是与文件逐 operation 合并。

   不做深度合并的原因是避免“某些 operation 来自文件、某些 operation 来自 env”的隐式状态导致排查困难。需要局部改动时，应编辑文件或显式提供完整 env JSON。

5. 解析失败应在启动阶段明确失败

   当配置了文件路径但文件不存在、格式无法解析或内容无法通过 `dict[str, list[LLMOperationOverride]]` 校验时，settings 构造 MUST 抛出明确错误。静默回退为空配置会让生产环境在没有 fallback 的情况下继续运行，风险更高。

## Risks / Trade-offs

- [风险] 生产安装中 `PyYAML` 不是直接依赖 → [缓解] 在 `pyproject.toml` 显式加入 `pyyaml`，并通过锁文件更新确认安装路径。
- [风险] 环境变量与文件同时存在时用户误以为会合并 → [缓解] 在文档、示例和错误排查说明中明确“env 整体覆盖文件”。
- [风险] 配置文件包含密钥导致泄露 → [缓解] 示例中只放 provider、model、credential_source 等非密钥字段，并说明 API key 仍放 `.env`。
- [风险] 相对路径在不同启动目录下解析不同 → [缓解] 文档要求从项目根启动时使用相对路径；如部署环境不稳定，使用绝对路径。

## Migration Plan

1. 新增 `config/llm_route_chains.example.yaml`，把当前 `.env.example` 中的长 JSON 示例迁移为多行 YAML。
2. 将 `.env.example` 中的长 `SCO_LLM_OPERATION_ROUTE_CHAINS` 替换为 `SCO_LLM_OPERATION_ROUTE_CHAINS_FILE=config/llm_route_chains.yaml` 示例。
3. 实现文件加载与校验，并保留旧环境变量解析。
4. 为已有本地 `.env` 使用者提供迁移说明：把 JSON 内容转换为 YAML 文件，然后把 `.env` 改为文件路径。
5. 回滚时删除文件路径配置，并恢复旧的 `SCO_LLM_OPERATION_ROUTE_CHAINS` JSON 即可。

## Open Questions

- 是否要提供一个命令或脚本，把现有 `SCO_LLM_OPERATION_ROUTE_CHAINS` JSON 自动转换为 YAML 文件。
- 示例文件采用 `config/llm_route_chains.example.yaml`，要求用户按环境复制为 `config/llm_route_chains.yaml` 后使用；示例文件只包含非密钥路由策略。
