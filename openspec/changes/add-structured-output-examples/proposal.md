## Why

当前多个结构化 LLM 调用在 Gemini 路由下出现过“内容正确但 JSON 外壳缺失”或“返回 JSON 但字段名偏离 schema”的解析失败。仅依赖 `with_structured_output()` 不足以稳定约束模型输出，因此需要在所有结构化 prompt 中统一加入最小格式示例，给模型明确的字段形状锚点。

## What Changes

- 为所有使用结构化输出 schema 的 LLM/VLM prompt 建立统一的最小 JSON 示例要求。
- 新增共享的结构化输出示例渲染方式，统一包含“示例只用于说明格式，不得复用示例主题、内容、id 或答案”的免责声明。
- 覆盖 System A 的 segmentation、slide_processing、assembly 各结构化 prompt，以及 System B 中使用结构化分析或画像输出的 prompt。
- 对每个 schema 示例保持最小合法形态，只展示字段外壳与关键嵌套结构，避免 prompt 膨胀和示例内容污染。
- 为高风险结构化 prompt 增加回归测试，验证 prompt 明确包含目标顶层字段、关键字段名和禁止裸文本/禁止复用示例内容的约束。
- 不改变结构化 schema 的业务语义，不引入新的 LLM provider，也不把本地 JSON 修复或 fallback 路由纳入本次变更。

## Capabilities

### New Capabilities

- `structured-output-examples`: 定义结构化 LLM/VLM prompt 必须携带最小 JSON 示例、统一免责声明、覆盖范围和测试约束。

### Modified Capabilities

无。

## Impact

- 影响 prompt 构造模块：
  - `src/study_content_opt/system_a/graphs/segmentation/prompts.py`
  - `src/study_content_opt/system_a/graphs/slide_processing/prompts.py`
  - `src/study_content_opt/system_a/graphs/assembly/prompts.py`
  - `src/study_content_opt/system_b/prompts.py`
- 可能新增共享 prompt helper 或示例定义模块，用于集中维护结构化输出示例。
- 影响对应测试：
  - assembly prompt 测试
  - segmentation prompt 测试
  - slide processing prompt 测试
  - system_b prompt 或服务测试
- 不改变外部 API、产物 JSON schema 或前端展示契约。
