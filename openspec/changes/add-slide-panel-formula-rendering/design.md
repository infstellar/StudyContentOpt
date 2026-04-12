## Context

当前 viewer 已经为 section 正文和引用来源建立了较完整的 Markdown + MathJax 渲染链：后端通过 `sanitize_markdown_text()` 清理控制字符与纯公式 fenced block，前端通过 `MarkdownContent.vue` 做公式占位保护与 typeset。相比之下，右侧 `Slides` 面板和 slide 预览弹层仍然把 `vlm_summary` / `extracted_text` 直接作为普通文本插入 `<p>`，因此即使 slide 文本里已经带有 `\(...\)`、`\[...\]` 或可保守识别的纯公式 fenced block，也不会进入可渲染链路。

这次改动横跨 viewer DTO 构造、前端 slide 卡片渲染和预览弹层，但不涉及 slide 处理主链路、存储格式迁移或 MathJax 全局配置调整。约束在于：侧栏 slide 卡片本身是可点击按钮，不能把正文区那套包含 cite 交互按钮的复杂 DOM 直接嵌进去；同时还要保持现有简洁紧凑的右侧栏布局，不让公式渲染破坏滚动和选中交互。

## Goals / Non-Goals

**Goals:**
- 让 `Slides` 面板和 slide 预览弹层中的摘要文本能够稳定渲染 MathJax 公式。
- 让 slide 文本在进入前端前复用后端现有 Markdown 兼容清洗规则，确保历史数据与新数据行为一致。
- 保持 slide 侧栏的紧凑布局和整卡点击交互，不引入 cite 面板、额外弹窗或复杂交互分支。
- 确保普通文本摘要、非公式代码示例和无公式 slide 继续按原有阅读语义展示。

**Non-Goals:**
- 不改造 slide_processing 阶段的 `vlm_summary`、`formula_notes` 生成策略。
- 不扩展 MathJax 的全局扫描范围，也不让其直接扫描所有 `pre` / `code` 节点。
- 不把 slide 卡片升级为完整正文阅读器，不在其中支持 cite token、折叠段落或复杂 Markdown 扩展。
- 不修改历史产物文件本身，历史兼容仍然通过 webapp 输出层完成。

## Decisions

### 1. 服务层直接清洗 slide 文本字段，而不是把兼容逻辑全部留给前端
- 决策：`webapp/service.py` 在构造 `ViewerSlide` 时，对 `vlm_summary` 和 `extracted_text` 分别复用 `sanitize_markdown_text()`，让 API 输出的 slide 文本已经具备公式兼容语义。
- 原因：这样可以让前后端对 slide 文本采用与 section 相同的兼容基线，也能让未来其他消费 viewer DTO 的入口直接受益，而不是把“公式能不能显示”完全绑定到某一个前端实现上。
- 备选方案：
  - 仅前端渲染前清洗：实现更快，但 API 仍持续输出未规范化文本，其他消费方无法复用。
  - 回写或迁移历史产物：覆盖范围更广，但明显超出本次修复范围，也增加回滚成本。

### 2. 新增轻量 `SlideTextContent` 组件，而不是复用完整 `MarkdownContent.vue`
- 决策：前端新增只负责“紧凑 Markdown + MathJax 渲染”的 slide 文本组件，复用公式占位保护与 typeset 思路，但不携带 cite token、hover 面板和弹层逻辑。
- 原因：`MarkdownContent.vue` 内部包含 cite 交互、固定面板、模态弹窗和一批正文专用样式，直接复用会把不需要的交互带入 slide 卡片按钮内部，增加 DOM 合法性和事件冒泡风险。拆出轻量组件可以更容易控制样式密度和交互边界。
- 备选方案：
  - 直接复用 `MarkdownContent.vue`：代码复用高，但侧栏按钮里嵌套交互节点的风险更高，样式也偏重。
  - 在 `App.vue` 中内联一段 `markdown-it` 逻辑：短期简单，但会复制公式处理逻辑，后续更难维护。

### 3. 卡片与预览弹层共用同一份“展示文本选择规则”
- 决策：侧栏卡片和预览弹层都采用统一规则展示 `vlm_summary || extracted_text || "暂无摘要"`，并都通过同一个轻量组件渲染。
- 原因：如果侧栏和弹层分别使用不同字段或不同渲染器，用户会看到同一页 slide 在两个入口中的文本内容和公式样式不一致。共享规则可以让测试更集中，也便于后续只在一处调整格式策略。
- 备选方案：
  - 卡片只显示纯文本摘要、弹层才渲染 Markdown：实现成本低，但不能真正解决用户在 `Slides` 面板里看到公式乱码的问题。
  - 卡片显示 `formula_notes`、弹层显示 `vlm_summary`：会带来信息来源分裂，不利于理解。

### 4. 保持现有 DTO 字段名，调整字段语义为“可直接渲染的兼容 Markdown 文本”
- 决策：继续沿用 `ViewerSlide.vlm_summary` 与 `ViewerSlide.extracted_text` 字段，不额外引入并行的 `rendered_*` 字段；变更点放在服务层输出语义和前端渲染方式。
- 原因：这次 change 的核心是让已有展示文本进入可渲染链路，而不是扩展新的数据模型。保留字段名可以减少前后端类型同步和兼容分支，避免出现“原始文本”和“渲染文本”并存后被误用。
- 备选方案：
  - 新增 `renderable_summary` 等字段：语义更显式，但 DTO 和前端状态都要同步膨胀，且需要处理新旧字段优先级。

## Risks / Trade-offs

- [Markdown 渲染进入 slide 卡片后，文本高度可能明显增加] → 通过单独的紧凑样式约束字号、段距与溢出行为，并在任务中加入人工 UI 验证。
- [服务层清洗后，某些本应显示为代码示例的 slide 文本被误判成公式] → 继续沿用现有保守启发式，只处理高度确定的纯公式 fenced block，并为普通代码示例补测试。
- [轻量组件复制过多 `MarkdownContent.vue` 逻辑，后续与正文区规则漂移] → 只抽取必要的公式保护与渲染步骤，尽量复用已有工具函数或保持实现最小化，并为 slide 文本增加独立样例测试。
- [在可点击按钮内部渲染 HTML 后，后续若摘要里出现链接等交互节点会带来可访问性问题] → 当前 scope 限定为 viewer 自有 slide 摘要文本，不支持交互式 Markdown；实现时明确禁用 HTML 直出并保留紧凑渲染范围。

## Migration Plan

- 发布后，历史 viewer 数据会在 `webapp` 构造 `ViewerSlide` 时即时清洗，无需改写已有 `learning_material.json`。
- 前端上线后，`Slides` 面板和预览弹层会自动切换到新的轻量渲染组件，不需要额外配置或数据迁移。
- 如果出现误判或侧栏布局回归，可先回滚 `App.vue` 对新组件的接入；服务层清洗和前端渲染解耦，便于分层定位问题。

## Open Questions

- 当前没有阻塞实现的开放问题；若后续发现 `formula_notes` 需要独立展示，应作为后续单独 change 处理，而不是并入本次公式渲染修复。
