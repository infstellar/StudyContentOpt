## Why

当前 Langfuse 中 `compose_fragments` 相关节点的 output 可能显示为 `undefined`，排查最终内容整合质量时无法直接看到业务层已经生成的 section、引用和失败信息。现在主 pipeline 已经接入 Langfuse，补齐组合阶段的完整业务 output 能让观测视图真正覆盖最终产物，而不是只覆盖底层模型调用。

## What Changes

- 为 `compose_fragments` 增加 Langfuse 业务级 tracing output，记录完整的最终组合结果视图。
- output 应包含最终 sections 的正文、顺序、placement、period、引用 span、来源片段和策略来源等可排查字段。
- output 应覆盖成功、失败和部分失败路径，避免异常场景继续显示 `undefined`。
- 缓存命中或没有触发真实 LLM generation 时，也应记录 compose 阶段最终业务 output。
- 不新增外部依赖，不改变课程产物 JSON/Markdown 的业务格式。

## Capabilities

### New Capabilities

- `langfuse-compose-output-tracing`: 规定 assembly 组合阶段在 Langfuse 中记录完整业务输出的行为、字段范围和失败语义。

### Modified Capabilities

- 无。

## Impact

- 影响 `src/study_content_opt/langfuse_tracing.py`：增加可安全降级的手动 observation/span helper 或等价封装。
- 影响 `src/study_content_opt/system_a/graphs/assembly/nodes.py`：在 `compose_fragments` 周围写入完整业务 output。
- 可能影响 `src/study_content_opt/system_a/graphs/assembly/models.py` 或新增 assembly tracing helper：构造稳定、可序列化的 tracing payload。
- 扩展 Langfuse tracing 和 assembly 节点相关测试，覆盖成功、失败、缓存不触发 generation 但仍写业务 output 等路径。
