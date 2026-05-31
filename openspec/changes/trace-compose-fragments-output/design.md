## Context

系统 A 主 pipeline 已通过 `langfuse.langchain.CallbackHandler` 接入 Langfuse，入口在 CLI 调用 `graph.invoke(..., config=...)` 时注入 callbacks、metadata 和 tags。该集成适合自动采集 LangChain/LangGraph 的 generation、模型名、token usage 和节点层级，但 `compose_fragments` 是业务整合节点：它会合并机械片段、planned section、LLM-B 输出、引用解析结果、校验问题和失败状态。仅依赖底层 LangChain callback 时，Langfuse 中该业务节点可能没有最终 output，排查时会看到 `undefined`。

本变更只补齐 assembly 组合阶段的业务级观测，不新增 LLM 调用层、operation_name、策略执行层或 provider 入口，因此不需要同步修改 `config/llm_route_chains.yaml` 或 `config/llm_route_chains.example.yaml`。

## Goals / Non-Goals

**Goals:**

- 在 Langfuse 中为 `compose_fragments` 写入完整、结构化、可排查的业务 output。
- output 覆盖成功、失败、部分失败、缓存命中和没有真实 LLM generation 的路径。
- output 尽量保留最终 section 的完整内容、引用和来源关系，便于从 Langfuse UI 直接判断组合质量。
- tracing 不可用、SDK 缺失或写入失败时必须安全降级，不影响课程产物生成。
- 保持最终 JSON/Markdown 产物格式不变。

**Non-Goals:**

- 不替换现有 LangChain/LangGraph CallbackHandler。
- 不把完整 GraphState、图片 base64、API key 或整份原始字幕全集写入 Langfuse。
- 不为 System B 或 viewer 文本润色新增 tracing。
- 不新增 Langfuse 以外的观测依赖。
- 不改变 LLM cache、路由链或模型选择逻辑。

## Decisions

### 使用业务级 payload builder，而不是直接 dump GraphState

新增一个专门的 payload builder，从 `compose_fragments` 的输入、输出和异常状态中构造可 JSON 序列化的 Langfuse output。payload 应围绕最终组合结果组织，包含：

- `section_count`
- `composition_failed`
- `validation_issues`
- `generation_warnings`（如当前 state 可用）
- `sections` 列表，每项包含 `section_id`、`placement`、`period_id`、`order`、`title`、`content`、`citation_spans`、`source_fragments`、`strategy_sources` 或现有模型中等价的 provenance 字段
- 失败路径中的 `error_type`、`error_message`、`failed_stage`、已生成的 partial sections

选择原因：

- 直接 dump `GraphState` 容易包含大量无关输入、非 JSON 类型或敏感原料，并且字段不稳定。
- 专门 payload builder 可以让测试断言字段契约，也能后续扩展而不污染业务模型。

备选方案：

- 只记录计数摘要：体积小，但无法满足“越详细越好”的排查诉求。
- 直接复用最终 artifact JSON：接近业务产物，但可能丢失 compose 阶段失败和 partial output 的上下文。

### 在 `compose_fragments` 外层记录手动 Langfuse observation/span

在 `compose_fragments` 进入时创建业务 observation/span，结束时写入完整 output；异常路径在重新抛出或返回失败 state 前写入失败 payload。具体封装放在 `langfuse_tracing.py` 或 assembly tracing helper 中，统一处理 SDK 不可用和当前 trace 不存在的情况。

选择原因：

- `compose_fragments` 是业务边界，最终 output 也在这里形成。
- LangChain CallbackHandler 继续负责底层模型 generation；手动 span 只补齐业务组合结果。
- 相比把 LangChain config 继续传入每个 `.invoke()`，该方案解决的是“业务节点 output 缺失”的根因。

备选方案：

- 给 `invoke_structured_output_with_cache()` 传递 runnable config：可以改善 generation 归属，但不能表达最终 sections、引用解析和 partial failure。
- 只在日志中写 debug trace 路径：有助于本地排查，但不能解决 Langfuse UI 中 output 为 `undefined` 的问题。

### 详细 output 仍保留明确排除项

本变更要求尽量详细记录 compose 结果，但不额外写入以下内容：

- API key、凭据或环境变量原值
- 图片 base64 或完整图片二进制
- 整份原始字幕全集
- 完整 GraphState

选择原因：

- 最终 section 正文、引用和 provenance 是排查组合质量的核心，应该保留。
- 原始材料全集和图片内容体积大、敏感度更高，且已有本地产物和 debug trace 可查。

### 复用现有 Langfuse tracing 开关

第一阶段复用 `SCO_LANGFUSE_TRACING_ENABLED` 和当前凭据判断，不新增细分开关。若后续发现完整 output 体积对 Langfuse 队列或 UI 造成明显压力，再单独引入详细 output 开关。

选择原因：

- 当前诉求是修复 Langfuse 可观测性缺口；额外开关会增加配置分支和测试矩阵。
- 安全降级 helper 已能在 Langfuse 未启用时保持零影响。

## Risks / Trade-offs

- [Risk] 完整 section 正文较长，Langfuse UI 或后台队列可能变慢。→ 只记录最终业务结果和来源关系，不记录完整 GraphState、图片 base64 或原始字幕全集；后续如有压力再增加细分开关或长度策略。
- [Risk] 手动 span 在并发 period 任务中上下文不稳定。→ `compose_fragments` 外层 span 只包围整个节点，period 子任务继续依赖已有 `contextvars` 传播；测试覆盖 span helper 在无当前 trace 时安全降级。
- [Risk] failure 路径遗漏导致 output 仍为 `undefined`。→ tasks 中要求覆盖成功、组合失败和 partial failure 测试，失败 payload 必须包含异常和已知 partial output。
- [Risk] payload 字段与业务模型演进脱节。→ payload builder 测试直接覆盖关键字段，后续修改 `ComposedSection` provenance 时同步更新 builder。
- [Risk] 写入 Langfuse 失败影响主流程。→ tracing helper 捕获 SDK 写入异常，只记录 warning/debug，不改变 `compose_fragments` 原有返回或异常语义。

## Migration Plan

1. 新增业务 output payload builder 和单元测试，先验证 sections、citation spans、source/provenance、失败字段的序列化结构。
2. 新增 Langfuse 手动 observation/span helper，测试 SDK 不可用、当前 trace 不存在和写入异常时的安全降级。
3. 在 `compose_fragments` 中接入 helper，成功和失败路径都写 output。
4. 增加 assembly 节点测试，验证成功、失败和缓存/无 generation 路径均调用 output builder。
5. 运行 targeted pytest 和 lint。

回滚策略：移除 `compose_fragments` 周围的 tracing helper 调用和新增 payload builder，不影响业务产物格式与现有 LangChain CallbackHandler 接入。

## Open Questions

- 是否需要后续为其他业务节点（如 segmentation 或 strategy orchestration）也记录完整业务 output？本 change 先聚焦 `compose_fragments`。
- 如果 Langfuse 单条 observation output 存储或 UI 展示存在实际大小限制，是否应引入按字段裁剪或 artifact 链接策略？第一阶段先按完整业务输出实现，再用真实运行数据评估。
