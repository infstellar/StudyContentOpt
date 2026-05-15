## 1. 配置与图像 provider

- [x] 1.1 新增图像生成调用入口，复用现有 OpenAI-compatible 主路由的 `base_url`、`api_key`、timeout 和 retry 配置。
- [x] 1.2 固定绘图解释模型为 `gpt-image-2`，避免读取 `llm_model`、`vlm_model` 或自动策略模型覆盖。
- [x] 1.3 实现上游图片返回值处理，支持把 base64 或图片字节落盘到当前材料同级 artifacts 目录并生成 viewer 可访问 URL。
- [x] 1.4 增加 provider 单元测试，覆盖模型名、凭证缺失、base URL 复用、材料同级 artifacts 落盘和上游错误映射。

## 2. 手动策略 API 与 DTO

- [x] 2.1 在 webapp DTO 中新增手动策略调用请求、通用响应、错误码、用户绘图附加说明和绘图解释结果 payload。
- [x] 2.2 扩展 viewer capabilities，增加手动策略调用能力开关和可用策略列表。
- [x] 2.3 新增手动策略调用 API，并把请求转交给 `system_b` 按需策略服务；第一版只允许 `drawing_explanation`。
- [x] 2.4 实现材料 key、材料指纹和 anchor 校验，拒绝不支持策略、无效 anchor 与过期上下文。
- [x] 2.5 增加 API 测试，覆盖成功、禁用、策略不支持、anchor 无效和模型错误场景。

## 3. system_b 绘图解释策略服务

- [x] 3.1 在 `system_b` 中新增 `drawing_explanation` 按需策略服务，接收材料、anchor、选中文本和用户绘图附加说明。
- [x] 3.2 实现 section、cite、period、slide 和 interactive block 的上下文冻结与摘要组装。
- [x] 3.3 实现绘图解释 prompt 构造，约束图片必须服务学习解释、忠实于锚点上下文并避免装饰性插画。
- [x] 3.4 实现基于 `material_fingerprint + anchor + selected_text + drawing_instructions` 的缓存键和命中返回逻辑。
- [x] 3.5 调用图像 provider，将图片持久化到材料同级 artifacts，并返回带 `kind="drawing_explanation"` 的 typed payload。
- [x] 3.6 确保绘图解释不注册到离线自动策略编排目录，且不会进入 LLM-B 正文 composition 输入。
- [x] 3.7 为未来 `system_b` 主动触发预留显式服务入口和能力开关，不在第一版自动启用。
- [x] 3.8 增加服务测试，覆盖上下文组装、选中文本优先级、用户绘图附加说明、缓存命中/未命中、材料同级 artifacts 持久化、手动调用边界和不参与自动编排。

## 4. 前端主动调用策略入口

- [x] 4.1 在实现前完成 impeccable 前端门槛：补齐 `PRODUCT.md` / `DESIGN.md` 或获得等价 shape 确认，并记录 preflight 状态。
- [x] 4.2 扩展前端类型和 API 封装，支持手动策略调用、可用策略能力、绘图附加说明和绘图解释结果 payload。
- [x] 4.3 在 section 工具栏新增紧凑的“主动调用策略”入口，第一版展示“绘图解释”动作。
- [x] 4.4 在绘图解释动作中允许用户输入绘制解释图的附加说明，并随请求提交。
- [x] 4.5 实现绘图解释请求的 pending、success、error、retry 状态，并把结果内联显示在触发 section 正文下方。
- [x] 4.6 支持同一 section 的绘图解释结果按生成时间继续叠加展示，不替换旧图。
- [x] 4.7 确保新增入口不破坏现有 section、cite、slide、quiz、提问会话和文本润色交互。
- [x] 4.8 增加前端组件/API 测试，覆盖能力关闭、附加说明提交、缓存命中展示、成功叠加展示、失败重试和多 section 独立状态。

## 5. 验证与收口

- [x] 5.1 运行 OpenSpec 校验，确认两个新增 capability spec 和任务清单可解析。
- [x] 5.2 运行后端相关测试，确认现有问答、quiz、文本润色和 viewer DTO 行为不回退。
- [x] 5.3 运行前端测试，并在浏览器中检查主动策略入口的布局、状态和响应式表现。
- [x] 5.4 更新 `.env.example` 或说明文档，明确绘图解释复用现有 OpenAI-compatible `SCO_OPENAI_BASE_URL` 与 `SCO_OPENAI_API_KEY`，模型固定为 `gpt-image-2`，结果持久化到材料同级 artifacts，并支持相同请求缓存复用。
