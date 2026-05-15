## Context

当前系统的自动学习材料生成链路已经支持多种策略，并通过 `StrategyFragment`、viewer DTO 和 period interactive blocks 把正文型内容与交互型内容分开。quiz 已经证明“结构化载荷 + 不进入正文 composition + 前端独立交互块”的方向可行。

绘图解释与 quiz 的差异在于触发来源和成本模型：quiz 是可以被离线策略编排使用的学习检查，而绘图解释需要调用图像生成模型，成本和延迟都更高。如果把它放进 LLM-A 自动策略选择，系统可能在用户没有明确需求时批量生成图片，既不可控，也会拉长材料生成链路。因此第一版绘图解释不进入离线自动策略编排，当前由用户在前端主动触发；策略逻辑放在 `system_b`，未来 `system_b` 如果根据用户提问、会话或画像判断用户不理解，也可以主动触发同一策略服务。

前端实现需要使用 `impeccable`。本次提案阶段已经尝试加载 impeccable 上下文，但项目内缺少 `PRODUCT.md` / `DESIGN.md`，因此真正进入前端实现前，需要先补齐产品/设计上下文或完成等价的形状确认，再开始改 UI。

## Goals / Non-Goals

**Goals:**

- 新增 `drawing_explanation` 策略，用一张解释图帮助理解当前阅读锚点。
- 让前端在 section 工具栏提供“主动调用策略”入口，用户明确点击并可填写附加说明后才调用高成本图像策略。
- 后端提供通用按需策略调用 API，第一版支持绘图解释，并为未来更多手动策略和 `system_b` 主动触发策略保留扩展点。
- 将绘图解释业务逻辑放在 `system_b`，使其能复用用户会话、画像和理解状态。
- 绘图解释固定使用 `gpt-image-2`，复用现有 OpenAI-compatible `base_url` 与 `api_key`。
- 将图像结果持久化到当前材料同级 artifacts 目录，并返回可渲染的图像结果、生成状态、错误信息和来源上下文。
- 第一版实现基于 `material_fingerprint + anchor + selected_text + drawing_instructions` 的缓存去重，相同请求复用已有图片。
- 同一个 section 可以保留多张绘图解释结果，新生成的图按时间继续叠加展示，不替换旧图。
- 不影响离线 assembly/composition 主流程，不把绘图结果写入正文融合输入。

**Non-Goals:**

- 不让 LLM-A 在离线 assembly 中自动决定调用绘图解释。
- 不做批量预生成、不做自动为每个 period 配图。
- 不做图片编辑、多轮改图或用户上传草图。
- 不做图库管理、跨材料图片复用或长期资产审核后台。
- 不改变现有 quiz、FAQ、section 问答和文本润色的行为。
- 不在本次变更中解决 `PRODUCT.md` / `DESIGN.md` 缺失问题，但实现前必须处理 impeccable 前端门槛。

## Decisions

### 决策 1：绘图解释是手动策略，不进入自动编排

选择：

- 策略名为 `drawing_explanation`。
- 第一版不注册到 LLM-A 可自动选择的离线策略目录，或在策略元数据中标记为 `manual_only` / `system_b_on_demand`。
- 前端通过按需策略 API 显式提交 `strategy_name="drawing_explanation"` 后才执行。
- 策略服务归属 `system_b`，后续 `system_b` 可以在用户理解状态触发条件满足时复用同一服务。

原因：

- 图像模型成本和延迟高，自动调用会让一次材料生成的成本不可预测。
- 用户只有在文字解释不够直观时才需要图，因此主动触发比自动铺开更符合使用场景。
- 手动策略可以先沉淀 API、状态流和 UI 模式，后续如果要由 `system_b` 主动调用，也能基于用户状态和明确成本阈值再扩展。

备选方案：

- 接入 LLM-A 离线自动策略选择：学习体验更主动，但成本失控风险高。
- 做成文本润色的一个模式：接口复用多，但语义不清，且文本润色不是策略执行框架。
- 只写在 webapp 层：短期入口简单，但未来 `system_b` 无法根据用户理解状态复用策略逻辑。

