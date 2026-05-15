## Context

项目中结构化 LLM/VLM 调用统一经过 `invoke_structured_output_with_cache()` 和 Pydantic schema 校验，但真实运行中 Gemini 原生路由仍可能返回缺少 JSON 外壳的裸文本，或返回字段名接近但不符合内部 schema 的 JSON。近期 `period_summary` 返回了合格摘要裸文本，`quiz` 返回了题目 JSON 但使用了 `question`、`correct_answer` 等非 schema 字段，说明 provider 级 structured output 约束仍需要 prompt 层格式示例配合。

当前已有少量 prompt 手工补充了示例，但如果继续在各 prompt 中散落维护，容易出现措辞不一致、字段示例过期、免责声明遗漏和测试覆盖不均。该变更需要把“结构化输出示例”作为 prompt 基础设施，而不是某个策略的临时修补。

## Goals / Non-Goals

**Goals:**

- 为所有使用结构化 schema 的 prompt 提供最小 JSON 示例，明确顶层字段、关键嵌套字段和空结果形态。
- 提供共享渲染 helper 或集中示例定义，统一免责声明和格式说明。
- 优先覆盖真实走结构化调用的 System A 与 System B prompt，包括 segmentation、slide_processing、assembly 和 question analysis/profile summary。
- 保持示例短小，只用于“教格式”，避免把示例主题、id、答案或内容带入真实输出。
- 用测试固定高风险 prompt 的示例存在性和关键字段形状。

**Non-Goals:**

- 不修改 Pydantic schema 的业务语义和最终产物 JSON 契约。
- 不新增 provider、本地 JSON 修复策略或 fallback 路由。
- 不通过示例解决所有模型语义错误，例如引用编造、内容质量不足或真正损坏的 JSON。
- 不要求非结构化自由文本 prompt 添加 JSON 示例。
- 不要求示例覆盖 schema 的每个可选字段，只要求覆盖最小合法结构和关键易错字段。

## Decisions

1. 建立共享结构化示例渲染入口。

   选择新增一个轻量 helper，例如 `render_structured_output_example(...)`，用于输出统一标题、免责声明、空结果说明和 fenced-free JSON 示例文本。各 prompt 传入 schema 名称或示例负载，由 helper 负责统一措辞。这样能避免每个 prompt 自己写“示例只用于说明格式”的变体。

   备选方案是在每个 prompt 中手写示例。该方案改动最直观，但后续维护成本高，且容易遗漏免责声明，因此不采用作为长期形态。

2. 示例使用最小合法对象，而不是完整业务样例。

   每个示例只包含解析所需的顶层字段和关键嵌套字段。例如 `period_summary` 只展示 `{"summary": "..."}`，`quiz` 展示一个 fragment、一个问题和两个到四个选项，`slide_alignment` 展示一个 alignment。这样降低 token 成本和内容污染风险。

   备选方案是直接粘贴完整真实样例。该方案更接近真实输出，但 prompt 更长，也更容易让模型复用示例内容，因此不采用。

3. 免责声明必须统一且靠近示例。

   每个示例块必须说明：示例只用于说明 JSON 外壳和字段名；真实输出必须基于当前输入；不得沿用示例主题、内容、id、答案或来源。对允许空结果的 schema，示例块还必须明确空结果 JSON 形态。

   备选方案是只在系统级 prompt 开头写一次通用说明。该方案距离示例较远，模型更容易忽略，因此不采用。

4. 先覆盖所有结构化 prompt，再考虑更强 provider 修复。

   本变更聚焦 prompt 层。provider 层已有 Gemini 本地轻修复，但它应作为兼容兜底，而不是替代 prompt 约束。若后续仍出现裸文本或字段漂移，再单独提出 provider 层修复或 route fallback 变更。

   备选方案是只做 provider 自动包装，例如裸字符串自动包成单字段 schema。该方案能修部分失败，但无法预防字段名漂移，也不利于模型生成更稳定结果，因此本次不作为主路径。

5. 测试采用“字段锚点检查 + 代表性单元覆盖”。

   对每个结构化 prompt 至少测试顶层字段和关键易错字段出现在 prompt 中；对共享 helper 测试免责声明、空结果说明和 JSON 示例渲染。对于 prompt 文本很长的策略，不在测试中断言完整示例，以免测试脆弱。

## Risks / Trade-offs

- [Prompt 变长导致 token 成本上升] → 示例保持最小合法结构，避免完整业务样例。
- [示例主题污染真实输出] → 统一免责声明要求真实输出必须基于当前输入，不得复用示例主题、内容、id、答案或来源。
- [示例与 schema 漂移] → 集中维护示例，并为关键字段增加测试；未来 schema 修改时测试会提示更新示例。
- [测试过度绑定文案] → 测试只检查字段锚点和少量关键约束，不断言大段完整文案。
- [结构化输出仍偶发失败] → 本变更降低失败概率，但不承诺修复 provider 层所有异常；后续可继续用 debug trace 定位并提出本地修复或 fallback 变更。

## Migration Plan

1. 新增共享结构化输出示例渲染 helper，并为 helper 增加单元测试。
2. 将已手工加入的 `period_summary` 与 `quiz` 示例迁移到 helper 输出，保持现有约束语义。
3. 为 assembly 剩余结构化 prompt 补充示例：普通策略、FAQ、raw material restatement、raw material explanation、strategy orchestration、within-period composition。
4. 为 segmentation 与 slide_processing 结构化 prompt 补充示例。
5. 为 System B 结构化分析和画像总结 prompt 补充示例。
6. 运行 prompt 相关单元测试和结构化调用缓存/assembly 相关测试，确认行为未回退。

回滚策略：

- 若某个示例导致模型明显复用示例内容，可先移除该 prompt 的示例块或改用更中性的假数据，同时保留 helper。
- 若 helper 引入问题，可回退为局部手写示例；不影响 schema、产物或 API。

## Open Questions

- 是否要把示例负载从 prompt 模块移动到 schema 模块附近，以便 schema 与示例更集中维护？
- 对已经很稳定的 OpenAI 路由是否也统一加示例，还是只对 Gemini 路由相关 prompt 加示例？当前建议统一加，保持 prompt 行为与路由无关。
