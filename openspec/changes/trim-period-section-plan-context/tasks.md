## 1. 收紧 section planner prompt 输入
- [x] 1.1 修改 `build_period_section_planning_prompt()`，移除原始资料解释层 companion 的注入。
- [x] 1.2 移除 section planning prompt 中的原始字幕拼接块和普通课件参考块。
- [x] 1.3 保留结构化且带内容的 `source_subtitle_ids` / `source_slide_ids` 可引用证据清单，让 planner 仍能受限选源。

## 2. 统一 planner 上下文构造
- [x] 2.1 新增 `SectionPlanningContext` 模型，用类型边界表达 planner 专用输入。
- [x] 2.2 新增 planner 专用上下文构造函数，避免 `build_period_section_plan()` 继续复用 `build_single_period_context()`。
- [x] 2.3 保证现有正文策略调用链不受影响。

## 3. 更新规范与测试
- [x] 3.1 补充或调整 `tests/test_assembly_nodes.py`，断言 planner prompt 不再包含解释层、逐页解说、课件参考和原始字幕拼接文本。
- [x] 3.2 补充测试，确保可引用 subtitle / slide id 及其证据内容仍然存在。
- [x] 3.3 调整相关 OpenSpec spec，与实现后的行为保持一致。

## 4. 验证与收尾
- [x] 4.1 运行与 assembly prompt、section plan 相关的测试。
- [x] 4.2 检查最终产物中 section plan、viewer DTO 和原始资料解释层行为没有回归。
- [x] 4.3 确认 change 可进入 `/opsx:apply`。
