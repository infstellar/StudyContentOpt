## Why

当前 provider 层虽然已经有结构化调用缓存、路由 fallback 和部分兼容修复能力，但落盘内容主要是归一化后的请求签名与最终结构化结果，缺少“原始 `invoke_input`、原始 provider 返回值、失败异常负载”这类排障时最关键的一手材料。一旦出现结构化解析失败、OpenAI 流式兼容回退、Gemini 本地修复或多路由切换问题，开发者很难快速还原当时到底发了什么、上游到底回了什么。

## What Changes

- 在 provider 层为真实 LLM/VLM 调用增加可控的原始调试记录能力，把原始请求、原始返回值或失败负载落盘到独立调试目录。
- 记录内容覆盖主结构化调用、OpenAI streaming structured fallback、Gemini 原始 `invoke()` 修复路径，以及主路由失败后切换 fallback 路由的多次尝试。
- 每条调试记录都附带操作名、provider、模型、路由序号、缓存键、时间戳、是否命中 fallback、最终处理结果等元数据，便于后续 grep 和离线比对。
- 通过新增配置项控制是否启用调试记录、落盘目录和必要的体积保护策略，避免默认行为引入过多磁盘开销或泄露无关配置。
- 为上述记录能力补充测试，覆盖成功调用、失败调用、修复路径和多路由场景下的调试产物完整性。

## Capabilities

### New Capabilities
- `llm-call-debug-recording`: 为 provider 层的真实 LLM/VLM 调用记录原始请求、原始返回值/异常负载和调用元数据，供排障与复现使用。

### Modified Capabilities
- 无

## Impact

- 受影响代码：
  - `src/study_content_opt/config.py`
  - `src/study_content_opt/providers/llm_cache.py`
  - `src/study_content_opt/providers/llm.py`
  - `tests/test_llm_cache.py`
- 受影响数据：
  - `.cache` 下新增独立的 LLM 调试记录目录与 JSON 调试文件
- 受影响系统：
  - 所有通过 `invoke_structured_output_with_cache()` 发起的真实文本/多模态结构化调用
