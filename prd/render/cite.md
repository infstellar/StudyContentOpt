# 融合内容 Cite 约定

## 1. 目标

在 assembly 的融合阶段，最终 section 往往会综合多个原始输入片段。

如果只保留单个 `source_tag` 或在 `fused=true` 时直接清空来源字段，会导致最终内容失去可追溯性。因此需要引入一套可由 LLM 生成、可由程序校验、可由前端渲染的 cite 约定，用于保留融合文本与原始输入之间的对应关系。

本约定的目标是：

- 保留融合文本的来源信息
- 允许一个融合片段对应多个来源
- 让前端只做渲染，不做来源推理
- 为后续字幕、PPT 等不同来源类型预留统一扩展方式

## 2. 基本原则

- cite 由程序预先分配稳定 id，LLM 只能引用，不能自行发明来源对象
- cite 既服务于融合阶段的 provenance，也服务于后续前端渲染与交互定位
- 一个 section 内可以有多个 cite 片段
- 一个 cite 片段可以对应多个来源
- 每个自然段至少以一个 cite 结尾

## 3. Cite ID 约定

为不同来源类型使用不同前缀，避免后续扩展时发生混淆。

- `Fxx`：fragment 级来源
- `Sxx`：subtitle 级来源
- `Pxx`：PPT / slide 级来源

示例：

- `F12`
- `S08`
- `P03`

## 4. 语法约定

MVP 采用行文内尾标记语法：

```md
[cite:F12]
[cite:F12,F15]
[cite:F12,S08,P03]
```

要求：

- cite 放在一段融合文本的末尾
- cite 中的 id 使用英文逗号分隔
- 同一个 cite 中允许混合多种来源类型
- 不使用嵌套 cite
- 不使用开始/结束成对标签

## 5. 语义约定

citation 采用“尾标记、区间归属”语义。

具体规则：

- 当前 cite 标记与上一个 cite 标记之间的文本，归属于当前 cite
- 如果是 section 中的第一个 cite，则其覆盖范围从 section 起始处开始
- 如果一个 cite 中包含多个 id，则表示这段文本融合自多个来源
- 最后一个 cite 之后原则上不应再有未标注正文

示例：

```md
工程图不是私人笔记，而是面向设计、制造、检验等角色共享的技术语言，因此必须标准化。[cite:F12]

如果没有统一规则，不同人会对单位、投影方式和尺寸含义产生不同理解，从而直接影响制造和协作。[cite:F12,F15]

所以标准的价值不在形式整齐，而在于减少歧义、保证工程沟通的一致性。[cite:F15]
```

在这个例子里，section 会被解析为 3 个连续的引用区间。

## 6. LLM 输出要求

融合阶段的 LLM 输出需要遵守以下规则：

- 每个自然段至少以一个 cite 结尾
- cite 必须引用输入中已给出的合法 id
- 一个自然段可以引用多个来源
- 不允许输出未定义的 cite id
- 不允许省略最后一段的 cite
- 不要求 LLM 直接生成聚合来源字段，如 `source_tags`

LLM 的职责是：

- 生成最终融合文本
- 在合适的位置放置 cite 标记

程序的职责是：

- 分配 cite id
- 校验 cite 合法性
- 从 cite 反推出 section 级聚合 provenance

## 7. 解析后标准形态

后端不应只把原始 Markdown 里的 cite 原样扔给前端，还应解析成结构化结果。

建议的解析结果至少包含：

- `content_without_cite`
- `citation_spans`

其中每个 `citation_span` 表示一个连续区间，包含：

- `start`
- `end`
- `cite_ids`

这样前端可以直接：

- 渲染 cite 标记
- hover / click 查看来源
- 高亮某段文本对应的 fragment / subtitle / PPT

## 8. Section 级聚合来源

除了文本内 cite，还应保留 section 级聚合来源信息，方便调试、筛选和统计。

建议从 `citation_spans` 反推出：

- `source_fragment_ids`
- `source_subtitle_ids`
- `source_slide_ids`
- `source_tags`
- `source_strategies`

这里的聚合结果应由程序根据 cite 解析结果确定性生成，而不是由 LLM 自由填写。

## 9. 非法情况处理

以下情况应视为校验失败或至少记录 validation issue：

- 自然段末尾没有 cite
- cite 中出现未定义 id
- 最后一个 cite 后仍有未归属正文
- cite 语法不合法
- 同一个 cite 片段为空文本

MVP 阶段建议先严格记录 issue，不静默吞掉来源错误。

## 10. 前后端边界

后端负责：

- 为输入来源分配稳定 cite id
- 校验并解析融合结果中的 cite
- 产出结构化 citation spans 和 section 级聚合来源

前端负责：

- 按后端给出的解析结果渲染 cite
- 展示 cite 对应的来源信息
- 不自行推断 provenance

## 11. 当前决策

当前已确认的决策如下：

- 使用带类型前缀的 cite id，如 `F12`
- 后续会扩展到 `Sxx`、`Pxx`
- cite 使用尾标记区间语义
- 每个自然段至少以一个 cite 结尾
- 一个 cite 片段允许多个来源
- provenance 应尽量由程序确定性保留，而不是在融合后被清空