### 决策 2：新增通用“主动调用策略”API，而不是只做图片专用接口

选择：

- 新增类似 `POST /api/manual-strategy-invocations` 的 BFF 接口，由 webapp 转发到 `system_b` 按需策略服务。
- 请求包含 `material_key`、`strategy_name`、锚点、可选选中文本和可选用户补充意图。
- 响应使用 `status`、`result.kind`、`cache_hit`、`error_code` 等通用字段。
- 第一版只允许 `drawing_explanation`，其他策略名返回明确错误。

原因：

- 前端需要的是一个“用户主动调用策略”的产品入口，不只是“生成图片”按钮。
- 通用接口可以复用锚点校验、材料版本隔离、上下文冻结、状态展示和未来 `system_b` 策略扩展。
- 保留白名单可以避免用户或前端误调用尚未设计好的高成本能力。

备选方案：

- 只新增 `/api/drawing-explanations`：实现更短，但未来每个手动策略都会复制一套契约。
- 复用 `/api/questions`：可以省接口，但回答问题和执行策略的结果形态完全不同。

### 决策 3：上下文由后端基于 viewer 锚点冻结

选择：

- 前端只提交锚点、选中文本和用户补充意图，不提交完整正文。
- 后端根据材料详情解析 section、cite、period、slide 或 interactive block，组装短上下文。
- prompt 中明确要求生成“学习解释图”，避免营销插画、装饰图或与课程内容无关的图片。
- 结果记录保存本次锚点、材料指纹和上下文摘要，便于后续调试和缓存。

原因：

- 后端掌握材料版本和 citation/provenance，能避免前端发送过量或过期内容。
- 冻结上下文可以让同一张图的依据可追溯，也便于失败重试。
- 选中文本作为额外约束可以让用户表达“我就是不懂这一句”。

备选方案：

- 前端提交完整渲染文本：实现直观，但会增加 payload、泄露不必要上下文，也容易和材料版本错位。
- 只使用选中文本：输入更轻，但经常缺少 period/slide/cite 背景，图像质量不稳定。

### 决策 4：图像调用走原生 OpenAI-compatible client，固定 `gpt-image-2`

选择：

- 新增图像生成 provider 入口，复用现有 `build_openai_client()` 的 key、base_url、timeout 和 retry 规则。
- 绘图解释不读取 `llm_model` 或 `vlm_model`，模型名固定为 `gpt-image-2`。
- 不新增独立图片 API key 或 base URL 配置；第一版明确复用 env 中现有主模型的 OpenAI-compatible 地址和 key。
- 结果固定落到当前材料同级 artifacts 目录的绘图解释子目录，响应返回 `image_url`；如 SDK 仅返回 base64，则后端负责解码并写文件。
- 使用 `material_fingerprint + anchor + selected_text + drawing_instructions` 生成稳定缓存键；缓存命中时直接返回既有 artifacts 图片与元数据，不再次调用 `gpt-image-2`。

原因：

- `gpt-image-2` 是图像生成模型，不适合通过 LangChain chat model 抽象调用。
- 复用现有 OpenAI-compatible 配置能减少部署复杂度，也符合用户要求。
- 后端统一保存图片可以避免把大 base64 长期留在前端状态里；放在材料同级 artifacts 可以让图片和生成它的学习材料一起迁移、调试和清理。
- 缓存键包含材料版本、锚点、选中文本和绘图附加说明，可以在不牺牲上下文准确性的前提下降低重复点击成本。

备选方案：

- 通过聊天模型要求返回 SVG/mermaid：成本低，但这不是 `gpt-image-2`，且很难生成直观教学图。
- 每次把 base64 直接返回前端：链路少，但响应大、缓存弱、刷新后结果难保留。
- 不做第一版缓存：实现更短，但用户重复点击或刷新后重试会重复消耗图像生成成本。

### 决策 5：前端入口优先放在 section 工具栏，结果叠加在 section 下方

选择：

