## 1. 阅读字号变量与样式接线

- [x] 1.1 在 `frontend/render-basic/src/App.vue` 根容器补充阅读字号语义变量，继续复用现有正文字号输入与持久化逻辑
- [x] 1.2 在 `frontend/render-basic/src/style.css` 中为正文、摘要和解释阅读区接入对应字号与行高变量
- [x] 1.3 确保 cite modal 的按钮、meta、时间戳、页码和标签不被纳入同一字号联动范围

## 2. 阅读区组件联动

- [x] 2.1 让 `Period Summary` 文本接入摘要类阅读字号变量
- [x] 2.2 让 cite pinned modal 中的来源正文接入正文类阅读字号变量
- [x] 2.3 让字幕 explanation、`vlm_summary` 与 `formula_notes` 接入解释类阅读字号变量，并在必要处补充最小语义 class

## 3. 测试与验证

- [x] 3.1 更新 `frontend/render-basic/src/App.spec.ts`，覆盖 summary 阅读区仍能稳定渲染
- [x] 3.2 更新 `frontend/render-basic/src/components/MarkdownContent.spec.ts`，覆盖 cite 来源正文与解释区的结构边界
- [x] 3.3 运行前端相关测试，并执行 `openspec validate sync-viewer-reading-font-size --strict`
