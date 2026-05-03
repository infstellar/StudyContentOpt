<!--
作用：
  记录 viewer 阅读字号同步改动的设计决策，说明本次调整覆盖范围、样式变量方案和验证策略。

在项目中的位置：
  该文档位于 superpowers 设计规格目录，用于在实现前固定本次前端样式行为边界。
-->

# Viewer 阅读字号同步设计

## 背景

当前 viewer 的“正文字号”控制已经可以影响主阅读区 section 正文，但未同步覆盖以下阅读内容：

- 右侧 `Period Summary`
- cite/fragment 详情弹层中的“来源正文”
- cite 证据面板中字幕卡片的“解释”
- cite 证据面板中 PPT 卡片的解释性文本，例如 `vlm_summary` 与 `formula_notes`

这导致用户调大或调小正文字号后，正文与补充解释区域的阅读密度不一致，形成明显割裂。

## 目标

本次改动希望让“正文字号”真正成为 viewer 的统一阅读字号控制，并满足以下目标：

1. 用户调整字号后，正文、summary、fragment 来源正文、字幕解释、slide 解释同步变化。
2. 保持操作性与元信息区域的视觉密度稳定，不让按钮、时间戳、标签等非正文元素跟着过度放大。
3. 尽量复用现有 `--reader-font-size` 机制，避免引入新的状态流或重复配置入口。

## 非目标

本次不处理以下内容：

- 左右侧面板中的按钮、chip、meta label、时间戳等操作型或元信息字号
- quiz 交互块的单独字号策略
- 标题层级、导航层级和页面整体排版的重新设计

## 方案选择

本次采用“语义化阅读字号变量”的方案，而不是把所有目标元素直接改成同一个固定值。

### 方案概述

保留根容器当前输出的 `--reader-font-size`，并在样式层补充少量派生语义变量，例如：

- 阅读正文变量：用于主 section 正文与 cite 来源正文
- 阅读摘要变量：用于 `Period Summary`
- 阅读解释变量：用于字幕解释和 slide 解释文本

这些变量都由同一个用户输入字号派生而来，但允许不同阅读区维持轻微层次差异，例如摘要或解释区可以在与正文联动的前提下保持接近但不完全相同的行高与字号比例。

## 详细设计

### 1. 状态与变量出口

在 `frontend/render-basic/src/App.vue` 中继续由根级容器统一输出阅读字号相关 CSS 变量。

设计要求：

- 不新增新的响应式状态
- 不改变 localStorage key 与现有字号输入逻辑
- 继续以当前 `readerFontSizePx` 为单一事实来源

### 2. 样式语义分层

在 `frontend/render-basic/src/style.css` 中把涉及阅读内容的区域分为三类：

1. 主阅读正文  
   继续由现有 `markdown-content` 及其衍生区域消费阅读字号变量。

2. 阅读摘要  
   `Period Summary` 使用独立 class 接入阅读字号派生变量，保证它与正文同步缩放，但仍可保持适合侧栏阅读的行高。

3. 阅读解释  
   cite 证据中的字幕解释、slide 解释文本接入解释类变量。解释类内容应跟随字号变化，但不扩大解释区标题、时间信息、实体标签等元信息元素。

### 3. 覆盖范围

本次明确覆盖以下 DOM 语义区域：

- `period-summary-text`
- cite pinned modal 中“来源正文”的 Markdown 内容
- 字幕证据卡中“解释”内容对应的 Markdown 内容
- slide 证据卡中 `vlm_summary` 与 `formula_notes` 对应的 Markdown 内容

本次不要求同步以下区域：

- cite 面板 header、eyebrow、meta badge
- 证据卡中的时间戳、slide 页码、按钮
- provenance 统计摘要，例如“字幕 2 条 / PPT 1 页”

### 4. 组件边界

`frontend/render-basic/src/components/MarkdownContent.vue` 继续负责渲染 cite 详情中的正文和 Markdown 证据内容。

这里的设计原则是：

- 优先复用已有 `markdown-content` class，让 MathJax 与 Markdown 渲染链保持不变
- 若现有类名不足以表达“来源正文”和“解释正文”的不同语义，只增加最小量 class，不调整数据结构
- 不把字号控制逻辑下沉为组件 prop，避免样式语义和状态语义耦合

## 测试与验证

### 自动化验证

至少执行 `frontend/render-basic` 相关测试，重点关注：

- `App.spec.ts`
- `MarkdownContent.spec.ts`

需要确保：

- cite companion 仍能正常展开与渲染
- summary 与 cite 详情相关 DOM 结构未被本次改动破坏

### 人工验证

建议在本地 viewer 中手动验证以下场景：

1. 调整正文字号后，section 正文、Period Summary、cite 来源正文同步变化。
2. 打开包含字幕 explanation 的 cite，确认“解释”内容与字号联动。
3. 打开包含 PPT `vlm_summary` 或 `formula_notes` 的 cite，确认解释区同步联动。
4. 检查按钮、badge、时间戳没有被连带放大到影响布局。

## 风险与缓解

### 风险 1：cite 弹层内不同文本层级被一并放大

缓解方式：

- 只让正文类 Markdown 容器接入阅读字号变量
- 保持 header、meta、按钮沿用原有固定字号

### 风险 2：摘要区在侧栏中放大后占用空间过多

缓解方式：

- 允许 `Period Summary` 使用与正文联动但独立的行高配置
- 保持摘要卡片的外层间距不跟随放大

### 风险 3：样式选择器过散，后续继续扩展时难以维护

缓解方式：

- 通过语义变量命名区分“正文 / 摘要 / 解释”
- 在必要的 class 上集中声明，而不是到处写临时 `font-size`

## 实施结论

本次将以“统一字号来源 + 语义化阅读变量”的方式完成 viewer 阅读字号同步，覆盖 summary、fragment 来源正文和 slide/字幕解释正文，同时保持操作元素与元信息元素的视觉密度不变。
