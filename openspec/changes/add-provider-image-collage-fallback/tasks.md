## 1. 依赖与图片变换基础

- [x] 1.1 确认并新增 Pillow 依赖，使用 uv 更新项目依赖锁文件。
- [x] 1.2 在 provider 层新增图片拼图压缩辅助模块或函数，并补充中文模块/函数 docstring。
- [x] 1.3 实现从通用 `invoke_input` 中提取内联 base64 图片 part 的逻辑，保持原始出现顺序并拒绝远程 URL 下载。
- [x] 1.4 实现 2x2 拼图、`image_001` 序号角标、透明背景白底化、JPEG 压缩和尺寸/质量下限控制。
- [x] 1.5 实现把拼图图片写回通用多模态 `invoke_input` 的逻辑，并在文本 content 前注入简短拼图说明。

## 2. 触发策略与调用集成

- [x] 2.1 在 `invoke_structured_output_with_cache()` 调用前复用现有 payload 估算逻辑，识别超过 25MB 的带内联图片请求。
- [x] 2.2 对超过 25MB 的请求执行预调用拼图压缩，首次真实 provider 调用直接发送压缩版本。
- [x] 2.3 在图片数量超过 10 张且原始 provider 调用发生可恢复上游失败时，执行一次同路由拼图压缩重试。
- [x] 2.4 确保 schema 校验失败、业务 validator 失败、本地参数错误不触发拼图压缩重试。
- [x] 2.5 梳理与现有 route fallback、Gemini 修复、OpenAI streaming fallback 的执行顺序，确保拼图 retry 只作为同一路由的一次恢复尝试。
- [x] 2.6 检查本变更不新增或重命名任何 operation name，因此无需更新 `config/llm_route_chains.yaml` 与 `config/llm_route_chains.example.yaml`；在实现说明或测试记录中保留该结论。

## 3. 缓存、日志与 trace

- [x] 3.1 将图片变换版本、触发原因、原始图片数、拼图图片数和实际发送请求纳入缓存身份或归一化请求，确保原始请求与拼图请求缓存隔离。
- [x] 3.2 在 debug trace metadata 和事件中记录预调用压缩、失败后压缩重试、压缩准备失败等状态。
- [x] 3.3 在 provider 日志中记录原始 payload 预估、压缩后 payload 预估、原始图片数、拼图图片数、operation、route 和 debug trace 路径。
- [x] 3.4 确保拼图准备失败不会发送部分变换请求；预调用失败时回退或明确报错，失败后 retry 准备失败时保留原始 provider 错误。

## 4. 测试与验证

- [x] 4.1 补充图片拼图辅助函数单测，覆盖 4 合 1、35 合 9、最后一组不足 4 张、序号标签、透明背景和压缩格式。
- [x] 4.2 补充 `invoke_structured_output_with_cache()` 单测，覆盖超过 25MB 时首次调用直接使用拼图压缩请求。
- [x] 4.3 补充单测覆盖图片数量超过 10 张、原始上游失败后拼图压缩重试成功。
- [x] 4.4 补充单测覆盖图片数量不超过 10 张、schema 校验失败、业务 validator 失败时不触发拼图重试。
- [x] 4.5 补充单测覆盖原始请求与拼图请求缓存身份隔离，以及变换版本变化时缓存隔离。
- [x] 4.6 补充单测覆盖 debug trace 和日志字段包含压缩触发原因、图片数量、payload 变化和 trace 路径。
- [x] 4.7 运行 `uv run pytest tests/test_llm_cache.py` 以及新增/相关 provider 图片变换测试，确认现有视觉 route fallback、Gemini 修复和缓存行为不回退。
