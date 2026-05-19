## 1. 选区状态与锚点识别

- [x] 1.1 在 `App.vue` 中新增选区工具栏运行时状态，记录选中文本、所属 section、选区矩形和工具栏显示状态。
- [x] 1.2 实现基于 `window.getSelection()` 与 `Range` 的有效选区解析，只接受单个 section 阅读正文内的非空选区。
- [x] 1.3 处理空选区、跨 section 选区、能力关闭、cite pinned modal 打开、切换材料和切换 period 时的工具栏清理。
- [x] 1.4 为选区工具栏定位实现视口边界约束，避免靠近窗口边缘时溢出。

## 2. 提问面板复用与浮动展示

- [x] 2.1 将右侧常驻提问框改为 body 级按需浮动面板，保留目标标签、历史消息、输入框、提交状态和本轮回答展示。
- [x] 2.2 保持 `questionComposer`、`submitActiveQuestion()`、`openSectionQuestion()`、`openCitationQuestion()` 和 `openSectionConversation()` 的核心流程复用。
- [x] 2.3 新增选区工具栏“提问”动作，点击后冻结选区文本并用当前 section anchor 打开同一个提问面板。
- [x] 2.4 确认浮动提问面板在选区提问时展示当前 period 和 section 信息，帮助用户确认上下文。
- [x] 2.5 确认 section 工具条提问、cite 详情提问和历史会话入口都打开同一个浮动面板，不再在右侧面板常驻占位。
- [x] 2.6 实现点击外部和 Esc 关闭选区工具栏 / 提问面板，关闭提问面板只清理前端输入状态，不删除会话。

## 3. 样式与公式兼容

- [x] 3.1 为选区工具栏补充轻量样式，层级高于正文和普通 cite hover，低于 slide 预览遮罩和 cite pinned modal。
- [x] 3.2 为浮动提问面板补充响应式尺寸、滚动和窄屏约束，保证输入框、按钮和消息流不重叠。
- [x] 3.3 确保选区工具栏不向 Markdown/MathJax 正文插入包裹节点，不触发公式重新渲染异常。
- [x] 3.4 检查 cite token hover/click、cite 详情提问、slide 预览和文本润色按钮与新浮层层级不冲突。

## 4. 自动化测试

- [x] 4.1 更新前端测试，覆盖默认不显示常驻提问框。
- [x] 4.2 添加选中 section 正文后显示工具栏，并点击“提问”打开浮动提问面板的测试。
- [x] 4.3 添加选区提问提交 payload 的测试，确认 `selected_text`、section anchor 和原始 `context_excerpt` 正确。
- [x] 4.4 更新现有 section 提问、cite 详情提问、历史会话和继续追问测试，确认入口改为浮动面板后流程不回归。
- [x] 4.5 添加空选区、跨 section 选区或能力关闭时不显示工具栏的测试。
- [x] 4.6 添加公式相关回归测试，确认选区逻辑不依赖改写 MathJax/Markdown DOM。
- [x] 4.7 运行 `npm test`。
- [x] 4.8 运行 `npm run build`。

## 5. 浏览器验证

- [x] 5.1 使用当前最新一次有效运行生成的 artifacts，不直接复用旧产物；验证前运行 `./run_dev_stack_in_tmux.sh --no-attach` 重启前后端联调环境。
- [x] 5.2 在浏览器中验证主阅读 section 划线后工具栏显示，点击“提问”打开浮动面板，提交后 payload 与回答展示正常。
- [x] 5.3 在浏览器中验证 section 工具条“提问”、cite 详情“提问”和历史会话入口仍能打开同一个浮动面板并继续追问。
- [x] 5.4 在浏览器中验证选中 MathJax 行内公式和块级公式时公式不消失、不变形，工具栏不破坏正文渲染。
- [x] 5.5 在浏览器中验证空选区、跨 section 选区、点击外部、Esc、滚动和窄屏视口下工具栏与提问面板行为正确。
