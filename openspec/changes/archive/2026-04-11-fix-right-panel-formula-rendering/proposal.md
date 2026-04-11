## Why

当前右侧 PPT 阅读栏在展示学习材料正文与引用来源时，会把历史产物和新生成产物里的“纯公式 fenced code block”当成普通代码块输出，导致 MathJax 无法渲染公式；同时部分内容还混入控制字符，影响阅读体验。这个问题已经出现在高公式密度课程内容中，如果不同时修复生成链路和展示链路，后续产物会继续重复出现同类问题。

## What Changes

- 在 assembly 阶段新增共享 Markdown 规范化逻辑，删除非法控制字符，并把满足保守条件的纯公式 fenced block 改写为 MathJax 可渲染的 `\[ ... \]`。
- 更新 assembly 相关 prompt，明确要求公式必须使用 MathJax 定界符，禁止将公式输出到 fenced code block。
- 在 webapp 构造 viewer DTO 时，对 section 正文、带 cite 的正文和引用来源详情执行同样的规范化，兼容历史 `learning_material.json` 产物。
- 在前端 `MarkdownContent.vue` 保留一层与后端一致的窄范围兜底逻辑，确保右侧 PPT 阅读栏在遇到未清洗历史数据时仍能正确显示公式。
- 为上述规范化和历史兼容行为补充后端与前端相关测试，覆盖纯公式块转换、普通代码块保留和 API 输出兼容性。

## Capabilities

### New Capabilities
- `formula-rendering-compatibility`: 保证学习材料右侧阅读栏中的正文、带引用正文和引用来源详情在遇到纯公式 fenced block 或控制字符时，都能输出为 MathJax 可渲染的兼容内容。

### Modified Capabilities
- 无

## Impact

- 受影响代码：`src/study_content_opt/system_a/graphs/assembly/`、`src/study_content_opt/webapp/service.py`、`frontend/render-basic/src/components/MarkdownContent.vue`
- 受影响数据流：新生成学习材料的 assembly 入库内容，以及历史 `learning_material.json` 通过 webapp 输出到 viewer 的内容
- 受影响测试：assembly 节点测试、LLM 缓存相关测试中的 prompt 断言、webapp API 测试，以及前端构建验证
