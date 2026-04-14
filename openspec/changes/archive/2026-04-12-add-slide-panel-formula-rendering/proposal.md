## Why

当前右侧 `Slides` 面板把 `vlm_summary` 和 `extracted_text` 作为普通文本直接渲染，包含 TeX 或 MathJax 定界符的 slide 摘要无法完成公式排版，导致用户在浏览 PPT 侧栏和预览弹层时仍然需要自行脑补公式结构。随着课程内容里公式密度升高，正文区已具备的公式兼容能力没有同步覆盖 slide 文本，阅读体验出现明显断层。

## What Changes

- 为 viewer 的 slide DTO 增加面向公式渲染的文本字段约定，使 slide 摘要和提取文本在进入前端前完成与正文一致的兼容清洗。
- 调整 `Slides` 面板与 slide 预览弹层的前端渲染方式，让 slide 文本走 Markdown + MathJax 渲染链，而不是继续作为普通段落输出。
- 明确 slide 场景下的窄范围兼容策略，只修正高度确定的纯公式内容，不改变普通文字摘要和代码示例的展示语义。
- 补充覆盖服务层 DTO、前端组件和关键交互场景的测试，确保 Slides 面板、选中态切换和弹层预览都能稳定显示公式。

## Capabilities

### New Capabilities

- 无

### Modified Capabilities

- `formula-rendering-compatibility`: 将公式渲染兼容范围从 section 正文与引用来源扩展到 `Slides` 面板和 slide 预览中展示的文本内容。

## Impact

- 受影响代码：`src/study_content_opt/webapp/models.py`、`src/study_content_opt/webapp/service.py`、`frontend/render-basic/src/App.vue`、`frontend/render-basic/src/types.ts`，以及可能新增的前端 slide 文本渲染组件。
- 受影响接口：viewer material 详情接口返回的 `periods[].slides[]` 字段结构与字段语义。
- 受影响系统：右侧 `Slides` 侧栏、slide 预览弹层，以及与之配套的前端 MathJax 重排流程和服务层 Markdown 兼容清洗逻辑。
