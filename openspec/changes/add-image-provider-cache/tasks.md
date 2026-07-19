## 1. 缓存模型与辅助函数

- [x] 1.1 定义图片 provider cache identity 结构，包含 cache version、resolved model、prompt、size 和 quality
- [x] 1.2 实现稳定 cache key 计算，确保 identity 归一化后可重复生成同一 key
- [x] 1.3 实现 provider cache 路径解析，使用 `settings.cache_dir / "image_generation"` 或等价子目录
- [x] 1.4 实现 cache metadata 与图片字节的原子写入，避免半写入文件被读取
- [x] 1.5 实现 cache 读取校验，metadata 缺失、不匹配、图片缺失或不可读时按 miss 处理

## 2. Provider 接入

- [x] 2.1 扩展 `GeneratedImageArtifact`，增加 `cache_hit` 或等价字段，同时保持现有调用方字段兼容
- [x] 2.2 在 `generate_drawing_explanation_image()` 远端调用前检查 provider cache，命中时不调用 `client.images.generate()`
- [x] 2.3 cache hit 时创建调用方 `output_dir`，把缓存图片写入 `output_dir/output_stem.png`，并用当前 `asset_url_builder` 返回 URL
- [x] 2.4 cache miss 且远端生成成功时，将解码后的图片字节写入 provider cache 和调用方 artifact 路径
- [x] 2.5 确保配置错误、上游错误、空响应、base64 解码失败和不支持 payload 不写入 provider cache
- [x] 2.6 添加日志或返回字段，能区分 provider cache hit 与真实远端生成
- [x] 2.7 检查 `config/llm_route_chains.yaml` 与 `config/llm_route_chains.example.yaml`，确认本变更不新增 LLM operation 或路由配置；在实现说明或测试记录中保留原因

## 3. 测试

- [x] 3.1 添加图片 provider cache hit 测试，确认相同 prompt、resolved model、size 和 quality 第二次调用不触发 fake image client
- [x] 3.2 添加不同 prompt、不同模型、不同 size 或不同 quality miss 测试
- [x] 3.3 添加 cache hit 仍写入不同业务 artifact 路径的测试，确认 URL 使用当前调用方 builder
- [x] 3.4 添加错误不写缓存测试，覆盖远端错误和不支持 payload
- [x] 3.5 添加损坏 cache 旁路测试，确认缺失图片或 metadata 不匹配时重新生成
- [x] 3.6 更新现有手动 `drawing_explanation` 和 System B 自动概念图相关测试，确认新增 `cache_hit` 字段不破坏 payload、overlay asset 或 action hash 行为

## 4. 验证

- [x] 4.1 运行图片 provider 相关单元测试
- [x] 4.2 运行 System B 自动概念图 executor/service 相关测试
- [x] 4.3 运行手动 `drawing_explanation` service 相关测试
- [x] 4.4 运行 `openspec validate add-image-provider-cache --strict`
