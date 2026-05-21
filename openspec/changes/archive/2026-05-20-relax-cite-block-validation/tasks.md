## 1. 校验边界调整

- [x] 1.1 梳理 `composition.py` 中 block 级 cite 校验、cite span 解析和 composition failure 抛出路径，确认阻断性问题与非阻断问题的分流点。
- [x] 1.2 将“Markdown block 未以 cite marker 结尾”改为非阻断诊断，确保不会单独触发 `CompositionFailureError`。
- [x] 1.3 保留未知 cite id、无可用 cite、尾部裸文本等来源合法性问题的阻断逻辑。
- [x] 1.4 确认放行后的 `ComposedSection.content_with_cite`、`content`、`citation_spans` 和来源聚合字段仍按现有结构生成。

## 2. 测试覆盖

- [x] 2.1 增加 LLM-B 输出公式引导句和独立公式块未以 cite 结尾但后续 cite 合法时可通过的测试。
- [x] 2.2 增加普通 Markdown block 未以 cite 结尾但后续 cite 合法时不设置 `composition_failed` 的测试。
- [x] 2.3 更新或补充未知 cite id、无 cite 正文、最后 cite 后裸文本仍失败的测试。
- [x] 2.4 检查既有测试中依赖“段尾无 cite 必须失败”的断言，并调整为新的非阻断语义。

## 3. 验证与回归

- [x] 3.1 运行 assembly 相关单元测试，确认 cite validation 行为符合新 spec。
- [x] 3.2 使用本次复现的缓存或等价 fixture 验证 `period_006`、`period_007`、`period_008`、`period_015` 这类非段尾 cite 输出不再阻断渲染。
- [x] 3.3 确认 `validation_issues.json` 或日志仍能观察到非阻断格式问题，且真正的 composition failure 仍会阻止 artifacts 渲染。
