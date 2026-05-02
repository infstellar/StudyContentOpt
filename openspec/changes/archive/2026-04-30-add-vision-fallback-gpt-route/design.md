## Context

当前 provider 层已经具备按 `operation_name` 解析路由链的能力：`resolve_model_routes()` 可以为一次调用返回主路由与后备路由列表，`invoke_structured_output_with_cache()` 也已经按路由顺序执行调用与异常处理。但现有实现默认所有 OpenAI-compatible 路由共享同一个 API key，并且在主路由失败后会对所有异常一视同仁地继续下一条路由，缺少“仅针对带图请求、仅针对上游故障”的定向恢复能力。

本次需求的特殊点在于：失败集中发生在带图片的视觉结构化请求，且我们已经验证同一批失败 payload 在备用 GPT key 下能够成功完成。因此设计需要同时解决三件事：第一，为 fallback 路由提供独立凭证；第二，确保只有符合条件的视觉请求才进入 fallback；第三，补足 warning / success 日志和缓存隔离，避免主路由与 fallback 结果混淆。

## Goals / Non-Goals

**Goals:**
- 为所有带图片的视觉请求提供“主路由失败后自动切换到稳定 GPT 路由重试一次”的能力。
- 仅在明确属于上游/网关故障的异常场景下触发 fallback，避免掩盖本地实现或业务数据问题。
- 允许 fallback 路由使用独立 OpenAI-compatible API key，同时继续复用现有 route chain 配置能力。
- 在进入 fallback 与 fallback 成功时输出显著、可检索的日志。
- 保证缓存键能够区分主路由与 fallback 路由，避免同一请求在不同凭证路径下共享缓存。

**Non-Goals:**
- 不改变当前“不带图片请求默认先走主路由”的执行策略。
- 不为所有 provider 引入统一的多层凭证编排系统，本次仅覆盖 OpenAI-compatible 视觉请求的 fallback 诉求。
- 不修改业务层 strategy 的 prompt、图片选择逻辑或调用方式。
- 不在本次变更中引入“多图请求直接预分流到 fallback”的新策略。

## Decisions

### 决策一：在 provider 层实现 fallback，而不是在 strategy 层对视觉策略单独分支

选择在 `invoke_structured_output_with_cache()` 内统一判定是否进入 fallback，而不是在 `assembly/strategies/base.py` 等业务层代码对 `strategy_execution_vision_*` 单独写分支。这样可以直接复用现有 route chain、缓存和结构化调用封装，避免每个视觉节点各自复制错误分类与重试逻辑。

备选方案：
- 在 strategy 层按 `operation_name.startswith("strategy_execution_vision_")` 手工改用备用 key。优点是改动直观；缺点是只覆盖单一路径，后续 slide-processing 等带图调用仍会重复实现。
- 在 CLI 或 settings 层根据图片数量直接改写默认 key。优点是实现快；缺点是粒度太粗，难以只对“失败后 fallback”生效。

### 决策二：使用“带图输入检测 + 上游故障分类”作为 fallback 触发条件

新增一个 provider 层辅助判定：
- 先检测本次 `invoke_input` 是否包含图片 content part
- 再判断本次异常是否属于可恢复的上游故障

只有两者同时成立时，才允许继续下一条 fallback 路由。这样可以满足当前“只要带图都允许 fallback”的产品要求，同时避免 schema 校验错误、本地参数错误等问题被静默吞掉。

备选方案：
- 仅按 `model_role == "vision"` 决定是否 fallback。优点是实现简单；缺点是无法区分纯文本视觉请求与真正带图请求。
- 对所有异常都允许 fallback。优点是恢复率可能更高；缺点是会掩盖本地 bug，降低排错透明度。

### 决策三：为 fallback 路由增加独立的 URL 与凭证，并把路由身份纳入缓存身份

为了支持“fallback 走另一条更稳定的 OpenAI-compatible 接口”的场景，provider 层需要引入显式的 fallback 路由身份能力。推荐方案是：
- 在配置层新增独立的 fallback OpenAI-compatible `base_url` 与 `api_key` 配置项
- 在 `ResolvedModelRoute` 中增加一个轻量的路由身份字段，用于区分主路由和 fallback 路由
- 在构造 OpenAI / ChatOpenAI 客户端时，依据该路由身份选择主路由或 fallback 路由对应的 `base_url` 与 `api_key`
- 在缓存 identity 中纳入该路由身份，避免主路由和 fallback 结果共用缓存

备选方案：
- 在 route chain 的 JSON 中直接写入 raw key 与 raw URL。优点是灵活；缺点是安全性和可维护性较差。
- 不区分缓存身份，允许 fallback 结果覆盖主路由缓存。优点是实现更快；缺点是会让“主路由是否真正健康”失去可观察性。

### 决策四：日志分为“显著 warning”与“fallback 成功 info”两层

实现时需要新增两类明确日志：
- 主路由失败、即将切换 fallback：输出显著 warning，固定关键词便于 grep
- fallback 成功返回：输出 info，明确标记 `used_fallback=true`

日志字段至少包括：
- `operation_name`
- `model_role`
- `model`
- `image_count`
- `route_index`
- `route_count`
- `primary_base_url`
- `fallback_base_url`
- `error_type`
- `duration_ms`

备选方案：
- 只保留当前的 “Structured model route failed” 普通 warning。优点是实现少；缺点是无法快速区分“普通失败”与“已切到 fallback”。

## Risks / Trade-offs

- [风险] fallback 只在主路由完全失败后才触发，带图请求在高并发下仍可能先消耗一次较长失败等待。  
  → Mitigation：把 fallback 触发限制为单次重试，并保持 timeout / retry 配置可控，避免级联放大排队时间。

- [风险] 如果错误分类过宽，可能把本地 bug 当成上游故障自动重试。  
  → Mitigation：将 fallback 触发收敛为明确的上游故障类异常，并对 schema / validator / 参数错误直接抛出。

- [风险] 引入独立 fallback URL 与 key 后，如果缓存和日志不区分主路由与 fallback，会让排障变得困难。  
  → Mitigation：在 `ResolvedModelRoute` 和缓存 identity 中加入路由身份标识，并在成功日志中显式记录 `used_fallback=true`。

- [风险] 现有 route chain 也服务于其他操作，如果凭证切换逻辑写得过于宽泛，可能影响非带图请求。  
  → Mitigation：把 fallback 入口绑定到“带图片请求 + OpenAI-compatible + route_index > 1 + 上游故障”四个条件同时成立。

## Migration Plan

1. 在配置层增加 fallback OpenAI-compatible `base_url`、`api_key` 与相关路由标识能力。
2. 在 provider 层补充带图请求检测、上游故障分类、fallback 客户端构造与显著日志。
3. 为带图视觉结构化请求配置主路由 + fallback 路由链。
4. 使用已复现失败的 `strategy_execution_vision_faq` 与 `strategy_execution_vision_multi_perspective` 两个 payload 进行验证。
5. 上线后通过 warning / info 日志观察 fallback 命中率；若出现异常可通过移除 fallback key 或 route chain 配置快速回滚到当前行为。

## Open Questions

- fallback 路由身份是通过“单独 settings 字段”还是“route override 中的显式路由字段”表达，需在实现时做一次最终取舍。
- 是否需要把 fallback 命中情况同步写入缓存元数据或调试工件，以支持后续离线分析，目前不是强制要求。
