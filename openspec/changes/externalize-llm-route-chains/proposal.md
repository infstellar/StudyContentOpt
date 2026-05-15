## Why

`SCO_LLM_OPERATION_ROUTE_CHAINS` 已经承载 operation 到候选模型路由链的结构化配置，单行 JSON 在 `.env` 中难以阅读、审查、注释和维护。随着需要配置 fallback 的 operation 增多，应把非密钥型路由策略迁移到结构化配置文件，同时保留现有环境变量入口以避免破坏当前部署。

## What Changes

- 新增一个可选配置项，用于指定 LLM operation 路由链配置文件路径。
- 支持从结构化文件加载 `llm_operation_route_chains`，目标格式优先采用 YAML，并保留 JSON 兼容空间。
- 保留现有 `SCO_LLM_OPERATION_ROUTE_CHAINS` 单行 JSON 配置能力，作为显式覆盖入口。
- 明确配置合并与优先级：显式环境变量优先于文件配置，文件配置优先于默认空配置。
- 更新示例配置与文档，避免 `.env.example` 中继续维护超长单行路由链。
- 增加测试覆盖，验证文件加载、环境变量覆盖、缺失文件处理和无效文件错误提示。

## Capabilities

### New Capabilities

- `llm-route-chain-configuration`: 定义 operation 路由链可以从结构化配置文件加载，并与现有环境变量配置形成稳定优先级。

### Modified Capabilities

- 无。

## Impact

- 影响配置层：`AppSettings` 需要增加路由链文件路径配置，并在初始化阶段加载/合并文件内容。
- 影响 provider 层的输入来源，但不改变路由解析后的行为契约。
- 影响 `.env.example` 和配置文档，需要把长 JSON 示例迁移为文件路径示例与 YAML 示例。
- 可能新增或显式声明 `PyYAML` 依赖；项目锁文件中已存在该依赖，但需要确认运行时依赖声明是否覆盖生产安装。
