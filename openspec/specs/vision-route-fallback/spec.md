# vision-route-fallback Specification

## Purpose
定义带图片视觉请求在主 OpenAI-compatible 路由上游故障时的稳定 GPT fallback 契约，确保路由切换、异常边界、缓存隔离和日志观测行为一致可追踪。

## Requirements
### Requirement: 带图片的视觉请求在主路由上游故障后必须自动切换到稳定 GPT 路由
系统 MUST 对所有带图片的视觉请求执行主路由调用；当主路由因上游/网关故障失败，且已配置 fallback GPT 路由时，系统 MUST 自动使用 fallback 路由重试一次，并返回 fallback 结果。系统 MUST 将“带图片请求”判定为请求输入中包含至少一张图片 content part，而不是仅根据操作名或模型角色推断。

#### Scenario: 带图片请求在主路由 502 后切换到 fallback 并成功返回
- **WHEN** 一个带图片的视觉请求在主 OpenAI-compatible 路由上出现 `502` 或等价的上游坏网关错误，且存在可用的 fallback GPT 路由
- **THEN** 系统必须自动切换到 fallback 路由重试一次，并将 fallback 的结构化结果作为本次调用结果返回

#### Scenario: 带图片请求在主路由超时后切换到 fallback
- **WHEN** 一个带图片的视觉请求在主路由上发生超时，且存在可用的 fallback GPT 路由
- **THEN** 系统必须将该超时视为可恢复的上游故障，并继续使用 fallback 路由重试一次

#### Scenario: 不带图片的请求不因本能力默认进入 fallback
- **WHEN** 一个不带图片的请求在主路由上失败
- **THEN** 系统不得仅因为存在 fallback 路由就自动应用本能力的带图恢复逻辑

### Requirement: fallback 只能由上游故障类异常触发
系统 MUST 仅对明确属于上游/网关/容量问题的异常触发 fallback，例如 `InternalServerError`、超时、限流、兼容网关返回非法状态码或等价的空/坏响应。系统 MUST 对本地参数错误、schema 定义错误、业务级响应校验失败等非上游故障直接报错，不得自动切换 fallback。

#### Scenario: schema 校验失败时不触发 fallback
- **WHEN** 主路由返回了响应，但该响应在本地 schema 校验阶段失败
- **THEN** 系统必须直接抛出该错误，不得因为存在 fallback 路由而自动重试

#### Scenario: 业务级响应校验失败时不触发 fallback
- **WHEN** 响应通过基础 schema 校验，但未通过业务层 response validator
- **THEN** 系统必须保留原错误并停止执行，不得切换到 fallback 路由

### Requirement: fallback 路由必须支持独立 URL 与凭证并与主路由缓存隔离
系统 MUST 支持为 fallback GPT 路由配置独立的 OpenAI-compatible `base_url` 与 `api_key`。对于主路由与 fallback 路由，系统 MUST 在路由解析、客户端构造和缓存身份计算时保留可区分的路由身份标识，避免 fallback 结果与主路由结果共享同一缓存条目。

#### Scenario: fallback 客户端使用独立 URL 与 key
- **WHEN** 带图片请求在主路由失败后进入 fallback，且 fallback 路由配置了独立 `base_url` 与 `api_key`
- **THEN** 系统必须使用 fallback 路由对应的 URL 与凭证创建客户端，而不是继续复用主路由的 URL 或默认 key

#### Scenario: 主路由与 fallback 路由结果不会共享缓存
- **WHEN** 同一个请求先后在主路由与 fallback 路由上执行
- **THEN** 系统必须使用可区分的缓存身份写入与读取缓存，不得让 fallback 结果覆盖或伪装成主路由缓存结果

### Requirement: 进入 fallback 与 fallback 成功都必须输出显著日志
系统 MUST 在主路由失败并准备切换 fallback 时输出显著 warning；warning MUST 明确表明当前正在从主视觉路由切换到稳定 GPT 路由。系统 MUST 在 fallback 成功后输出可检索的 info 日志，标记本次请求实际使用了 fallback。两类日志都 MUST 包含操作名、模型、图片数量、主/备路由信息、错误类型和耗时等关键字段。

#### Scenario: 进入 fallback 时输出显著 warning
- **WHEN** 一个带图片的视觉请求因上游故障准备从主路由切换到 fallback 路由
- **THEN** 系统必须输出包含固定显著关键词的 warning，并记录 `operation_name`、`image_count`、`primary_base_url`、`fallback_base_url`、`error_type` 与 `duration_ms`

#### Scenario: fallback 成功时输出成功标记日志
- **WHEN** fallback 路由成功返回结构化结果
- **THEN** 系统必须输出一条明确标记 `used_fallback=true` 或等价语义的 info 日志，并记录本次结果来自 fallback 路由
