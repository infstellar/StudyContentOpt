## 1. 服务层 slide 文本兼容输出

- [x] 1.1 在 `src/study_content_opt/webapp/service.py` 中为 `ViewerSlide` 构造流程接入 `sanitize_markdown_text()`，确保 `vlm_summary` 和 `extracted_text` 在 API 输出前完成公式兼容清洗。
- [x] 1.2 为 slide DTO 输出补充后端测试，覆盖 `vlm_summary` 清洗、`extracted_text` 回退清洗，以及普通非公式内容保持原样的场景。

## 2. 前端 Slides 面板公式渲染

- [x] 2.1 新增轻量 slide 文本渲染组件，复用现有 Markdown + MathJax 的核心处理方式，并提供适合侧栏卡片和预览弹层的紧凑样式。
- [x] 2.2 在 `frontend/render-basic/src/App.vue` 中把 `Slides` 面板卡片摘要和预览弹层摘要切换为新组件渲染，统一使用 `vlm_summary || extracted_text || "暂无摘要"` 的展示规则。
- [x] 2.3 更新前端类型或样式文件，确保 slide 文本渲染后的布局、选中态和预览弹层在桌面与窄屏下都保持可读。

## 3. 回归验证

- [x] 3.1 为前端 slide 文本组件补充测试或最小可验证用例，覆盖公式可渲染、普通文本保持原语义和侧栏/弹层一致展示规则。
- [x] 3.2 运行本次变更涉及的后端测试与前端构建或测试命令，确认 Slides 面板、预览弹层和现有正文公式渲染链没有回归。
