## 1. 后端辅助入口数据

- [x] 1.1 在 `src/study_content_opt/webapp/models.py` 中新增辅助侧栏、辅助入口和标记字幕条目的 viewer DTO。
- [x] 1.2 在 `ArtifactMaterialService` 中基于 `content_core.chunks` 筛选 `administrative` chunks，并通过 `raw_material_explanation_layer` 反查字幕原文与时间范围。
- [x] 1.3 将构造出的辅助侧栏 payload 挂到 `ViewerMaterial`，并保证历史材料缺少相关数据时返回空状态而不是报错。
- [x] 1.4 补充后端 API 测试，覆盖包含行政字幕、无行政字幕、缺少原始资料解释层三类材料。

## 2. 前端类型与导航状态

- [x] 2.1 在 `frontend/render-basic/src/types.ts` 中补充辅助侧栏、辅助入口和标记字幕条目的类型定义。
- [x] 2.2 在 `App.vue` 中新增辅助入口选中状态，点击 period 时清空辅助入口，点击辅助入口时不改写 `activePeriodId`。
- [x] 2.3 在左侧栏 `Periods` 下方新增 `Other` 辅助区块，并渲染“行政安排”入口和空状态。

## 3. 辅助内容视图

- [x] 3.1 在主内容区新增辅助视图渲染分支，选中“行政安排”时展示行政字幕列表。
- [x] 3.2 行政字幕列表按 period 和时间顺序展示，并在每条中显示 period、时间范围、原始字幕和来源标记。
- [x] 3.3 确认从辅助视图切回 period 后，原有正文、slide 选择、Period Summary 和 section 操作保持可用。
- [x] 3.4 补充前端组件测试，覆盖辅助入口展示、点击切换、空状态和返回 period 阅读流。

## 4. 验证

- [x] 4.1 运行后端相关测试，至少覆盖 `tests/test_webapp_api.py` 中新增或受影响用例。
- [x] 4.2 运行前端相关测试，至少覆盖 `frontend/render-basic/src/App.spec.ts` 中新增或受影响用例。
- [x] 4.3 浏览器验证前运行 `./run_dev_stack_in_tmux.sh --no-attach` 重启前后端联调环境，并使用当前最新一次有效运行生成的 artifacts。
- [x] 4.4 在浏览器中验证包含行政字幕的材料、无行政字幕材料、历史材料兼容和窄屏布局。