- 在 section 工具栏新增“主动调用策略”入口，使用菜单或紧凑工具按钮承载。
- 第一版菜单内只有“绘图解释”，触发前允许用户填写绘制解释图的附加说明，例如“画成流程图”“强调公式结构”。
- 触发后在当前 section 正文下方、下一段 section 之前展示生成中、成功、失败和重试状态。
- 成功结果作为 section 级绘图解释块展示图片、简短标题、来源锚点和重新生成入口；不使用遮挡阅读流的首选 modal。
- 同一个 section 的多次绘图解释继续按生成时间叠加展示，较新的结果靠后或靠近当前 pending 位置，不替换旧图。
- 产品 UI 走 restrained 风格：熟悉控件、清晰状态、低装饰，图像本身是视觉焦点。

原因：

- 用户调用绘图解释通常围绕正在读的 section，工具栏是最稳定、最少歧义的锚点。
- section 正文下方是最接近“策略产物”的阅读位置，既不混入正文 composition，也能让用户自然地在读完 section 后看到图解。
- 菜单化入口能为未来更多手动策略预留位置，又不会让单个按钮占满阅读界面。
- 附加说明可以让用户表达想要的图解形态，减少一次生成不符合预期的概率。
- 叠加保留历史版本可以让用户比较不同附加说明产生的图解，不会因为重新生成丢失上一张图。
- 成本敏感动作需要明确点击反馈和失败解释，避免用户误以为系统无响应。

备选方案：

- 顶部全局“生成图解”按钮：入口明显，但上下文不明确。
- cite 弹层入口优先：适合来源级解释，但第一版会把入口分散到弹层里，不如 section 工具栏稳定。
- 结果只放右侧面板：不打断正文，但与具体 anchor 的关联较弱。
- 同 section 新结果替换旧结果：界面更短，但会丢失用户不同绘制说明产生的解释版本。

## Risks / Trade-offs

- [图像生成成本失控] → 第一版只允许用户手动触发，前端展示明确动作状态，后端保留策略白名单并实现缓存去重。
- [图像生成延迟较长] → API 返回加载状态由前端承载；后续如延迟不可接受，再升级为异步任务轮询。
- [图片内容与课程材料不一致] → 后端基于锚点冻结上下文，并在 prompt 中要求只解释给定材料，不引入无依据概念。
- [system_b 主动触发成本失控] → 第一版只开放前端主动触发；未来 system_b 主动触发必须经过独立能力开关、用户状态阈值和调用频控。
- [OpenAI-compatible 网关不支持图片端点] → 后端把上游错误映射为 `model_error` 或 `unsupported_image_generation`，前端显示可理解失败提示。
- [前端 UI 入口变得拥挤] → 使用“主动调用策略”菜单承载多个动作，并限制默认可见控件数量。
- [section 下方图解过多] → 同 section 结果按时间叠加但作为可折叠或紧凑列表展示，避免干扰后续阅读。
- [项目缺少 impeccable 产品上下文] → 实现前先补齐 `PRODUCT.md` / `DESIGN.md` 或完成等价 shape 确认，之后再进行 UI 改动。

## Migration Plan

1. 扩展配置/provider，新增图像生成调用函数，固定模型 `gpt-image-2` 并复用现有 OpenAI-compatible 主路由。
2. 在 `system_b` 新增按需策略服务边界，并让 webapp API 调用该服务。
3. 新增手动策略请求/响应 DTO、策略白名单和 webapp API。
4. 实现绘图解释上下文组装、prompt 构造、缓存去重、图片落盘到材料同级 artifacts 和结果 URL 返回。
5. 扩展 viewer capabilities，让前端可按能力在 section 工具栏展示“主动调用策略”入口。
6. 按 impeccable 前端流程补齐上下文/shape 后，实现 section 工具栏策略菜单、附加说明输入、section 下方绘图解释叠加列表、状态和结果展示。
7. 增加后端 API/provider/system_b 测试与前端组件/API 测试。

回滚策略：

- 可通过关闭 viewer capability 或后端策略白名单临时隐藏绘图解释入口。
- 若图像 provider 不稳定，可保留 API 契约但让 `drawing_explanation` 返回 `disabled`，不影响现有阅读、问答和文本润色。
- 图片结果只作为按需 viewer 交互产物存在，不参与正文 composition，因此回滚不会影响已有材料正文。

## Open Questions

无。
