# OpenAI Structured Output 流式兼容层修复说明

## 背景

项目在接入 `OpenAI-compatible` 网关 `https://newapi.stellarformation.icu/v1` 时，
`gpt-5.4 + Responses API + structured output` 链路出现了稳定异常：

- 非流式 `responses.create(...)` 返回 `status=completed`，但 `output=[]`
- `chat.completions.create(...)` 返回 `finish_reason=stop`，但 `message.content=null`
- LangChain `with_structured_output(...).invoke(...)` 因缺少 `parsed` / `refusal` 报错

典型报错如下：

```text
Structured Output response does not have a 'parsed' field nor a 'refusal' field.
```

## 根因

排查结果表明，这个网关存在“流式事件正常、最终聚合响应体异常”的兼容性问题：

- `stream=True` 时可以收到 `response.output_text.delta` / `response.output_text.done`
- 但最终 `response.completed` 里的 `output` 与 `output_text` 仍然可能为空

因此：

- 依赖最终聚合响应体的 LangChain structured parser 会失败
- 直接消费流式文本事件并本地解析 JSON 则可以成功

## 修复目标

在**不改业务调用边界**的前提下，新增一层 OpenAI 流式 structured output 兼容层：

- 业务层仍然调用 `invoke_structured_output_with_cache(...)`
- provider 层根据策略决定：
  - 继续走 `with_structured_output(...).invoke(...)`
  - 或直接走 `responses.create(stream=True)` 并本地校验 JSON

## 修复内容

### 1. 增加 structured output 策略配置

新增配置项：

```env
SCO_LLM_OPENAI_STRUCTURED_OUTPUT_STRATEGY=fallback
```

支持的取值：

- `native`
  - 永远走 `with_structured_output(...).invoke(...)`
- `streaming`
  - 直接走 `responses.create(stream=True)`，不再先失败一遍
- `fallback`
  - 先走 native，命中兼容性异常后再切到 streaming

相关文件：

- `src/study_content_opt/config.py`

### 2. provider 层增加原生 OpenAI client

新增 `build_openai_client(...)`，用于统一复用：

- `api_key`
- `base_url`
- `timeout`
- `max_retries`

相关文件：

- `src/study_content_opt/providers/llm.py`

### 3. provider/cache 层增加 OpenAI 流式 structured 兼容路径

在 `invoke_structured_output_with_cache(...)` 中新增流式兼容模式：

- 使用 `responses.create(..., stream=True)`
- 收集 `response.output_text.delta`
- 优先使用 `response.output_text.done`
- 拼出完整 JSON 文本
- 使用 `schema.model_validate_json(...)` 做本地校验

兼容层同时支持：

- 纯文本输入
- 多模态输入
  - `HumanMessage`
  - `SystemMessage`
  - `AIMessage`
  - `content=[{"type":"text"...}, {"type":"image_url"...}]`

多模态输入会被转换成 OpenAI Responses API 原生格式：

- 文本块 -> `input_text`
- 图片块 -> `input_image`

相关文件：

- `src/study_content_opt/providers/llm_cache.py`

### 4. 统一 slide_processing 直连 structured 调用

原先 `slide_processing` 中有两处直接调用：

- `build_vision_model(...).with_structured_output(SlideUnderstandingResult)`
- `build_vision_model(...).with_structured_output(SlideAlignmentResult)`

这两处没有经过统一 provider 入口，无法吃到兼容层策略。

现在已统一为：

- 线程局部仍然缓存原始 `ChatOpenAI` 视觉模型
- 真正调用时改为统一走 `invoke_structured_output_with_cache(...)`

相关文件：

- `src/study_content_opt/system_a/graphs/slide_processing/nodes.py`

### 5. 修复“毒缓存”问题

仅通过 `schema.model_validate(...)` 的结果并不一定业务合法。

例如 `period_segmentation` 可能出现：

- schema 合法
- 但字幕范围不连续
- 或未覆盖全部字幕

之前这类结果会被写入缓存，后续命中缓存后直接导致图节点失败。

现在新增了可选 `response_validator`：

- 读缓存时先跑业务级校验
- 写缓存前再跑一次业务级校验
- 校验失败则：
  - 忽略缓存
  - 删除坏缓存文件
  - 新响应也不会写入缓存

当前已接入业务级校验的链路：

- `period_segmentation`
- `chunk_segmentation`

相关文件：

- `src/study_content_opt/providers/llm_cache.py`
- `src/study_content_opt/system_a/graphs/segmentation/llm_segmentation.py`

## 当前推荐配置

对于当前网关，推荐直接使用：

```env
SCO_LLM_OPENAI_STRUCTURED_OUTPUT_STRATEGY=streaming
```

原因：

- 不会先失败一遍
- 文本 structured 与视觉 structured 都能直接走流式兼容层
- 最符合该网关“流正常、completed body 异常”的真实行为

## 验证结果

本次修复已完成以下验证：

- 最小纯文本 structured streaming smoke test 通过
- 最小多模态 structured streaming smoke test 通过
- `LangGraph + ChatOpenAI + stream_mode=\"messages\"` 可以收到 token 流
- `period_segmentation` 可以避开旧的空 `output` 问题
- 旧毒缓存命中后会被识别并忽略，不再直接复用
- `slide_understanding` 的多模态 structured 调用已能通过流式兼容层返回结构化对象

## 已知边界

- 流式兼容层解决的是“网关 completed body 异常”问题，不保证模型一定输出业务合法结果
- 例如 `period_segmentation` 仍可能生成“未覆盖全部字幕”的业务非法结果
- 这类问题现在会被业务级 validator 拦住，并且不会污染缓存

## 后续建议

建议优先继续做以下两项之一：

1. 为 `period_segmentation` / `chunk_segmentation` 增加“业务级校验失败后的自动重试”
2. 继续强化 prompt 约束，降低生成业务非法结构化结果的概率

## 相关文件

- `src/study_content_opt/config.py`
- `src/study_content_opt/providers/llm.py`
- `src/study_content_opt/providers/llm_cache.py`
- `src/study_content_opt/system_a/graphs/segmentation/llm_segmentation.py`
- `src/study_content_opt/system_a/graphs/slide_processing/nodes.py`
- `scripts/repro_responses_structured_output.py`
