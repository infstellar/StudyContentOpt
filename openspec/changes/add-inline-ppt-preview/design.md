## Context

`add-ppt-line-insertion-agent` 已让最终 section 正文可以包含 Markdown 图片语法，viewer 前端继续通过 `MarkdownContent.vue` 渲染正文。右侧 slide 侧栏已有点击缩略图打开大图预览的交互，cite PPT 证据卡也已经能展示图片锚点，但正文内由 line patch 插入的 PPT 图片仍只是普通 `<img>`，缺少放大查看能力。

本变更只处理 viewer 交互层。它不改变 PPT 插入 agent、line patch payload、viewer BFF DTO 或 LLM 路由。由于没有新增或重命名会触发 LLM 调用的 operation_name，不需要同步修改 `config/llm_route_chains.yaml` 或 `config/llm_route_chains.example.yaml`。

## Goals / Non-Goals

**Goals:**

- 让正文中的 PPT Markdown 图片可以通过点击或键盘打开大图预览。
- 尽量复用右侧 slide 侧栏已有预览遮罩的视觉和关闭机制。
- 在图片 URL 能匹配 viewer 当前材料的 slide 数据时，预览层展示页码、slide id、摘要等元数据。
- 在图片 URL 无法匹配 slide 数据时，仍以图片 URL、alt 文本和邻近 caption 打开轻量预览。
- 保持 cite hover、pinned cite 面板、提问入口、文本润色和右侧 slide 侧栏行为不变。

**Non-Goals:**

- 不改变 PPT line patch 生成格式，不新增 `reading_blocks` 或 slide block DTO。
- 不新增后端接口或数据库字段。
- 不重新生成课程 artifacts。
- 不把所有 Markdown 图片都强制当作 PPT；只有正文内容区中可识别为 PPT/slide 资源的图片进入放大交互。

## Decisions

### 1. 在 Markdown 渲染组件内做事件委托

`MarkdownContent.vue` 已经负责正文 HTML 渲染、cite token 事件委托和 MathJax typeset。正文图片来自 `v-html`，无法直接绑定 Vue 组件事件，因此应在容器上监听 click/keydown，并通过 `event.target.closest()` 找到可预览图片。

备选方案是在 Markdown 渲染阶段把图片转换成 Vue 组件。这个方案能获得更强结构化控制，但会扩大 Markdown renderer 职责，并影响已有公式、cite 和 HTML 安全边界；本变更只需要轻量交互，因此不采用。

### 2. 新增 inline 图片预览事件，而不是直接复用 `ViewerSlide`

`ViewerSlide` 要求有 `slide_instance_id`、`slide_id`、`page_index`、`renderer_type` 等完整字段，而正文 Markdown 图片只保证有 `src` 和 `alt`。因此 `MarkdownContent.vue` 应发出一个轻量 payload，例如 `{ imageUrl, altText, captionText, matchedSlideId? }`，根组件再尝试匹配现有 `ViewerSlide` 或 `ViewerCitationSlideSource`。

若匹配成功，预览层可复用 slide 元数据；若匹配失败，预览层仍能展示图片和 alt/caption。这样可以避免为了预览普通 URL 图片而伪造完整 slide DTO。

备选方案是要求后端在 patched content 中注入 `data-slide-id`。这会改变 line patch payload 或 BFF HTML 投影，和“Markdown 图片作为唯一格式”的既有设计冲突，因此不作为第一版要求。

### 3. URL 匹配采用规范化比较

viewer 当前可能同时出现绝对 URL、相对 `/api/assets?path=...` URL，以及浏览器解析后的完整 URL。匹配时应规范化为稳定键：

- 优先比较 `URL.pathname + URL.search`。
- 对同源绝对 URL 与相对 URL 视为同一资源。
- 对无法解析的 URL 回退为原始字符串。

匹配候选包括当前 period 的 `slides`、材料中其他 period 的 slides，以及 active citation sources 中的 `source_slides`。第一优先级使用当前 period slides，避免同一图片在不同上下文重复出现时选错学习上下文。

