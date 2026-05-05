## Why

当前学习材料已经支持正文解释、FAQ、quiz、section 提问和按需文本润色，但遇到空间结构、流程关系、公式推导或抽象概念时，纯文本解释仍然不够直观。新增“绘图解释”策略可以让用户在需要时生成一张针对当前学习上下文的讲解图，降低理解复杂概念的门槛。

同时图像生成成本明显高于普通文本策略，不适合第一版交给 LLM-A 自动决定调用。本次变更把绘图解释设计为前端主动触发的按需策略，用户明确点击后才调用 `gpt-image-2`，并在 viewer 中展示结果、状态和来源上下文。

## What Changes

- 新增 `drawing_explanation` 教学策略，用于基于当前 section、cite、period 或用户选中文本生成一张解释性图片。
- 该策略第一版不接入离线自动策略编排，LLM-A 不会自动选择或批量调用它；当前由前端用户主动触发，未来允许 `system_b` 基于用户理解状态触发同一策略服务。
- 前端新增“主动调用策略”能力，入口优先放在 section 工具栏，第一版提供“绘图解释”动作，并允许用户输入绘制解释图的附加说明。
- 后端新增按需策略调用 API，负责校验锚点、冻结上下文、调用 `system_b` 策略服务、返回可渲染结果，并为未来更多手动或 system_b 主动策略保留通用接口。
- 绘图解释模型固定使用 `gpt-image-2`；API URL 和 key 复用 env 中现有 OpenAI-compatible 主模型配置，即 `SCO_OPENAI_BASE_URL` 与 `SCO_OPENAI_API_KEY` 对应的路由。
- 绘图结果持久化到当前材料同级 artifacts 目录，并基于材料版本、锚点、选中文本和绘图附加说明做缓存去重。
- 绘图结果作为 section 下方的 viewer 交互结果叠加展示；同一个 section 多次生成时继续保留历史结果，不替换旧图。
- 绘图结果不进入正文 composition，也不改变离线生成材料的主文内容。
- 绘图解释结果保留来源上下文、触发锚点、生成状态和错误信息，便于用户理解图片依据与失败原因。

## Capabilities

### New Capabilities

- `manual-strategy-invocation`: 定义前端主动触发策略的通用契约、锚点范围、状态返回和成本控制边界。
- `drawing-explanation-strategy`: 定义绘图解释策略的输入上下文、`gpt-image-2` 调用、结果载荷、展示和失败处理要求。

### Modified Capabilities

无。

## Impact

- 后端配置/provider：需要新增图像生成调用入口，固定使用 `gpt-image-2`，并复用现有 OpenAI-compatible API URL 和 key。
- 后端 webapp：需要新增按需策略调用接口、请求/响应 DTO、上下文组装和错误映射。
- 后端 `system_b`：需要实现绘图解释 prompt 构造、图像结果解码、材料同级 artifacts 持久化、可访问 URL 返回、调用记录与缓存边界。
- 前端 viewer：需要在 section 工具栏新增“主动调用策略”入口、绘图解释附加说明输入、触发状态、结果展示、重试和错误提示；设计需遵循 `impeccable` 的产品 UI 约束。
- 测试：需要覆盖手动策略不会被自动编排调用、`gpt-image-2` 路由、API 契约、前端状态流和失败场景。
