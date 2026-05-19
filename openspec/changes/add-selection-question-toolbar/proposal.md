## Why

当前 viewer 已经支持从 section 工具条和 cite 详情里发起提问，但学习者真实阅读时常常是先划线标出疑点，再希望围绕这段文字追问。现有右侧常驻提问框占用注意力，也没有给“选中文本后立即提问”提供清晰入口。

## What Changes

- 新增正文选区工具栏：用户在可提问的阅读正文中划线/选中文本后，在选区附近显示一个轻量浮动工具栏。
- 工具栏首版提供“提问”动作；点击后展开现有提问面板，并把选中文本写入 `selected_text`。
- 移除右上角/右侧区域的常驻提问框展示方式，改为按需浮动展示；section 工具条、cite 详情和选区工具栏都复用同一个提问面板状态与提交流程。
- 浮动提问面板在选区提问时应展示当前 period 和 section，帮助用户确认问题上下文。
- 选区提问必须复用现有 section / cite anchor、`context_excerpt`、`conversation_id` 和提交接口，不新增后端 API。
- 选区检测只读取浏览器 Selection 和 Range 位置信息，不改写 Markdown 渲染结果、不包裹正文 DOM，避免影响 MathJax 公式渲染、cite token 和现有来源弹层。
- 选区工具栏只在有效文本选区出现；空选区、跨出当前 section 的选区、提问能力关闭、点击工具栏外部或按下 Esc 时应收起。
- 保留原有 section “提问”和 cite 详情“提问”入口，但它们只负责打开同一个浮动提问面板，不再让提问框常驻占位。

## Capabilities

### New Capabilities

- `viewer-selection-question-toolbar`: 定义 viewer 正文选区工具栏、按需提问浮层、选中文本上下文和公式渲染兼容要求。

### Modified Capabilities

无。

## Impact

- 受影响代码：
  - `frontend/render-basic/src/App.vue`
  - `frontend/render-basic/src/style.css`
  - `frontend/render-basic/src/App.spec.ts`
  - 必要时补充 `frontend/render-basic/src/components/MarkdownContent.spec.ts`
- 受影响 API：
  - 不新增 API；继续使用现有 `POST /api/questions`、section 会话读取和会话详情接口。
- 受影响系统：
  - viewer 前端阅读交互
  - MathJax 渲染后的正文选择体验
  - cite 弹层、section 工具条、历史会话和提问提交流程
