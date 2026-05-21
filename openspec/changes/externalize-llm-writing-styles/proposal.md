## Why

当前 `SCO_LLM_WRITING_STYLE_PROMPT` 只能配置一段全局文风提示，实际运行中不同 provider、模型和 operation 对文风约束的敏感度不同。把这段提示硬编码成 OpenAI 专用判断可以临时避开 Gemini，但会把模型差异写进业务代码，不利于后续切换模型和调整策略。

## What Changes

- 新增基于 YAML 文件的 LLM 文风提示配置，支持按 provider、model、operation 选择不同文风提示。
- 新增配置入口，例如 `SCO_LLM_WRITING_STYLE_PROMPTS_FILE=config/llm_writing_styles.yaml`，并提供示例文件。
- 保留旧的 `SCO_LLM_WRITING_STYLE_PROMPT` 作为兼容回退；当未配置 YAML 文件或未命中匹配项时继续可用。
- 文风提示解析应基于最终模型路由结果，而不是在 prompt 模板中硬编码 provider 判断。
- Debug 记录和缓存输入应体现实际使用的文风提示或其稳定版本，避免文风变化后误用旧缓存。

## Capabilities

### New Capabilities

- `llm-writing-style-configuration`: 定义 LLM 文风提示的外部配置、匹配优先级、兼容回退和调试可观测性。

### Modified Capabilities

- 无。

## Impact

- 影响配置层：`AppSettings` 需要读取新的 YAML 文件路径，并解析文风提示配置。
- 影响 provider/prompt 组装链路：系统 A 组装阶段在构造 prompt 前需要根据 operation 和最终路由解析文风提示。
- 影响缓存与调试：LLM cache key 或 cache input payload 需要包含实际文风提示信息，调试 trace 需要记录匹配来源。
- 影响配置示例和文档：新增 `config/llm_writing_styles.example.yaml`，更新 `.env.example`。
