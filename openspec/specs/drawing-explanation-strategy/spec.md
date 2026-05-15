# drawing-explanation-strategy Specification

## Purpose
定义绘图解释主动策略在 system_b、图像生成 provider、缓存、持久化和 viewer 展示中的行为契约，确保用户围绕阅读锚点显式生成一张服务学习理解的解释图。

## Requirements
### Requirement: Drawing explanation strategy MUST generate one explanatory image for a reading anchor
The system MUST provide a `drawing_explanation` on-demand strategy in system_b that generates one explanatory image for the requested reading anchor. The strategy MUST use the current material context, anchor context, optional selected text, and optional user drawing instructions to build the image generation prompt.

#### Scenario: Drawing explanation for a section
- **WHEN** the user invokes `drawing_explanation` for a section anchor
- **THEN** the backend builds context from that section and its surrounding period
- **AND** the strategy returns one image result intended to explain the anchored learning content

#### Scenario: Drawing explanation with selected text
- **WHEN** the user invokes `drawing_explanation` with selected text
- **THEN** the selected text is included as a priority focus inside the generation context
- **AND** the image prompt still remains grounded in the material anchor

#### Scenario: Drawing explanation with drawing instructions
- **WHEN** the user includes optional drawing instructions such as "画流程图" or "解释公式结构"
- **THEN** system_b includes those instructions as rendering preferences
- **AND** the system still prevents the request from leaving the anchored learning context

### Requirement: Drawing explanation MUST use gpt-image-2 with existing OpenAI-compatible credentials
The `drawing_explanation` strategy MUST call the image generation model `gpt-image-2`. The API URL and key MUST be resolved from the same OpenAI-compatible base URL and API key used by the existing primary model environment configuration.

#### Scenario: Image generation route is resolved
- **WHEN** `drawing_explanation` calls the image provider
- **THEN** the model name is `gpt-image-2`
- **AND** the client uses the configured OpenAI-compatible primary base URL and API key

#### Scenario: Image generation credentials are missing
- **WHEN** `drawing_explanation` is invoked but the required OpenAI-compatible API key is missing
- **THEN** the backend returns a stable configuration error
- **AND** no image generation request is sent upstream

#### Scenario: Upstream does not support image generation
- **WHEN** the configured OpenAI-compatible upstream rejects the image generation endpoint or model
- **THEN** the backend maps the failure to a stable image generation error
- **AND** the frontend can show that the drawing explanation is temporarily unavailable

### Requirement: Drawing explanation results MUST be persisted beside material artifacts
Drawing explanation image files MUST be persisted under the same artifacts directory as the current material. The persisted file path MUST allow the viewer to retrieve the image and MUST keep the result colocated with the material version that produced it.

#### Scenario: Drawing explanation image is stored beside material
- **WHEN** drawing explanation image generation succeeds for a material
- **THEN** the backend stores the generated image under that material's artifacts directory or a dedicated child directory within it
- **AND** the stored image is associated with the material fingerprint or equivalent version marker

#### Scenario: Material artifacts move with drawing explanations
- **WHEN** the material artifacts directory is copied or archived
- **THEN** drawing explanation image files stored for that material move with the material artifacts
- **AND** cache-only storage is not the sole copy of the generated image

### Requirement: Drawing explanation MUST reuse cached results for identical requests
The system MUST use `material_fingerprint`, anchor, selected text, and drawing instructions to derive a stable cache key for drawing explanation requests. When the cache key matches an existing successful result, the backend MUST return the persisted image and metadata without calling `gpt-image-2` again.

#### Scenario: Identical drawing explanation request hits cache
- **WHEN** the same material version, anchor, selected text, and drawing instructions are requested again
- **THEN** the backend returns the existing drawing explanation result
- **AND** no new `gpt-image-2` request is made
- **AND** the response indicates that the result came from cache

#### Scenario: Different drawing instructions miss cache
- **WHEN** the material version and anchor are the same but drawing instructions differ
- **THEN** the backend treats the request as a distinct drawing explanation request
- **AND** the system may generate and persist a separate image result

### Requirement: Drawing explanation results MUST be typed viewer payloads
The drawing explanation result MUST be returned as a typed payload that the viewer can render without parsing Markdown. The payload MUST include an image URL or equivalent retrievable image reference, persisted artifact path or identifier, title, prompt summary, anchor metadata, and generation metadata.

#### Scenario: Drawing explanation returns an image payload
- **WHEN** image generation succeeds
- **THEN** the response result kind is `drawing_explanation`
- **AND** the payload includes a renderable image reference
- **AND** the payload includes a title or short label for the generated explanation

#### Scenario: Drawing explanation image is returned from base64
- **WHEN** the upstream returns image bytes or base64 data
- **THEN** the backend stores the image beside the current material artifacts in a location that the viewer can retrieve
- **AND** the API response returns the resulting image URL or stable image reference

#### Scenario: Drawing explanation preserves anchor metadata
- **WHEN** the backend returns a drawing explanation payload
- **THEN** the payload includes the material key, strategy name, anchor, and material fingerprint or equivalent version marker
- **AND** the frontend can associate the result with the triggering reading anchor

### Requirement: Drawing explanation MUST NOT enter article composition
The `drawing_explanation` result MUST be treated as an on-demand viewer interaction result. It MUST NOT be included in offline article composition input and MUST NOT mutate existing generated sections.

#### Scenario: Drawing explanation is not composed into article text
- **WHEN** a drawing explanation is generated for a section
- **THEN** the existing article sections remain unchanged
- **AND** the image result is displayed as an interactive viewer result rather than a composed section

#### Scenario: Drawing explanation is absent from offline composition
- **WHEN** the offline period composition flow prepares LLM-B input
- **THEN** drawing explanation results are not included in that input
- **AND** the composition behavior for existing strategies remains unchanged

### Requirement: Drawing explanation frontend MUST render image results in context
The frontend MUST render drawing explanation results below the triggering section body and before the next section. The rendering MUST include loading, success, error, and retry states, and MUST keep the generated image as the visual focus.

#### Scenario: Drawing explanation is pending
- **WHEN** the user triggers drawing explanation and the request is still running
- **THEN** the frontend shows an in-context pending state for that anchor
- **AND** the reading layout remains usable

#### Scenario: Drawing explanation succeeds
- **WHEN** the drawing explanation response succeeds
- **THEN** the frontend renders the generated image below the triggering section body
- **AND** the frontend shows a concise label, source section information, and any submitted drawing instructions when useful

#### Scenario: Multiple drawing explanations stack under one section
- **WHEN** the user generates multiple drawing explanations for the same section
- **THEN** the frontend preserves previous successful drawing explanation results
- **AND** newly generated or cache-returned results are appended to that section's drawing explanation area
- **AND** no previous image is replaced unless the user explicitly removes it in a future capability

#### Scenario: Drawing explanation can be retried
- **WHEN** drawing explanation generation fails
- **THEN** the frontend shows a retry action tied to the same anchor and strategy
- **AND** retrying sends a new explicit manual strategy invocation request
