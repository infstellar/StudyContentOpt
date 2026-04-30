## Why

当前正文内的 fragment 引用标记只显示 `Fxxxx`，用户需要点击后才能判断它来自问答、陈述、多角度解释等哪类片段。随着 cite 弹窗已承载 FAQ companion 和 fragment provenance，正文内引用也需要提供短类别线索，帮助用户在阅读时快速识别来源类型。

## What Changes

- 为 viewer cite source 增加稳定的短类别展示字段，使后端统一决定 `问答`、`陈述`、`多角度`、`设问` 等面向用户的类别标签。
- 前端正文内 cite token 在保留原始 `cite_id` 的基础上显示短类别，例如 `[问答 F0001]` 或 `[陈述 F0002, 问答 F0003]`。
- cite 解析协议、落盘的 `content_with_cite` 语法和 LLM 输出要求继续使用 `[cite:F0001]` / `[cite:F0001,F0002]`，避免破坏历史产物与后端 provenance 链路。
- 当类别无法识别或历史数据缺少类别字段时，前端必须回退显示原始 `cite_id`，保证旧材料仍可正常阅读。

## Capabilities

### New Capabilities

- `cite-category-labels`: 定义 viewer 正文内 fragment cite 的短类别展示契约，包括后端 DTO 字段、前端 token 展示和历史数据回退。

### Modified Capabilities

- 无。

## Impact

- 后端 viewer DTO：`ViewerCitationSource` 需要新增短类别字段，并在材料详情构造时基于 fragment 的 `source_tag`、`strategy_name` 或 `content_type` 填充。
- 前端渲染：`MarkdownContent` 需要利用 `citation_sources` 查找每个 cite 的短类别，并调整 inline cite token 的显示文本和可访问标签。
- 测试：需要覆盖 API 字段、单 cite、多 cite、未知类别和旧数据回退。
- 不引入新的第三方依赖，不改变 LLM prompt 中的 cite 格式，不迁移历史 `learning_material.json`。
