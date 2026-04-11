## 背景

`within_period_composition` 在 Gemini 原生 provider 上除了会出现“包装层 JSON 不稳定”之外，还会出现另一类失败：

- `with_structured_output()` 调用失败
- `llm_output` 里并不是 JSON，而是一篇已经基本可用的 Markdown 正文
- 这篇正文通常已经包含 `###` 标题、段落和 `[cite:...]` 标记

这类返回在业务上并不等于“内容不可用”，更像是 Gemini 丢掉了最外层的 `sections` JSON 壳。

## 问题定义

当前 provider 层已经支持轻量 JSON 修复，但它只修：

- `thinking + text` 多段内容
- fenced JSON
- 顶层数组
- 顶层单对象

它不会从长篇 Markdown 中猜测结构化对象。因此当 Gemini 第二次仍返回 Markdown 正文时，当前链路会继续判定主路由失败，并落到后续 fallback route。

## 产品目标

- 在不改业务 prompt、不改业务 schema 的前提下，保住 Gemini 已经生成好的 Markdown 正文。
- 修复逻辑继续放在 provider 层，业务层无感知。
- 第一版只做最保守的降级：
  - 只在 `within_period_composition` 生效
  - 只在 Gemini provider 生效
  - 只在两次 structured 尝试都失败后生效
  - 只在第二次失败返回的是 Markdown 正文时生效
  - 只降级成 `1` 个 section

## 非目标

- 不做通用的“自由文本转任意 schema”能力。
- 不尝试从 Markdown 中拆分多个 section。
- 不猜测 `content_type`、`source_strategy`、`source_tag` 等元字段。
- 不处理第二次失败仍然是服务端异常且没有可用正文的情况。

## 触发条件

- 当前 route 的 `provider == google_genai`
- `operation_name == within_period_composition`
- 目标 schema 为“单个 `sections` 列表字段”的结构
- 第一次 structured 调用失败，且现有本地 JSON 修复未命中
- 第二次 structured 调用再次失败
- 第二次失败的 `llm_output` 可提取为字符串，并满足 Markdown 正文特征

## 处理流程

1. 第一次 structured 调用失败。
2. 先走现有轻量 JSON 修复。
3. 若未修复成功，则构造一个新的 Gemini model 实例，再做第二次 structured 调用。
4. 如果第二次 structured 调用成功，直接返回该结果。
5. 如果第二次 structured 调用失败：
   - 先再走一次现有轻量 JSON 修复
   - 若仍失败，再检查第二次 `llm_output` 是否像 Markdown 正文
6. 若第二次 `llm_output` 是 Markdown：
   - 原样保留 Markdown 文本
   - 构造 `{"sections": [{"content": markdown_text}]}` 并做本地 schema 校验
   - `content_type` 不强猜，保持默认 `None`
7. 若 Markdown 降级也失败，则继续走后续 route fallback

## Markdown 判定原则

为避免误把脏文本当成可用正文，判定应尽量保守：

- 先确认它不是可解析 JSON
- 再确认它是非空字符串
- 至少命中一类 Markdown 特征：
  - `#` / `##` / `###` 标题
  - 列表
  - 引用块
  - fenced code block
  - `[cite:...]` 标记
  - 明显的段落分隔空行

## 为什么第一版只降级成 1 个 section

- 这样最接近“保留原文”，不会对 section 边界做过度猜测。
- 当前业务后处理真正强依赖的是 `content` 和其中的 cite 标记，而不是 LLM 返回的 section 数量本身。
- 如果直接按 `###` 自动拆多个 section，会开始猜模型原本的外层结构，风险更高。

## 验收清单

- [ ] Gemini 在第一次 structured 失败后，会进行第二次受控 structured 尝试。
- [ ] 第二次 structured 成功时，不进入 OpenAI fallback。
- [ ] 第二次 structured 失败且 `llm_output` 为 Markdown 时，能降级成单 section 结果。
- [ ] 降级后的 section `content` 与原始 Markdown 正文保持一致。
- [ ] 降级后的 `content_type` 不做强猜，保持空值。
- [ ] 降级成功后，结果仍会写入当前 route 对应的缓存。
- [ ] 相同输入再次调用时，应直接命中缓存，不再重复触发两次 Gemini structured 尝试。
- [ ] 现有轻量 JSON 修复路径行为保持不变。

## 风险与观察点

- 这不是严格意义上的无损 JSON 恢复，而是“对当前业务核心内容尽量无损”。
- 若 Gemini 返回的是普通脏文本而不是 Markdown，本方案不会兜底。
- 若未来需要更细粒度 section 边界，可在此方案稳定后，再讨论是否引入按标题切分的第二版降级。
