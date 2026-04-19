## 1. Cite DTO 与数据适配

- [x] 1.1 扩展 cite 使用的 `ViewerCitationSlideSource` 契约，为 PPT 证据补齐图片锚点字段，并同步前后端类型定义。
- [x] 1.2 在 webapp service 中为 cite slide 来源按稳定键 join 对应的 slide 图片资源 URL，同时保留历史产物缺图时的空值回退。
- [x] 1.3 为 cite 证据面板中直接展示的字幕 explanation、slide 摘要与公式线索复用统一的 Markdown 兼容清洗逻辑。

## 2. Cite 证据面板展示

- [x] 2.1 重构 pinned cite modal 的模板结构，拆成“来源正文 + 证据卡列表”两层展示，而不是继续平铺 provenance 字段。
- [x] 2.2 为字幕证据卡实现“原始 / 解释”分组展示，覆盖 explanation 与 omission 两种情况。
- [x] 2.3 为 PPT 证据卡实现图片锚点、原始文字、语义摘要与公式线索的卡片式展示，并在缺图时回退为 text-only 卡片。
- [x] 2.4 保持 hover cite 预览轻量，只展示摘要与计数信息，不复制 pinned 证据面板的完整结构。

## 3. 数学公式渲染兼容

- [x] 3.1 让 cite 证据面板中的可阅读文本字段接入与正文一致的 Markdown + MathJax 渲染链。
- [x] 3.2 为 cite 证据项补齐前端窄范围公式兜底，确保历史异常数据中的纯公式 fenced block 仍能在弹层中正确排版。
- [x] 3.3 校验非公式文本、普通代码块和普通列表在 cite 证据卡中不会被误判为数学展示块。

## 4. 回归测试与验收

- [x] 4.1 补充后端测试，验证 cite slide 来源会带上图片锚点，且历史 text-only 数据仍可正常回退。
- [x] 4.2 补充前端组件测试，验证 pinned cite modal 的证据卡结构、字幕原始/解释分组与 PPT 缺图回退。
- [x] 4.3 补充前端或端到端测试，验证 cite 证据项中的数学公式能够渲染，且 hover 预览仍保持轻量摘要行为。
