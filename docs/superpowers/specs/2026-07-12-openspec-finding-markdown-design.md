# OpenSpec Finding Markdown 设计

## 目标

让 OpenSpec 审阅 finding 能把复杂问题讲清楚，而不是被固定的 `impact` / `recommendation` 字段压缩成两段缺少因果链的摘要。

## 方案

finding 保留结构化元数据、证据和状态；正文使用两个自由 Markdown 字符串：

- `problem`：问题正文，由 Agent 根据问题复杂度自由组织。
- `recommendation`：建议正文，由 Agent 根据决策需要自由组织。

正文可以使用段落、标题、列表、表格、引用和代码。skill 不规定内部标题、篇幅或固定检查清单，只规定读者完成标准：读取 `.codex/skills/reducing-reader-friction/write_style.md` 后，以完全不了解本轮调查背景的读者为对象，确保读者能一次理解问题、判断依据、影响和需要采取的行动。

## 报告契约

- schema 从 v1 升级到 v2。
- 删除 `impact`，改为必填非空字符串 `problem`。
- `recommendation` 保持必填非空 Markdown 字符串，但不再限制为一句建议。
- 不保留 v1 渲染兼容；旧报告由迁移脚本或一次性迁移转换为 v2。

## 渲染安全

Markdown 报告保留正文结构。HTML 报告使用现有环境中的 Markdown 解析器渲染，并关闭原始 HTML、远程图片和不必要的外部资源能力；证据路径和引用仍由报告渲染器单独转义。渲染器必须拒绝 schema v1，避免同一会话存在两套 finding 事实来源。

## 验证

测试覆盖：多段落、标题、列表、表格、代码块、空正文拒绝、schema v1 拒绝，以及 HTML 注入和远程图片不被执行。现有本地审阅报告迁移到 v2 后重新渲染，确认内容和审计字段仍可读。

## 自检结论

- 方案没有把自由正文重新拆成固定子字段。
- 问题正文、建议正文和证据仍然分离，保留审计能力。
- Markdown 只影响表达方式，不改变严重度、状态、决策和 verdict 推导。
- 旧报告迁移是一次性动作，不是渲染器长期兼容责任。
