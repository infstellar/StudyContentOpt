## 背景

`within_period_composition` 在 Gemini 原生 provider 上偶发 `OutputParserException`。
从复现脚本抓到的真实样本看，Gemini 返回内容通常不是“语义错误”，而是“包装不稳定”：

- 有时 `AIMessage.content` 是 `thinking + text` 多段结构
- 有时直接返回纯字符串
- 文本部分经常带 ```json fenced block
- 去掉 fence 后，顶层可能是数组 `[...]`
- 也可能是单个 section 对象 `{content, content_type}`

这类问题更像 provider 层兼容差异，而不是业务 prompt 或业务 schema 本身失真。

## 设计目标

本次修复只做**轻量级本地 JSON 修复**，不改业务 prompt，不改业务 schema，不引入新的“自由文本转结构化”大模型二次调用。

目标是：

- 尽量直接利用 Gemini 已经返回的 JSON 内容
- 只修“包装层”问题，不修正文语义
- 修复逻辑坐落在 provider 层，业务层无感知

## 修复策略

位置：

- [llm_cache.py](/home/infstellar/vscode/StudyContentOpt/src/study_content_opt/providers/llm_cache.py)

触发条件：

- 当前路由 provider 为 `google_genai`
- 当前异常为 `OutputParserException`

处理流程：

1. 优先读取异常对象里的 `llm_output`
2. 如果 `llm_output` 是 `AIMessage.content` 多段结构，只提取 `type == "text"` 的部分
3. 去掉可选的 ```json fenced block
4. 尝试 `json.loads(...)`
5. 如果目标 schema 只有一个列表字段：
   - 顶层数组时自动包装成 `{field_name: [...]}`
   - 顶层单对象时自动包装成 `{field_name: [obj]}`
6. 再用目标 schema 做一次本地 `model_validate(...)`
7. 若异常里没有可恢复负载，再补一次原始 `raw_model.invoke(...)`，走同样的轻修复流程

## 为什么先做轻修复

这是一个有意保守的选择。

原因：

- 真实样本里，去 fence 后的内容都已经是合法 JSON
- 主要问题是“外层包装不稳定”，不是“正文内容被 Gemini 写坏”
- 先修包装层，收益高、风险低、可测试
- 如果一上来做重度 regex 修补或自由文本抽取，容易把 provider 问题和业务内容问题混在一起

## 当前边界

这版轻修复本身**不会**处理下面这些情况：

- 自由文本里夹杂大量非 JSON 解释性文字
- JSON 本体缺逗号、缺引号、字段截断等真正损坏
- 模型返回的内容语义上不满足业务 schema
- 需要从长篇 Markdown 中“猜测”多个 section 的精细结构

换句话说，这版修复只负责：

- `thinking/text` 抽取
- fence 去除
- 顶层 list/object 包装归一化

补充说明：

- 对 `within_period_composition`，后续新增了一条更保守的二次兜底：
  如果 Gemini 两次 structured 尝试都失败，且第二次返回的是 Markdown 正文，
  则只把整篇 Markdown 保守地降级成单个 section，而不会尝试猜测多个 section 边界。

相关 PRD：

- [gemini_markdown_single_section_fallback_prd.md](/home/infstellar/vscode/StudyContentOpt/docs/gemini_markdown_single_section_fallback_prd.md)

## 测试覆盖

新增了两类 provider 层测试：

- 从异常中的 `AIMessage.content` 直接恢复
- 在 `llm_output` 缺失时，从原始 `invoke()` 返回恢复

测试文件：

- [test_llm_cache.py](/home/infstellar/vscode/StudyContentOpt/tests/test_llm_cache.py)

## 相关复现样本

复现脚本：

- [repro_gemini_within_period_raw_response.py](/home/infstellar/vscode/StudyContentOpt/scripts/repro_gemini_within_period_raw_response.py)

样本目录：

- [debug_repros](/home/infstellar/vscode/StudyContentOpt/artifacts/debug_repros)

这些样本用于确认 Gemini 在不同 period 上的返回壳层差异，为后续是否需要更强修复提供依据。
