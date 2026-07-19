## Why

多图视觉结构化调用在图片数量较多或请求体较大时容易触发上游 500、超时或网关错误；例如 `strategy_execution_vision_statement` 一次发送 35 张 PPT 图片、约 30MB 请求体后失败。系统需要在 provider 层提供通用的图片拼图与压缩 fallback，降低请求体和图片 part 数量，而不要求每个业务策略单独处理。

## What Changes

- 在 provider 层为结构化视觉请求新增图片拼图压缩机制。
- 当请求 payload 预估超过 25MB 时，首次真实调用前直接将内联图片按 4 张一组拼成压缩图片后再发送。
- 当图片数量超过 10 张、原始请求失败且失败属于可恢复上游错误时，自动使用拼图压缩后的请求重试一次。
- 拼图压缩仅处理请求中的内联 base64 图片，不下载或改写远程图片 URL。
- 拼图图片应使用稳定的 tile 编号标注原始图片顺序，并在文本输入中注入简短说明，帮助模型理解拼图中的 `image_001` 等标签。
- 调试 trace、日志和缓存身份必须区分原始请求与拼图压缩请求，避免压缩结果污染原始请求缓存。
- 不改变业务策略层的 `slide_id`、PPT 摘要和 provenance prompt 逻辑；图片到 PPT 页的语义对应继续由上层 prompt 中的 PPT 摘要与可引用 PPT 列表承担。

## Capabilities

### New Capabilities

- `provider-image-collage-fallback`: 定义 provider 层对多图结构化视觉请求执行拼图压缩、失败重试、缓存隔离和调试观测的行为。

### Modified Capabilities

- 无。

## Impact

- 主要影响 `src/study_content_opt/providers/llm_cache.py` 中的结构化调用、请求归一化、缓存身份和 trace 记录流程。
- 可能新增 provider 层图片处理辅助模块或函数，依赖现有 Python 图像处理能力；若项目未显式声明 Pillow，需要在依赖配置中补充或确认已有依赖。
- 影响 LLM 缓存相关单测，需要覆盖直接压缩、失败后重试、不可处理图片、缓存隔离和 trace 字段。
- 影响多图视觉调用的请求体形态，但不改变业务调用方 API、不改变模型路由配置、不改变最终结构化 schema。
