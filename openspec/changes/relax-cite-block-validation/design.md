## Context

Assembly 阶段的 LLM-B 负责把同一 period 下的策略片段融合成最终 Markdown section，并在正文中保留 `[cite:...]` 标记。当前实现会先按空行拆分 Markdown block，再要求除独立标题外的每个 block 都以 cite marker 结尾；一旦发现任意 block 不满足，就把整个 period 标记为 `citation_validation` 失败，最终 `render_artifacts` 拒绝落盘。

这条规则能强制 LLM 输出整齐的 cite 格式，但它比实际 provenance 解析更严格。现有 cite span 的语义是“从上一个 cite 之后到当前 cite 为止的文本由当前 cite 覆盖”，因此公式块、公式前引导句、列表说明等不一定需要每个 block 独立挂 cite。真正需要阻断的是来源不可追踪或引用非法，而不是 Markdown 排版没有完全符合偏好。

## Goals / Non-Goals

**Goals:**

- 允许 section 内存在未以 `[cite:...]` 结尾的 Markdown block，只要后续有效 cite 能覆盖这些文本。
- 保留未知 cite id、无可用 cite、末尾裸文本等会破坏来源可信度的阻断逻辑。
- 让 validation issue 能表达“格式建议类问题”，但不把这类问题提升为 `composition_failed`。
- 通过测试覆盖公式块、普通段落缺少段尾 cite、未知 cite id、尾部裸文本等关键分支。

**Non-Goals:**

- 不改变 `ComposedSection`、`CitationSpan`、viewer DTO 或前端 cite 展示协议。
- 不修改 LLM-B prompt 的整体写作要求，prompt 仍可建议每段末尾添加 cite。
- 不引入自动补 cite 或重新调用 LLM 修复输出。
- 不改变缓存 key 或历史缓存文件格式。

## Decisions

1. 将 block 级段尾 cite 校验改为非阻断诊断。

   当前 `_validate_cite_blocks()` 追加的问题会直接导致 `_build_composed_section()` 返回 `section_issues`，进而触发 `_raise_composition_failure()`。实现时应把这类问题从阻断性 `section_issues` 中分离出来，作为 warning 或普通 validation issue 记录。这样保留可观测性，同时不阻断可解析内容。

   备选方案是完全删除 block 校验。该方案最简单，但会丢失 LLM 输出质量信号，不利于后续观察模型是否持续偏离 prompt。

2. 继续把来源合法性错误视为硬失败。

   `_parse_citation_spans()` 中未知 cite id 仍必须进入阻断性问题，因为它会生成无法映射到 `StrategyFragment` 的 provenance。最后一个 cite 之后仍有正文也应保持阻断，因为这部分文本没有被任何 cite 覆盖。LLM section 完全没有可用 cite 时也应失败，避免生成没有来源的正文。

   备选方案是所有 cite 问题都放行。该方案会降低产物可信度，也会让 viewer 中部分正文无法定位来源。

3. 不改变 cite span 的覆盖语义。

   现有解析会把 cite 前方连续文本作为该 cite 的覆盖范围。该语义可以自然支持“公式块后统一 cite”的 Markdown 结构，且不需要调整前端渲染或数据模型。实现应围绕失败判定调整，而不是重写 citation span 结构。

4. 测试以行为边界为主。

   新测试应直接覆盖 `compose_within_period_fragments_with_llm()` 的可放行和必须阻断场景，并补充 `compose_fragments()` 不因非阻断 cite warning 设置 `composition_failed` 的行为。这样比只测内部 helper 更接近真实失败链路。

## Risks / Trade-offs

- 未以 cite 结尾的 block 可能降低阅读时的局部来源直觉 → 保留 warning，并继续在 prompt 中要求自然段末尾 cite。
- 放行后某些较长 section 可能由较后位置的 cite 覆盖较大文本范围 → 通过保留尾部裸文本和未知 cite id 硬校验，确保至少有合法来源范围。
- 测试过度依赖内部错误文案可能导致后续维护成本增加 → 新测试优先断言阶段、失败状态和关键短语，不绑定完整中文句子。
- 历史缓存中已有这类输出，规则变更后会立即变为可用 → 这是预期行为，不需要缓存迁移。
