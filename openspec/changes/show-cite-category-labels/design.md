## Context

当前正文引用链路分为两层：`content_with_cite` 使用 `[cite:F0001]` / `[cite:F0001,F0002]` 表达 section 到 fragment 的关系，viewer API 再通过 `citation_sources` 提供每个 fragment 的策略、内容类型、FAQ companion 和 provenance 明细。这个结构已经稳定，但前端 inline cite token 只显示裸 `cite_id`，用户无法在正文中直接判断引用属于问答、陈述、多角度解释还是设问类片段。

本次设计的关键约束是：增强阅读识别度，同时保持 cite 解析协议、LLM 输出格式和历史 `learning_material.json` 兼容。

## Goals / Non-Goals

**Goals:**

- 在 viewer cite source DTO 中提供面向展示的短类别标签。
- 让正文 inline cite token 同时展示短类别和原始 `cite_id`。
- 保持 `[cite:...]` 内部协议、composition 校验和落盘内容不变。
- 为缺失类别、未知策略和历史数据提供稳定回退。

**Non-Goals:**

- 不把 cite 标记改成 `[cite:问答:F0001]`、`[cite:FAQ-F0001]` 或其他新语法。
- 不要求 LLM-B 在正文中输出类别前缀。
- 不迁移历史材料文件。
- 不改变 pinned cite 证据面板的来源详情结构，只补充用于 inline 展示的标签字段。

## Decisions

### 决策 1：短类别由后端 DTO 提供，前端不直接推断业务类别

选择：

- 在 `ViewerCitationSource` 增加短类别字段，例如 `category_label`。
- 后端在构造 viewer section 时基于 fragment 的 `source_tag`、`strategy_name` 和必要时的 `content_type` 生成该字段。
- 前端只读取该字段并决定 token 文案；缺失时显示原始 `cite_id`。

原因：

- 类别映射属于业务语义，放在后端可以避免多个前端入口重复维护映射表。
- `strategy_name` / `source_tag` 是后端模型内部字段，不应让前端承担它们的长期语义兼容。
- 后续新增策略时，只需在后端补映射或回退规则。

备选方案：

- 前端根据 `strategy_name` 自行映射短标签：实现快，但业务语义分散，新增策略时容易漏改。
- 直接使用 `content_type`：可读性高但常常过长，不适合正文内 token。

### 决策 2：正文 token 显示“短类别 + cite_id”，而不是替换 cite_id

选择：

- 单个 cite 展示为 `[问答 F0001]`。
- 多个 cite 展示为 `[陈述 F0001, 问答 F0002]`。
- 当某个 cite 找不到短类别时，该 cite 单独回退为 `F000x`。

原因：

- `cite_id` 仍然是用户与弹窗、调试数据和 provenance 对齐的稳定锚点。
- 短类别只解决识别问题，不应替代唯一标识。
- 多 cite 场景按 token 分别展示类别，比在整组前放一个类别更准确。

备选方案：

- 只显示类别不显示 `cite_id`：阅读更简短，但会损失定位和调试价值。
- 显示完整 `content_type`：信息更多，但正文噪声明显，多个 cite 时尤其拥挤。

### 决策 3：内部 cite 协议保持不变

选择：

- `content_with_cite` 继续存储 `[cite:F0001]` / `[cite:F0001,F0002]`。
- composition prompt、后端 `_CITE_PATTERN`、`citation_spans` 和 `source_fragment_ids` 聚合逻辑不因展示标签改变。
- 前端在 Markdown 渲染阶段把占位符替换为带类别的按钮 HTML。

原因：

- 当前协议已被 LLM prompt、后端校验、历史产物和前端渲染共同依赖。
- 展示增强不需要改变数据主键语义。
- 保持协议不变能避免对历史数据、缓存产物和测试基线造成大面积扰动。

备选方案：

- 扩展 cite 语法包含类别：会让 LLM 输出更复杂，也要求后端解析和历史兼容逻辑同步升级。

### 决策 4：短类别映射采用稳定白名单和保守回退

选择：

- 第一版建议映射：
  - `faq` -> `问答`
  - `statement` -> `陈述`
  - `multi_perspective` -> `多角度`
  - `rhetorical_question` -> `设问`
  - `overview` -> `概览`
  - `raw_material_restatement` -> `原文`
- 若 `source_tag` 与 `strategy_name` 同时存在，优先使用更贴近策略归属的稳定字段；无法识别时返回 `None` 或空值，让前端回退。

原因：

- 白名单能避免把任意内部字符串直接暴露给用户。
- 回退为空比硬猜类别更安全，尤其适合历史数据和未来临时策略。

备选方案：

- 对未知策略直接显示 `content_type`：可读性可能更好，但容易出现过长 token，且 `content_type` 是内容形态，不一定等于类别。

## Risks / Trade-offs

- [风险：短标签过多导致正文视觉噪声增加] → 使用 2-3 个汉字的短标签，保留现有 sup inline cite 样式，避免使用完整 `content_type`。
- [风险：未知策略没有类别] → 前端对单个 cite 独立回退为裸 `cite_id`，不影响同组其他 cite 的类别展示。
- [风险：后端字段新增影响旧前端或旧数据] → 新字段为可选展示字段；旧前端忽略该字段，旧数据缺失该字段时新前端回退。
- [风险：类别映射和策略注册表不一致] → 测试覆盖当前已知策略，并在实现任务中要求新增映射函数的单元测试。

## Migration Plan

- 不迁移历史 `learning_material.json`。
- 部署后，新后端为 viewer API 动态补充短类别字段；历史材料通过同一构造逻辑获得可展示类别。
- 若需要回滚，前端可继续显示裸 `cite_id`，后端新增字段不会破坏旧客户端。