### 4. 预览层复用现有遮罩样式并补充泛化状态

`App.vue` 当前已有 `previewingSlide` 状态和 `.preview-overlay` 样式。实现时可以把状态扩展为通用 `PreviewImageState`，或保留 `previewingSlide` 并新增 `previewingInlinePptImage`。界面上保持同一套遮罩、关闭按钮、大图区域和摘要区域，避免学习者面对两种不同放大机制。

关闭方式 MUST 包含关闭按钮、点击遮罩和 Escape。打开预览时应避免背景滚动；关闭后焦点应尽量回到触发图片或其可聚焦包装元素。

### 5. 正文图片可访问性与识别规则

可预览图片在正文中应具备：

- `tabindex="0"` 或按钮式包装，支持 Enter/Space 打开。
- `role="button"` 或清晰的 aria label。
- focus-visible 样式和 `cursor: zoom-in`。
- 响应式尺寸，不能横向撑破正文。

识别规则应保守：图片 URL 或 alt/caption 中包含 PPT/slide 线索、URL 能匹配已知 slide 图片，或图片位于由 PPT line patch 生成的正文上下文时才启用。若未来 Markdown 中有非 PPT 图片，仍允许它作为普通内容显示。

### 6. 浏览器验证范围

浏览器验证必须覆盖 viewer 材料详情页，且使用当前最新一次有效运行生成的含 PPT line patches artifacts，不直接复用旧产物。每次浏览器验证前必须运行 `./run_dev_stack_in_tmux.sh --no-attach` 重启前后端联调环境。

关键主流程：

- 桌面宽度下打开材料详情，点击正文内 PPT 图片，确认大图预览打开。
- 通过关闭按钮、点击遮罩和 Escape 关闭预览。
- 使用键盘 Tab 聚焦正文 PPT 图片，按 Enter 或 Space 打开预览。
- 点击右侧 slide 侧栏缩略图，确认原有预览机制仍可用。
- 打开包含 cite 的 section，确认 cite hover 和 pinned cite 面板不受正文图片事件委托影响。

必要边界场景：

- 图片 URL 匹配不到任何 slide 元数据时仍能打开轻量预览。
- 移动宽度下正文图片不溢出，预览大图在视口内可滚动查看。
- 图片资源 404 或加载失败时页面不崩溃，并保留 alt/caption 或错误提示空间。

## Risks / Trade-offs

- [Risk] 事件委托可能误拦截 cite 面板中的 PPT 证据图片。→ Mitigation: 只在主正文 `MarkdownContent` 容器内处理，并检查目标图片是否属于 section content，而不是全局监听。
- [Risk] URL 匹配在部署域名、相对路径和编码差异下不稳定。→ Mitigation: 使用规范化键比较，并在匹配失败时提供轻量预览降级。
- [Risk] 把图片变成可聚焦元素可能增加键盘 Tab 停靠点。→ Mitigation: 只对可识别 PPT 图片启用，并提供清晰 aria label。
- [Risk] 复用现有 preview 样式时可能让 slide DTO 和 inline image 状态混杂。→ Mitigation: 定义独立的预览状态类型，模板层通过统一计算属性读取标题、图片 URL 和说明。

## Migration Plan

1. 为 `MarkdownContent.vue` 增加正文 PPT 图片识别、事件委托和 `openInlinePptPreview` emit。
2. 在 `App.vue` 增加 inline 图片预览状态、URL 匹配辅助函数和统一预览展示数据。
3. 更新 CSS，补齐正文 PPT 图片可点击、聚焦、响应式和预览层降级样式。
4. 补充前端单元测试和浏览器验证。

回滚时移除新增事件委托和 inline 预览状态即可；正文 Markdown 图片仍会按普通图片显示，后端产物不需要迁移。

## Open Questions

当前没有阻塞 implementation 的开放问题。第一版按 URL/alt/caption 降级预览，不要求后端为 patched Markdown 注入额外 data 属性。
