## Why

正文里已经可以通过 PPT line patch 插入课件图片，但这些图片目前只作为普通 Markdown 图片显示，学习者想看清公式、图示或细节时仍需要去右侧 slide 侧栏找同一页。让正文内 PPT 图片点击后放大，可以把“读到哪里、看哪张图”的动作闭环在当前阅读流里。

## What Changes

- viewer 正文中的 PPT Markdown 图片支持点击放大，使用与右侧 slide 缩略图相近的预览遮罩/抽屉交互。
- 正文 PPT 图片获得可识别样式、键盘可访问入口和 `zoom-in` 指针反馈，避免普通装饰图片误导用户。
- 预览层展示大图、alt/caption 或页码线索，并支持点击遮罩、关闭按钮和 Escape 关闭。
- 若正文图片 URL 能匹配当前 period 的 slide 或 citation slide 来源，则预览层复用 slide 元数据；无法匹配时仍基于图片 URL 和 alt 文本打开轻量预览。
- 保持现有右侧 slide 侧栏预览、cite hover/固定面板、提问入口和文本润色入口行为不变。
- 不新增 LLM 调用、不改变 PPT line patch 生成格式，也不要求后端重新生成 artifacts。

## Capabilities

### New Capabilities

- `inline-ppt-preview`: 正文内插入的 PPT Markdown 图片可以点击或键盘打开大图预览，并在可用时复用 slide 元数据。

### Modified Capabilities

- 无。

## Impact

- 影响 `frontend/render-basic` viewer：`MarkdownContent.vue` 需要识别正文中的 PPT 图片交互并向根组件发出预览事件；`App.vue` 需要承接 inline 图片预览状态并复用/扩展现有 slide preview 遮罩。
- 影响 viewer 样式：正文 Markdown 图片需要响应式、可点击、聚焦和预览层样式。
- 影响前端测试：需要覆盖正文 PPT 图片点击/键盘打开、关闭预览、URL 匹配 slide 元数据和无法匹配时的降级预览。
- 影响浏览器验证：需要在含 PPT line patches 的最新 artifacts 上验证桌面与移动宽度下的正文图片放大体验。
- 不影响 Python LLM 路由配置；本变更不新增或重命名 operation_name。
