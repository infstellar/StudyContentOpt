## Why

当前 cite 弹层已经能展示 fragment 来源详情，但它仍然更像“调试信息展开层”，而不是用户可阅读、可核对的证据视图。数学公式在引用依据里没有统一渲染，PPT 引用缺少图片锚点，原始内容与解释内容也缺乏清晰的卡片化包装，导致“原始资料解释层”在 cite 场景中的价值没有被完整体现。

## What Changes

- 将 cite pinned 弹层重新定义为“证据阅读面板”，不是简单罗列 fragment、字幕和 slide 字段。
- 为 cite 场景下的 slide 来源补齐可展示的视觉锚点，让用户在引用详情中直接看到对应 PPT 图片，而不只看到抽取文字和语义摘要。
- 让引用依据中的字幕解释、slide 抽取文字、slide canonical semantics 与公式线索复用统一的 Markdown + 数学公式渲染链，而不是继续以纯文本 `<p>` 输出。
- 调整 cite 弹层的信息结构与样式包装，把“来源正文”“原始锚点”“解释内容”“视觉证据”组织成更清晰的分组卡片。
- 保持正文 fragment 的 raw-grounded provenance 与 canonical slide semantics 边界不变；本次只升级 viewer/BFF 的读取与展示方式，不新增第二份 slide LLM 结果。
- 为 cite 预览、固定弹层、历史产物回退与数学内容展示补充测试，确保新旧产物都能正常打开。

## Capabilities

### New Capabilities
- `cite-evidence-panel`: 将 cite 详情升级为面向阅读的证据面板，支持字幕与 PPT 证据卡、原始/解释分组以及 PPT 图片锚点展示。

### Modified Capabilities
- `formula-rendering-compatibility`: 公式兼容与 MathJax 渲染范围扩展到 cite 证据面板中的引用依据项，而不只覆盖正文、来源全文和 slides 面板。

## Impact

- 受影响后端模块：
  - `src/study_content_opt/webapp/models.py`
  - `src/study_content_opt/webapp/service.py`
- 受影响前端模块：
  - `frontend/render-basic/src/components/MarkdownContent.vue`
  - `frontend/render-basic/src/types.ts`
  - cite 弹层相关样式与测试
- 受影响数据契约：
  - cite 用 `ViewerCitationSlideSource` 需要新增可视锚点字段，例如 slide 图片 URL
- 兼容性影响：
  - 历史产物仍需支持 raw-only 或 text-only 回退，缺失图片或 explanation 字段时不得阻断 cite 弹层打开
