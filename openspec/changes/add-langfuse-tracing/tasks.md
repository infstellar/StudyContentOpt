## 1. 依赖与配置

- [x] 1.1 在 `pyproject.toml` 添加 `langfuse` Python SDK 依赖，并运行 `uv lock` 更新锁文件。
- [x] 1.2 在 `src/study_content_opt/config.py` 增加 `SCO_LANGFUSE_TRACING_ENABLED` 对应配置字段，默认关闭或按现有 `.env` 约定启用。
- [x] 1.3 在 `.env.example` 增加非敏感 Langfuse tracing 配置说明，只列变量名和示例占位，不写真实 key。

## 2. Langfuse tracing helper

- [x] 2.1 新增 `src/study_content_opt/langfuse_tracing.py`，提供延迟导入 Langfuse SDK、构造 CallbackHandler、构造 LangChain invoke config 的函数。
- [x] 2.2 在 helper 中实现缺少 SDK、缺少凭据或初始化异常时的安全降级：记录日志并返回空 config。
- [x] 2.3 在 helper 中构造低敏 metadata、session 信息和 tags：包含课程缓存 key、运行环境、输入/输出路径、模型信息，不包含 API key、字幕正文、slide 图片内容或完整 prompt。
- [x] 2.4 在 helper 中提供 `flush_langfuse_traces()`，捕获 flush/shutdown 异常并记录 warning。

## 3. CLI 主流程接入

- [x] 3.1 修改 `src/study_content_opt/cli.py`，在 `graph.invoke()` 前调用 tracing helper 获取 invoke config。
- [x] 3.2 修改 `graph.invoke(initial_state)` 为带 config 的调用，并确保未启用 Langfuse 时仍保持现有行为。
- [x] 3.3 使用 `try/except/finally` 确保主图成功或失败退出前都会调用 `flush_langfuse_traces()`，且 flush 失败不覆盖业务异常。
- [x] 3.4 在运行日志中补充 Langfuse tracing 是否启用、是否降级的非敏感信息。
- [x] 3.5 确认本变更不改造 WebApp 文本润色调用路径，不为文本润色添加 Langfuse tracing。

## 4. 自动化测试

- [x] 4.1 更新 `tests/test_cli.py` 的 dummy graph，使其能捕获 `invoke(state, config=...)` 参数，同时兼容无 config 调用。
- [x] 4.2 增加 CLI 测试：Langfuse tracing 启用时主图收到包含 callbacks 的 config。
- [x] 4.3 增加 CLI 测试：Langfuse tracing 禁用时不初始化 SDK，主图按旧流程成功执行。
- [x] 4.4 增加 helper 测试：Langfuse 初始化失败时返回空 config 并记录降级日志。
- [x] 4.5 增加 CLI 测试：主图执行成功和抛出异常时都会触发 flush helper，且异常场景保留原始异常。

## 5. 验证与文档

- [x] 5.1 运行 `uv run pytest tests/test_cli.py tests/test_config.py` 验证配置与 CLI 行为。
- [x] 5.2 运行 `uv run ruff check src/study_content_opt/cli.py src/study_content_opt/config.py src/study_content_opt/langfuse_tracing.py tests/test_cli.py tests/test_config.py` 验证格式与静态检查。
- [x] 5.3 运行 `uv lock --check` 确认锁文件与依赖声明一致。
- [x] 5.4 在 `README.md` 或本地运行说明中补充 Langfuse tracing 的启用方式、Langfuse UI 检查入口和短生命周期 flush 说明。
