## Why

当前 LLM 缓存键把 provider、model、credential_source、base_url 等调用路由信息全部纳入定位条件，能够避免误复用，但也导致相同业务请求在相近模型之间无法共享缓存。随着模型版本频繁切换，系统需要一种更灵活的缓存命中机制：先按请求定位候选，再基于缓存元数据执行精确或宽松的命中策略。

## What Changes

- 将 LLM 缓存定位从“完整调用身份直接决定单个缓存文件”调整为“请求 bucket 定位 + bucket 内候选条目选择”。
- 新的 request bucket 定位键使用 `cache_version`、`operation_name`、`schema_hash`、`request` 四类信息。
- 将 `provider`、`model`、`model_role`、`credential_source`、`base_url` 等信息保留为缓存条目元数据，用于命中后的策略判断。
- 支持同一个 request bucket 下保存多条候选缓存结果，避免不同模型或路由写入互相覆盖。
- 为后续“类似模型共享命中”保留策略扩展点，第一版通过 env / `.env` 配置显式声明模型等价组与允许使用等价组的 operation。
- 缓存文件只记录候选条目的事实元数据与响应，不保存“是否允许复用”的运行策略。
- 保留 schema 校验与业务级 `response_validator` 校验，避免宽松命中复用结构错误或语义无效的缓存。

## Capabilities

### New Capabilities

- `llm-cache-request-buckets`: 定义 LLM 缓存按请求 bucket 定位、候选条目存储、元数据校验与策略化命中的行为。

### Modified Capabilities

- 无。

## Impact

- 影响 provider 层 LLM 缓存实现，主要涉及 `src/study_content_opt/providers/llm_cache.py`。
- 影响缓存文件 JSON 结构与读取逻辑；第一版不兼容旧完整身份 key 缓存，旧缓存会自然失效。
- 影响运行配置，新增用于声明模型等价组和 operation 兼容命中范围的 env 配置项。
- 影响缓存相关单测，特别是模型覆盖、fallback 路由、坏缓存校验、debug trace 与缓存命中行为。
- 不引入新的外部依赖，不改变业务调用方的主要入口签名。
