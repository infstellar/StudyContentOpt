## Why

当前 LLM-B 组合阶段要求每个 Markdown 自然段或块都必须以 `[cite:...]` 结尾，导致公式块、列表引导句、问答结构等常见排版即使仍能被后续 cite 覆盖，也会触发 `composition_failed` 并阻断学习材料渲染。这个规则比来源追踪本身需要的约束更严格，容易让可用内容因为格式偏好失败。

## What Changes

- 将“自然段或 Markdown 块未以 cite marker 结尾”从阻断性错误降级为非阻断校验问题或 warning。
- 保留真正影响 provenance 可信度的硬校验：未知 cite id、完全没有可用 cite 的 LLM section、最后一个 cite 之后仍有未覆盖正文等情况仍应阻断。
- 保持现有 cite 解析语义：一个 cite 覆盖从上一个 cite 之后到当前 cite 为止的文本范围。
- 在日志、validation issues 或测试中明确区分“格式建议类 cite 问题”和“来源合法性 cite 问题”。

## Capabilities

### New Capabilities
- `assembly-citation-validation`: 定义 assembly 阶段对 LLM-B 输出中 cite 标记的接受、降级和阻断规则。

### Modified Capabilities
- 无。

## Impact

- 影响 `src/study_content_opt/system_a/graphs/assembly/composition.py` 中 cite block 校验、cite span 解析后的失败判定，以及相关日志和 issue 记录。
- 影响 `tests/test_assembly_nodes.py` 中 LLM-B 组合 cite 校验相关测试。
- 不改变前端 viewer cite 展示 API，不改变 `ComposedSection.citation_spans` 数据结构，不新增外部依赖。
