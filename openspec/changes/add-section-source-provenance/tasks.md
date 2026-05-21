## 1. 数据模型与组合链路

- [x] 1.1 在 `ComposedSection` 中新增 `source_subtitle_ids` 与 `source_slide_ids` 默认空列表字段，并补充中文 docstring 语义说明。
- [x] 1.2 更新 planned-section composition 路径，使有 contribution 与无 contribution 的最终 section 都写入 `planned_section.source_subtitle_ids/source_slide_ids`。
- [x] 1.3 更新非 planned-section 或机械 section 路径，确保历史/旧路径字段保持空列表或可由 fragment provenance 聚合得到，且不破坏现有 JSON 读取。
- [x] 1.4 增加 assembly 单测，覆盖空 contribution planned section 仍保留字幕与 PPT 来源范围。

## 2. Viewer API 与来源 DTO

- [x] 2.1 在 webapp `ViewerSection` DTO 中新增 `source_subtitle_ids` 与 `source_slide_ids` 字段，并同步前端 `ViewerSection` TypeScript 类型。
- [x] 2.2 在 `_build_viewer_section()` 中透传 section 级来源范围，保持 `citation_sources` 的 fragment 级语义不变。
- [x] 2.3 新增或复用 section 级字幕来源 DTO，基于 `raw_material_explanation_layer` 返回字幕原文、时间范围、解释与 omission 原因。
- [x] 2.4 增加 viewer API 单测，覆盖普通 section、空壳 section 和历史产物缺字段的兼容行为。

## 3. 前端来源框

- [x] 3.1 在 section 阅读区下方增加默认折叠的“字幕与解释”来源框，仅当 section 有可展示字幕来源时出现。
- [x] 3.2 来源框逐条展示字幕时间、原文、解释或 omission 原因，并保证不会干扰现有 cite companion、提问和润色按钮。
- [x] 3.3 为没有字幕解释但有 `source_subtitle_ids` 的兼容场景提供克制的空状态或隐藏行为。
- [x] 3.4 增加前端组件/页面测试，覆盖来源框展开、空壳 section 展示和历史数据无新字段场景。

## 4. 验证

- [x] 4.1 运行后端相关测试：`uv run pytest tests/test_assembly_nodes.py tests/test_webapp_api.py`。
- [x] 4.2 运行前端相关测试：`npm --prefix frontend/render-basic test -- --run`。
- [x] 4.3 使用当前最新一次有效运行生成的 artifacts 验证 viewer，不得直接复用已经确认缺字段的旧产物作为唯一依据。
- [ ] 4.4 浏览器验证前运行 `./run_dev_stack_in_tmux.sh --no-attach` 重启前后端联调环境。
- [ ] 4.5 用浏览器验证至少覆盖：普通有正文 section、空壳 section、展开字幕解释框、cite companion 仍正常、移动端窄屏不重叠。
