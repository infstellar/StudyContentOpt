## Context

`src/study_content_opt/providers/image_generation.py` 是当前图片生成的底层入口。手动 `drawing_explanation` 已有业务请求级缓存，System B 自动概念图也有 overlay/action hash 幂等；但这些缓存都依赖业务记录仍然存在。若用户删除 `artifacts/system_b/<course_id>/<sub_id>/material_enrichment.json` 后重跑 enrichment，planner 可能命中 LLM cache，但 executor 仍会再次进入图片 provider。

图片 provider 当前接收 `prompt`、`output_dir`、`output_stem` 和 `asset_url_builder`，然后直接请求 OpenAI-compatible 图片端点，并把结果写到调用方指定路径。这个接口已经天然区分“生成图片字节”和“业务 artifact 落盘位置”：新增缓存应复用这一点，在 provider 内缓存图片字节，同时继续向调用方目标目录写出业务副本。

本变更不新增 LLM operation_name，也不重命名 provider 调用入口；不需要同步 `config/llm_route_chains.yaml` 或 `config/llm_route_chains.example.yaml`。图片生成仍使用现有 `drawing_explanation_image_model`、OpenAI-compatible base URL 和 API key 解析方式。

## Goals / Non-Goals

**Goals:**

- 为图片 provider 增加成功结果缓存，相同 prompt、resolved model、size 和 quality 不重复调用远端图片模型。
- 缓存命中时仍写入调用方指定的 `output_dir/output_stem`，保持业务 artifact 路径、URL 和清理边界不变。
- 让 System B 自动概念图在 overlay 被删除后重跑时，可以复用 provider cache 中的图片字节。
- 让手动 `drawing_explanation` 在业务缓存未命中但底层图片请求相同时，也能复用 provider cache。
- 只缓存成功图片结果，不缓存错误、空响应或不支持的 payload。
- 提供可测试、可诊断的 cache hit/miss 行为。

**Non-Goals:**

- 不改变 planner cache、System B action hash、overlay JSON 或手动 `drawing_explanation` 业务缓存键。
- 不把 provider cache 作为业务 artifact 的唯一存储；业务路径仍必须持久化自己的图片副本。
- 不引入新的图片模型路由配置能力。
- 不对已有缓存文件做迁移；首版从空 provider cache 开始。
- 不要求图片 provider 缓存跨不同模型、尺寸或质量复用。

## Decisions

### 1. 缓存放在 provider 层，而不是 System B executor 层

缓存应封装在 `generate_drawing_explanation_image()` 内部。调用方仍按原方式传入 prompt 和输出路径；provider 负责判断是否需要远端生成。

这样手动 `drawing_explanation`、System B 自动概念图和未来复用该 provider 的能力都能共享同一套缓存。备选方案是在 `draw_concept_image` executor 中缓存，但它不能覆盖手动绘图，也会把“图片字节复用”与 System B overlay 幂等混在一起，因此不采用。

### 2. cache identity 使用 prompt、resolved model、size 和 quality

provider cache key 应保持语义化，首版包含：

- cache version
- resolved model name
- prompt
- size
- quality

`base_url`、`output_dir`、`output_stem` 和 `asset_url_builder` 不进入 cache identity。它们不是图片语义的一部分：base URL 只是当前 OpenAI-compatible 网关位置，输出路径和 URL builder 是业务 artifact 位置。命中缓存时 provider 把缓存图片复制到当前调用目标路径，再用当前 `asset_url_builder` 生成 URL。

当前 provider 内部固定传入 `size="1024x1024"`、`quality="high"`、`response_format="b64_json"` 和 `output_format="png"`。`size` 和 `quality` 现在虽然是固定值，但它们会影响生成结果，且未来可能变成配置或调用参数，因此从第一版起进入 cache key。`response_format` 是上游传回图片的传输编码，`output_format` 是要求图片格式；二者不应影响“这张概念图表达什么”的缓存语义，因此不进入 cache key。若未来把输出格式开放成真正的图片内容差异，再通过 cache version 或显式参数升级 cache identity。

备选方案是把 `output_stem` 纳入缓存键。这样删除 overlay 后虽然 action hash 相同可能仍命中，但手动绘图和自动概念图无法共享同一底层图片字节，缓存收益更小，因此不采用。

