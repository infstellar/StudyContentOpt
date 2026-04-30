## 1. 后端类别标签契约

- [x] 1.1 在 `ViewerCitationSource` 中新增可选短类别字段，并补充中文 docstring 说明其展示用途和回退语义
- [x] 1.2 在 webapp 服务层实现 cite 短类别映射函数，覆盖 `faq`、`statement`、`multi_perspective`、`rhetorical_question`、`overview`、`raw_material_restatement`
- [x] 1.3 在构造 `citation_sources` 时填充短类别字段，未知策略或未知来源标签保持空值

## 2. 前端 inline cite 展示

- [x] 2.1 更新前端 `ViewerCitationSource` 类型，声明短类别字段为可选字段
- [x] 2.2 调整 `MarkdownContent` 的 inline cite 渲染逻辑，根据 `citation_sources` 显示 `短类别 cite_id`
- [x] 2.3 保持 `data-cite-id`、点击、hover、pinned 弹窗逻辑继续只使用原始 `cite_id`
- [x] 2.4 为缺失短类别、缺失 citation source 和多 cite 混合场景实现裸 `cite_id` 回退

## 3. 测试覆盖

- [x] 3.1 增加或更新 webapp API 测试，断言可识别策略返回短类别字段且 `content_with_cite` 仍保持 `[cite:F0001]`
- [x] 3.2 增加后端未知策略或未知来源标签测试，断言不编造短类别且 citation source 其他字段保留
- [x] 3.3 增加 `MarkdownContent` 前端测试，覆盖单 cite 展示 `问答 F0001`
- [x] 3.4 增加 `MarkdownContent` 前端测试，覆盖多 cite 分别展示类别且仍可独立点击
- [x] 3.5 增加 `MarkdownContent` 前端测试，覆盖短类别缺失时回退显示裸 `cite_id`

## 4. 验证

- [x] 4.1 运行相关 Python 测试，至少覆盖 `tests/test_webapp_api.py`
- [x] 4.2 运行前端组件测试，至少覆盖 `frontend/render-basic/src/components/MarkdownContent.spec.ts`
- [x] 4.3 运行 `openspec validate show-cite-category-labels --strict` 并修复所有规格问题
