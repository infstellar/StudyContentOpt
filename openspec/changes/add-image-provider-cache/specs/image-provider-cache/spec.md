## ADDED Requirements

### Requirement: 图片 provider MUST cache successful image results by request identity
图片生成 provider MUST 为成功生成的图片建立缓存。缓存 identity MUST 由 cache version、resolved model、prompt、size 和 quality 构成。相同 identity 的后续请求 MUST 复用缓存图片，不得再次调用远端图片模型。

#### Scenario: 相同图片请求命中 provider cache
- **WHEN** 两次图片生成请求具有相同 prompt、resolved model、size 和 quality
- **THEN** 第二次请求 MUST 从 provider cache 读取图片
- **AND** 第二次请求 MUST NOT 调用远端图片生成接口

#### Scenario: 不同 prompt 不命中 provider cache
- **WHEN** 两次图片生成请求的 prompt 不同
- **THEN** 系统 MUST 将它们视为不同 cache identity
- **AND** 后一次请求 MUST NOT 复用前一次请求的缓存图片

#### Scenario: 不同模型不命中 provider cache
- **WHEN** 两次图片生成请求的模型名不同
- **THEN** 系统 MUST 将它们视为不同 cache identity
- **AND** 后一次请求 MUST NOT 复用前一次请求的缓存图片

#### Scenario: 不同尺寸不命中 provider cache
- **WHEN** 两次图片生成请求的 size 不同
- **THEN** 系统 MUST 将它们视为不同 cache identity
- **AND** 后一次请求 MUST NOT 复用前一次请求的缓存图片

#### Scenario: 不同质量不命中 provider cache
- **WHEN** 两次图片生成请求的 quality 不同
- **THEN** 系统 MUST 将它们视为不同 cache identity
- **AND** 后一次请求 MUST NOT 复用前一次请求的缓存图片

#### Scenario: Base URL does not affect provider cache identity
- **WHEN** 两次图片生成请求具有相同 prompt、resolved model、size 和 quality，但 OpenAI-compatible base URL 不同
- **THEN** 系统 MUST 将它们视为同一 provider cache identity
- **AND** 后一次请求 MAY 复用前一次请求的缓存图片

### Requirement: Provider cache MUST remain separate from business artifact paths
图片 provider cache MUST 只作为远端生成结果的复用层，不得替代调用方业务 artifact。缓存命中或未命中时，provider 都 MUST 将图片写入调用方指定的 `output_dir/output_stem`，并使用当前调用方提供的 URL builder 返回可访问 URL。

#### Scenario: Cache hit still writes requested artifact path
- **WHEN** 图片请求命中 provider cache
- **THEN** provider MUST 将缓存图片复制或写入本次调用指定的 artifact path
- **AND** 返回的 image URL MUST 基于本次调用方传入的 `asset_url_builder`

#### Scenario: Business output path is not part of cache identity
- **WHEN** 两次图片生成请求的 prompt、resolved model、size 和 quality 一致，但 `output_dir` 或 `output_stem` 不同
- **THEN** provider cache MUST treat them as the same image generation identity
- **AND** 两次调用 MUST 分别写出各自的业务 artifact path

### Requirement: Provider cache MUST only persist successful image bytes
图片 provider cache MUST 只保存成功解码并可写入的图片字节。配置错误、远端错误、空响应、base64 解码失败或不支持的 payload MUST NOT 写入 provider cache。

#### Scenario: Upstream failure is not cached
- **WHEN** 远端图片生成接口返回错误
- **THEN** provider MUST return the existing stable image generation error
- **AND** provider MUST NOT create a successful cache entry for that request

#### Scenario: Unsupported payload is not cached
- **WHEN** 远端图片生成响应缺少可解码图片字节
- **THEN** provider MUST return a stable model error
- **AND** provider MUST NOT create a cache entry for that request

### Requirement: Provider cache MUST tolerate missing or corrupted cache files
图片 provider MUST 在缓存文件缺失、metadata 不匹配或图片文件不可读取时，将该条缓存视为 miss，而不是让业务绘图失败。

#### Scenario: Corrupted cache entry falls back to generation
- **WHEN** cache metadata 存在但对应图片文件不存在或不可读取
- **THEN** provider MUST ignore that cache entry
- **AND** provider MAY call the remote image generation endpoint to rebuild the cache

### Requirement: Provider cache hit state MUST be observable
图片 provider MUST 让调用方或日志能够区分本次图片结果来自 provider cache 还是远端生成。

#### Scenario: Cache hit is reported
- **WHEN** 图片请求命中 provider cache
- **THEN** provider result or logs MUST indicate cache hit

#### Scenario: Cache miss is reported
- **WHEN** 图片请求未命中 provider cache and remote generation succeeds
- **THEN** provider result or logs MUST indicate cache miss or generated state
