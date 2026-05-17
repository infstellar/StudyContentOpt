## 1. 共享示例基础设施

- [x] 1.1 新增独立结构化输出示例模块和渲染 helper，支持标题、统一免责声明、最小 JSON 示例和可选空结果说明；该模块不得放入 schema 文件或各 prompt 函数内部。
- [x] 1.2 为 helper 增加单元测试，覆盖免责声明、JSON 示例渲染、空结果说明和禁止复用示例内容的约束。
- [x] 1.3 梳理当前所有 `invoke_structured_output_with_cache()` 调用与对应 prompt/schema，形成实现覆盖清单并在测试中体现关键项。

## 2. Assembly 结构化 prompt 覆盖

- [x] 2.1 将 `period_summary` 与 quiz prompt 中已有手写示例迁移为共享 helper 输出，并保持“不要返回裸文本 / 不要复用示例主题”的约束。
- [x] 2.2 为普通策略 `LLMStrategyFragmentResponse` prompt 添加 `fragments` 最小示例，覆盖 `content_type`、`content`、`source_subtitle_ids`、`source_slide_ids`。
- [x] 2.3 为 FAQ 策略 prompt 添加问答 fragment 示例，覆盖 `question`、`answer` 和 provenance 字段。
- [x] 2.4 为 strategy orchestration prompt 添加 `period_assignments` 与 `global_strategy_names` 示例。
- [x] 2.5 为 within-period composition prompt 添加 `sections` 示例，覆盖 `content`、`fused`、`source_strategy`、`source_tag`、`content_type`。
- [x] 2.6 为 raw material restatement 与 raw material explanation prompt 添加 coverage 示例，覆盖 `subtitle_coverages`、`slide_coverages`、`explanation` 和 `omission_reason`。
- [x] 2.7 增加或更新 assembly prompt 测试，验证各结构化 prompt 包含顶层字段、关键字段和统一免责声明。

## 3. Segmentation 与 Slide Processing 覆盖

- [x] 3.1 为 period segmentation prompt 添加 period 列表示例，覆盖 period id、时间边界、标题、教学目标、边界原因和置信度字段。
- [x] 3.2 为 chunk segmentation prompt 添加 chunk 列表示例，覆盖 chunk id、period id、时间边界、类型、摘要和来源字幕字段。
- [x] 3.3 为 slide understanding prompt 添加单页理解结果示例，覆盖 `vlm_summary`、`visual_entities`、`formula_notes`、`slide_type`、`visual_content_type`、`confidence`。
- [x] 3.4 为 slide alignment prompt 添加 `alignments` 示例和空结果示例，覆盖 `period_id`、`score`、`evidence`。
- [x] 3.5 增加或更新 segmentation 与 slide_processing prompt 测试，验证示例字段和空结果形态。

## 4. System B 结构化 prompt 覆盖

- [x] 4.1 确认 System B 中哪些调用实际使用结构化 schema，并为问题分析 prompt 添加最小 JSON 示例。
- [x] 4.2 为用户画像总结或其它结构化 System B prompt 添加最小 JSON 示例和统一免责声明。
- [x] 4.3 增加或更新 System B prompt/service 测试，验证示例字段存在且不要求模型返回裸文本。

## 5. 清理与一致性

- [x] 5.1 删除重复的手写免责声明或与共享 helper 冲突的旧示例文案，确保结构化示例措辞一致。
- [x] 5.2 检查所有示例中的来源 id、period id、slide id 和题目答案均明显为假数据，并在免责声明中禁止复用。
- [x] 5.3 确认示例没有放入 fenced code block，避免模型把 JSON fence 当成必须输出的 Markdown 包装。
- [x] 5.4 确认 prompt 中已有公式格式要求、cite 要求和 provenance 要求未被示例改动削弱。
- [x] 5.5 确认结构化示例行为不按 provider 分支，OpenAI 与 Gemini 路由会看到同一套 prompt 示例约束。

## 6. 验证

- [x] 6.1 运行 prompt 相关单元测试，至少覆盖 assembly、segmentation、slide_processing 和 System B 新增/更新测试。
- [x] 6.2 运行 `PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 uv run pytest tests/test_assembly_nodes.py tests/test_llm_cache.py -q`，确认 assembly 和 provider 层既有兼容逻辑未回退。
- [x] 6.3 若存在对应测试文件，运行 segmentation、slide_processing、system_b 相关测试集，确认新增示例不破坏现有行为。
- [x] 6.4 使用已有 debug trace 或真实课程样本做一次最小人工检查，确认新增 prompt 示例不会明显诱导模型复用示例主题或假 id。
