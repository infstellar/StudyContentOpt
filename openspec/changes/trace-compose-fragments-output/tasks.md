## 1. Payload 契约

- [ ] 1.1 梳理 `ComposedSection`、citation spans、strategy provenance 和 compose state 中可用于 Langfuse output 的字段。
- [ ] 1.2 新增 `compose_fragments` tracing payload builder，输出稳定、可 JSON 序列化的完整业务结构。
- [ ] 1.3 为 payload builder 增加单元测试，覆盖 section 正文、顺序、placement、period、引用 span、来源片段、策略来源和 validation issues。
- [ ] 1.4 增加失败 payload 测试，覆盖 `composition_failed`、partial sections、异常类型、异常消息和失败阶段。

## 2. Langfuse 安全封装

- [ ] 2.1 在 Langfuse tracing helper 中新增手动业务 observation/span 封装，支持写入 input/output 并在 SDK 不可用时安全降级。
- [ ] 2.2 为 helper 增加测试，覆盖 Langfuse 未启用、缺少凭据、无当前 trace、SDK 写入异常和正常写入。
- [ ] 2.3 确认 helper 不额外写入 API key、图片 base64、完整原始字幕全集或完整 GraphState。

## 3. compose_fragments 接入

- [ ] 3.1 在 `compose_fragments` 外层接入业务 observation/span，成功路径写入完整最终 sections output。
- [ ] 3.2 在部分失败但返回 state 的路径写入 partial sections、`composition_failed` 和 validation issues。
- [ ] 3.3 在异常路径尝试写入失败 output 后保持原异常语义不变。
- [ ] 3.4 覆盖缓存命中或全部机械生成 sections 的路径，确保没有真实 generation 时仍写业务 output。

## 4. 路由链与配置确认

- [ ] 4.1 检查本变更没有新增或重命名 LLM operation_name、策略执行层或 provider 调用入口，并记录无需修改 `config/llm_route_chains.yaml` 与 `config/llm_route_chains.example.yaml` 的原因。
- [ ] 4.2 确认不新增详细 output 独立开关，第一阶段复用现有 Langfuse tracing 启用语义。

## 5. 验证

- [ ] 5.1 运行 Langfuse tracing helper 相关 targeted pytest。
- [ ] 5.2 运行 assembly compose 相关 targeted pytest。
- [ ] 5.3 运行必要 lint/type 检查，确认新增中文 docstring 和注释符合项目规则。
- [ ] 5.4 如本地 Langfuse 凭据可用，执行一次小课程 pipeline 手工检查 `compose_fragments` observation output 不再为 `undefined`，且包含完整 sections。
