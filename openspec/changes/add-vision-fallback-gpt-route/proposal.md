## Why

当前带图片的视觉结构化请求在主 OpenAI-compatible 路由上会出现不稳定现象，已经复现到 `502`、超时等上游故障，直接影响 `strategy_execution_vision_*` 等关键流程。我们已经验证同一批失败 payload 在备用 GPT 路由上可以成功完成，因此现在需要把“失败后自动切换到稳定路由”正式纳入系统能力，降低多模态链路的中断概率。

## What Changes

- 为所有带图片的视觉请求增加“主路由失败后自动 fallback 到稳定 GPT 路由重试一次”的能力。
- 仅对明确属于上游/网关故障的异常触发 fallback，例如 `InternalServerError`、超时、限流、兼容网关返回非法状态码等。
- 对本地参数错误、schema 校验错误、业务级响应校验失败等非上游故障保留原行为，不触发 fallback。
- 在进入 fallback 时打印显著 warning，明确记录操作名、图片数量、主路由、备用路由、错误类型和耗时。
- 在 fallback 成功时打印可检索的成功日志，标记本次请求实际使用了备用路由。
- 为稳定 GPT 路由补充独立配置入口，允许使用单独的 API key / base URL / model。

## Capabilities

### New Capabilities
- `vision-route-fallback`: 为带图片的视觉请求提供失败后自动切换到稳定 GPT 路由的能力，并要求输出显著告警与成功标记日志。

### Modified Capabilities
- 无

## Impact

- 受影响代码：
  - `src/study_content_opt/providers/llm_cache.py`
  - `src/study_content_opt/providers/llm.py`
  - `src/study_content_opt/config.py`
  - 依赖视觉结构化调用的 assembly / slide processing 链路
- 受影响配置：
  - OpenAI-compatible 路由配置
  - fallback GPT 路由的 key、base URL、model 配置
- 受影响系统：
  - 带图视觉策略执行
  - 结构化多模态调用的可观测性与故障恢复机制
