## 1. 前端交互建模

- [x] 1.1 在 `MarkdownContent.vue` 中定义正文 PPT 图片预览 emit payload，包含图片 URL、alt 文本、邻近 caption、触发元素和可选匹配线索
- [x] 1.2 为正文 Markdown 内容容器添加图片点击事件委托，只处理可识别为 PPT/slide 资源的图片
- [x] 1.3 为可预览正文 PPT 图片补充键盘入口，支持 Tab 聚焦后按 Enter 或 Space 打开预览
- [x] 1.4 确保图片事件委托不会拦截 cite token、cite 面板、FAQ、提问入口或文本润色入口事件

## 2. 预览状态与元数据匹配

- [x] 2.1 在 `App.vue` 中新增 inline PPT 图片预览状态，或把现有 slide preview 状态泛化为统一图片预览状态
- [x] 2.2 实现图片 URL 规范化匹配函数，支持相对 `/api/assets?...`、同源绝对 URL 和不可解析 URL 的降级比较
- [x] 2.3 按当前 period slide、材料内其他 period slide、当前 citation slide 来源的优先级匹配可用元数据
- [x] 2.4 匹配成功时在预览层展示页码、slide id、摘要或抽取文字；匹配失败时使用 URL、alt 文本和 caption 展示轻量预览
- [x] 2.5 支持关闭按钮、点击遮罩和 Escape 关闭 inline PPT 图片预览，并尽量把焦点还给触发图片

## 3. 样式与可访问性

- [x] 3.1 为正文内可预览 PPT 图片添加响应式尺寸、`zoom-in` 指针反馈和可见 focus 样式
- [x] 3.2 为预览层补齐通用图片标题、说明、加载失败和长 caption 的布局样式
- [x] 3.3 验证桌面和移动宽度下正文图片、预览大图和说明文本都不会横向溢出
- [x] 3.4 为可预览图片补充清晰的 aria label 或 role，避免屏幕阅读器只读出裸图片 URL

## 4. 路由与配置确认

- [x] 4.1 确认本变更不新增或重命名任何 LLM operation_name、策略执行层或 provider 调用入口
- [x] 4.2 记录无需修改 `config/llm_route_chains.yaml` 与 `config/llm_route_chains.example.yaml` 的原因：本变更仅涉及 viewer 前端交互

## 5. 自动化测试

- [x] 5.1 添加或更新 `MarkdownContent.spec.ts`，覆盖正文 PPT 图片点击触发 preview emit
- [x] 5.2 添加或更新 `MarkdownContent.spec.ts`，覆盖 Enter/Space 键盘打开预览以及 cite token 事件不被误拦截
- [x] 5.3 添加或更新 `App.spec.ts`，覆盖 inline 图片 URL 匹配当前 slide 元数据并打开大图预览
- [x] 5.4 添加或更新 `App.spec.ts`，覆盖图片 URL 无法匹配 slide 时仍打开轻量预览
- [x] 5.5 添加回归测试，确认右侧 slide 侧栏缩略图原有预览行为仍可用
- [x] 5.6 运行 `cd frontend/render-basic && npm test -- --run`

## 6. 浏览器验证

- [x] 6.1 使用当前最新一次有效运行生成的含 PPT line patches artifacts 验证，不直接复用旧产物
- [x] 6.2 每次浏览器验证前运行 `./run_dev_stack_in_tmux.sh --no-attach` 重启前后端联调环境
- [x] 6.3 在 viewer 材料详情页桌面宽度下点击正文内 PPT 图片，确认预览层打开并显示大图
- [x] 6.4 在 viewer 材料详情页用键盘 Tab 聚焦正文 PPT 图片，按 Enter 和 Space 均可打开预览
- [x] 6.5 分别用关闭按钮、点击遮罩和 Escape 关闭预览，确认阅读位置与页面状态稳定
- [x] 6.6 在移动宽度下验证正文 PPT 图片不溢出，预览层大图与 caption 可读可关闭
- [x] 6.7 验证图片 URL 匹配不到 slide 元数据时仍能打开轻量预览
- [x] 6.8 验证同一 section 中 cite hover、pinned cite 面板、提问入口和文本润色入口继续可用

## 7. 收尾校验

- [x] 7.1 运行 `openspec validate add-inline-ppt-preview --strict`
- [x] 7.2 复查新增代码注释和 docstring，确保新增注释使用中文且解释调用场景或非显而易见约束
- [x] 7.3 记录最终验证命令和浏览器验证结果，作为 apply 完成后的汇总依据