备选方案是把 base URL、response format 和 output format 也全部纳入缓存键。这个方案更保守，但会让缓存过度碎片化，并且把当前固定的传输/落盘实现细节提升成业务语义，因此不采用。

### 3. 缓存目录使用 `.cache/image_generation/`

首版将 provider cache 存在 `settings.cache_dir / "image_generation"` 或等价子目录下。每个 cache entry 建议包含：

```text
.cache/image_generation/<cache_key>.png
.cache/image_generation/<cache_key>.json
```

JSON metadata 记录 cache identity 摘要、model、prompt hash、size、quality、created_at，以及 provider/base URL、response format、output format 等诊断字段。provider/base URL、response format 和 output format 不参与 cache key。PNG 文件保存已解码图片字节。

业务 artifact 仍写入调用方传入的目录，例如：

- 手动 `drawing_explanation` 的材料侧 artifact/cache 路径。
- System B 自动概念图的 `artifacts/system_b/<course_id>/<sub_id>/generated_images/`。

### 4. 缓存命中返回同一结果类型，并显式标记来源

`GeneratedImageArtifact` 应增加 `cache_hit: bool = False` 或等价字段。命中 provider cache 时：

- 不调用 `client.images.generate()`。
- 确保目标 `artifact_path = output_dir / f"{output_stem}.png"` 存在。
- 返回当前业务路径生成的 `image_url`、`artifact_path`、`model_name` 和 `cache_hit=True`。

未命中且真实生成成功时，provider 应先把响应图片字节写入 provider cache，再写入业务 artifact，返回 `cache_hit=False`。若为了减少重复 IO，也可以先写业务 artifact 再复制到 cache，但两边都必须完整落盘后才视为成功。

### 5. 错误不写缓存，损坏缓存自动旁路

配置错误、上游错误、空响应、base64 解码失败或不支持 payload 均不得写入 provider cache。

如果 cache metadata 存在但图片文件不存在、无法读取或 metadata 不匹配当前 identity，provider 应记录 warning 并按 cache miss 处理，重新请求远端模型。这样损坏 cache 不会阻断业务绘图。

### 6. 并发写入使用原子文件替换

provider cache 可能被 tmux 重试或多个 enrichment 进程同时命中同一请求。首版写入应使用临时文件加原子 replace，避免半写入图片被其他进程读取。若并发进程同时生成同一图片，允许最后写入者覆盖同一 cache key；业务正确性由相同 identity 保证。

## Risks / Trade-offs

- [Risk] 同 prompt、模型、size 和 quality 的图片模型可能本身非确定性，缓存会固定第一次结果。→ Mitigation: 这是本需求的预期行为；cache identity 后续可加入 seed 或 cache version 来显式切换。
- [Risk] 不把 base URL 纳入缓存键，可能跨不同 OpenAI-compatible 网关复用同一模型名的旧图片。→ Mitigation: 首版按用户意图以 prompt+model 为准；若确实需要隔离网关，可通过 cache version 或后续显式配置调整。
- [Risk] provider cache 与业务 artifact 形成两份图片，占用更多磁盘。→ Mitigation: provider cache 是可清理的 `.cache`，业务 artifact 仍是权威输出，符合现有 artifact 移动和展示语义。
- [Risk] 损坏 cache 导致读取失败。→ Mitigation: 读取失败按 miss 处理并重建，不向上暴露为业务错误。
- [Risk] cache hit 后业务目标目录缺失。→ Mitigation: provider 在命中路径也必须创建 `output_dir` 并写出目标 artifact。

## Migration Plan

1. 新增图片 provider cache helper，负责 identity 归一化、cache key 计算、metadata 读写、图片复制和原子写入。
2. 扩展 `GeneratedImageArtifact`，让调用方可以观测 provider cache hit，但保持现有字段兼容。
3. 在 `generate_drawing_explanation_image()` 中接入缓存：先查 provider cache，miss 后真实生成并写 cache。
4. 增加单元测试覆盖 hit/miss、不同 prompt/model/size/quality、错误不写缓存、损坏缓存旁路、命中后复制到业务路径。
5. 运行相关 System B 自动概念图和手动绘图测试，确认业务路径隔离不变。

## Open Questions

当前没有阻塞 proposal 的开放问题。首版 identity 为：同 prompt、同 resolved model、同 size、同 quality 即复用缓存。
