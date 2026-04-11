## 1. 后端规范化与生成链接入

- [x] 1.1 在 `src/study_content_opt/system_a/graphs/assembly/markdown_normalization.py` 实现共享 Markdown 规范化逻辑，包含控制字符清理、纯公式 fenced block 判定与改写能力。
- [x] 1.2 在 assembly 相关接入点中复用该规范化逻辑，确保 fragment、section 及最终入库正文在需要的位置完成清洗。
- [x] 1.3 更新 assembly 相关 prompt 文案，明确要求公式使用 MathJax 定界符并禁止 fenced code block。

## 2. 历史产物兼容与前端兜底

- [x] 2.1 在 `src/study_content_opt/webapp/service.py` 对 section 正文、带 cite 正文、fragment 内容和引用详情字段接入同一套规范化处理。
- [x] 2.2 在 `frontend/render-basic/src/components/MarkdownContent.vue` 保持与后端语义一致的窄范围公式兼容兜底，确保未清洗历史数据也能正确渲染。

## 3. 测试与验证

- [x] 3.1 为共享规范化逻辑和 assembly 接入补充/更新后端测试，覆盖纯公式 fenced block 转换、普通代码块保留和模型错误输出兜底修正。
- [x] 3.2 补充/更新 webapp API 测试，验证历史产物中的 section 与引用来源详情会被兼容清洗。
- [x] 3.3 运行相关测试与前端构建，确认本次修复不会破坏现有渲染链路。
