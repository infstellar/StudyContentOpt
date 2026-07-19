## Why

当前图片生成 provider 没有自己的结果缓存：即使 planner 命中缓存，删除 System B overlay 后重跑自动概念图时，executor 仍可能再次调用远端图片模型生成同一张图。图片生成成本高、耗时长，而且同一 prompt、模型、尺寸和质量的结果应可复用，因此需要在 provider 层增加稳定缓存。

## What Changes

- 新增图片 provider 级缓存：当图片生成请求的 prompt、resolved model、size 和 quality 一致时，直接复用已缓存图片字节，不再调用远端图片模型。
- 缓存命中后仍将图片写入调用方指定的 `output_dir/output_stem`，确保手动 `drawing_explanation` 与 System B 自动概念图继续拥有各自的 artifact 路径和 URL。
- 缓存 identity 包含 cache version、resolved model、prompt、size 和 quality；base URL、输出路径、response format 与 output format 不参与命中判断。
- 缓存只保存成功生成的图片结果；配置错误、上游错误、空响应或不支持的 payload 不得写入缓存。
- 缓存文件放在项目 `.cache` 下的图片 provider 专属目录，不作为唯一业务 artifact；业务 artifact 仍由调用方目录持久化。
- 图片 provider 需要在日志或返回元数据中可区分 cache hit/miss，便于诊断“是否真的重画”。
- 不改变现有 planner cache、System B action hash 幂等、手动 `drawing_explanation` 业务缓存和 viewer 展示契约。

## Capabilities

### New Capabilities
- `image-provider-cache`: 定义底层图片生成 provider 按 prompt、resolved model、size 和 quality 复用成功图片结果的行为契约。

### Modified Capabilities

无。

## Impact

- 影响 `src/study_content_opt/providers/image_generation.py`：需要在远端调用前后增加缓存读取、写入和命中复制逻辑。
- 影响配置：可复用现有 `AppSettings.cache_dir` 与缓存开关语义；若实现时需要单独开关，应在配置和测试中补齐。
- 影响 System B 自动概念图：删除 overlay 后重跑时，planner/action 仍可重新执行，但相同图片 prompt、模型、尺寸和质量应命中 provider cache，不再远端重画。
- 影响手动 `drawing_explanation`：现有业务缓存仍优先生效；若业务缓存未命中但底层 prompt、模型、尺寸和质量一致，也可复用 provider cache。
- 影响测试：需要覆盖 provider cache hit/miss、错误不写缓存、命中后复制到业务目标路径、不同 prompt、模型、size 或 quality 不互相复用。
