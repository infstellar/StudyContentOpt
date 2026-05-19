## Context

当前 viewer 的提问能力已经有比较完整的前端流程：`App.vue` 维护 `questionComposer`、`questionText`、提交状态和历史消息；section 工具条、cite 详情弹层会把不同 anchor 写入同一个 composer，再通过 `submitQuestion()` 调用现有后端接口。这个设计适合复用，不需要新增后端契约。

问题在于入口形态不贴合阅读动作。用户划线时已经表达了“我要围绕这段文字做点什么”的意图，继续去找 section 工具条或右侧常驻框会打断阅读。新的选区工具栏应成为入口层，而不是改变提问的数据模型。

同时，正文由 Markdown + MathJax 渲染，cite token 也在 `MarkdownContent` 中通过 `v-html` 和事件代理工作。选区交互必须只读取 Selection/Range，不改写正文 DOM，避免破坏 MathJax typeset 后生成的节点、公式复制行为和 cite 浮层。

## Goals / Non-Goals

**Goals:**

- 在可提问的正文区域选中文本后，显示靠近选区的浮动工具栏。
- 工具栏点击“提问”后，复用现有提问 composer、现有提交接口和现有会话追加逻辑。
- 让 section 工具条、cite 详情和选区工具栏打开同一个按需浮动提问面板。
- 移除右侧常驻提问框占位，避免没有提问意图时占用右侧阅读辅助区域。
- 选区提问打开面板后显示当前 period 与 section 信息，帮助用户确认问题上下文。
- 选区文本作为 `selected_text` 随提问提交，section/cite anchor 与 `context_excerpt` 仍由触发位置决定。
- 与 MathJax 渲染后的公式节点兼容，不包裹、不替换、不重排正文 DOM。
- 通过单元测试和浏览器验证覆盖主流程与边界场景。

**Non-Goals:**

- 不新增后端 API，不改变 `POST /api/questions` 请求/响应结构。
- 不做多动作工具栏；首版只放“提问”。
- 不做跨 section 选区的语义合并。
- 不把选区内容写回 material，不生成持久化 annotation/highlight。
- 不改变 cite hover/pinned 弹层的数据结构和定位策略。

## Decisions

### 决策一：选区工具栏归 App 统一管理，而不是写进 Markdown 渲染 HTML

选区工具栏状态放在 `App.vue`，通过 section 卡片、Markdown 容器和全局 selection 事件识别当前选区。这样工具栏能直接拿到 section 对象，构造现有 question composer 所需的 anchor 和 context excerpt。

备选方案是把工具栏写进 `MarkdownContent.vue`。它离正文 DOM 最近，但无法自然获取所在 section 的完整提问上下文，最终仍要把更多状态上抛到 App，反而让边界更绕。

### 决策二：只读取 Selection/Range，不修改正文 DOM

选区检测使用 `window.getSelection()`、`Range.getBoundingClientRect()` 和 `Range.commonAncestorContainer`。工具栏通过 Teleport 或 fixed 定位渲染在正文外层，不向正文插入 marker/span。

这样可以避免影响 MathJax 的 CHTML/SVG 节点、MarkdownIt 渲染内容、cite token 事件代理和浏览器原生选区。

### 决策三：有效选区必须落在单个 section 的阅读正文内

首版只支持单 section 内选区。判定方式是从 selection 的 common ancestor 或 range 端点向上查找最近的 section 容器，并确认选区没有跨出该容器。跨 section、右侧面板、slide 预览、cite 弹层之外的选区不显示工具栏。

这个约束让 anchor 明确，也避免把多个 section 的上下文拼到一次提问里。

### 决策四：提问面板改为按需浮动层，入口复用同一 composer

现有 `questionComposer` 保留为唯一提问状态。section 工具条、cite 详情、历史会话和选区工具栏都只负责设置 composer；模板层把提问面板从右侧常驻区域移动到 body 级浮动层。面板打开后仍展示目标标签、历史消息、输入框、提交状态和本轮回答。

选区工具栏触发时，composer 的 `selectedText` 使用冻结的选区文本，并在面板顶部展示当前 period 标题和 section 标签/类型，便于用户确认本次问题会锚定到哪里。section/cite 按钮触发时继续读取当前 selection 作为可选上下文，保持旧行为。

### 决策五：提问面板显式展示上下文，而不是只展示内部 targetLabel

提问面板应把“当前 period”和“当前 section”作为可读上下文展示出来。section 可优先使用 `content_type`，没有时回退到 `section_id`；period 可优先使用当前 `period.title`，没有时回退到 `period_id`。cite/fragment 提问仍显示 cite 标签，同时保留所属 period/section，避免用户在来源弹层里提问时忘记问题归属。

备选方案是只展示现有 `targetLabel`。实现最短，但 targetLabel 对选区提问和 cite 提问都不够解释上下文，因此不采用。

### 决策六：浮动层关闭不清空已提交历史

关闭提问面板只清理当前前端 composer 和输入状态，不删除后端会话。后续用户通过 section 历史会话入口仍能回读同一 section 的消息流。

### 决策七：工具栏与 cite 弹层共享但不抢占层级

选区工具栏层级应高于正文和普通 cite hover 预览，但低于 slide 预览遮罩和 cite pinned modal。点击 cite token 时优先走 cite 事件，已有 pinned modal 打开时不显示选区工具栏，避免两个浮层围绕同一段文字竞争。

### 决策八：浏览器验证覆盖真实选择与公式

实现后需要在浏览器里验证：

- 主阅读 section 中划线后工具栏出现在选区附近，点击“提问”打开浮动提问面板。
- 浮动提问面板显示当前 period 与 section 信息，能让用户确认提问上下文。
- 提交问题时 payload 仍包含原有 section anchor、context excerpt，并新增选区文本。
- 点击 section 工具条“提问”和 cite 详情“提问”仍打开同一个浮动面板。
- 选中 MathJax 渲染后的行内/块级公式文本时，不破坏公式渲染，不向公式节点写入包装 DOM。
- 空选区、跨 section 选区、点击工具栏外部、按 Esc 和滚动后工具栏能正确收起或重新定位。
- 窄屏下工具栏和提问面板不超出视口，文字不相互遮挡。

## Risks / Trade-offs

- [浏览器 Selection 在 MathJax CHTML 节点上的文本可能与原始 TeX 不完全一致] → 首版接受浏览器可复制文本作为 `selected_text`，事实上下文仍由原始 section/cite 文本提供。
- [跨 section 选区被用户期待可提问] → 首版不支持，避免 anchor 不明确；后续可以新增 material-level 或 multi-section anchor。
- [浮层定位在滚动和缩放后漂移] → 工具栏基于 Range rect 定位，并在 scroll/resize/selectionchange 时隐藏或重算。
- [工具栏与 cite hover 预览同时出现] → cite token 交互优先；pinned cite modal 打开时禁用正文选区工具栏。
- [常驻提问框移除后入口不明显] → 保留 section 和 cite 的显式“提问”按钮，选区工具栏只是新增阅读中快捷入口。

## Migration Plan

1. 保留现有后端接口和前端提问状态结构。
2. 在前端增加选区工具栏状态和定位逻辑。
3. 将提问面板模板移动为按需浮动层，右侧 panel 不再渲染 question panel。
4. 更新 section/cite/历史会话入口，确认都打开同一浮动面板。
5. 补充前端测试和浏览器验证。

回滚时可以关闭选区工具栏入口，并把 question panel 模板放回右侧 panel；后端数据和 API 不需要迁移。

## Open Questions

无。
