## 1. 并发上下文传播实现

- [x] 1.1 在 `src/study_content_opt/providers/parallel.py` 引入 `contextvars.copy_context`。
- [x] 1.2 修改 `run_parallel()` 的线程池提交逻辑，为每个 task 单独复制 context，并在对应 context 中执行 task。
- [x] 1.3 保持空任务、串行路径、并发结果顺序和异常传播行为不变。
- [x] 1.4 更新 `run_parallel()` 的中文 docstring，说明该工具会传播当前观测上下文，支持 LangChain/Langfuse tracing。

## 2. 自动化测试

- [x] 2.1 新增 provider 并发工具测试，验证多个 worker task 能读取主线程设置的 contextvar。
- [x] 2.2 新增或扩展并发工具测试，验证 task 完成顺序不同也按输入顺序返回结果。
- [x] 2.3 新增或扩展测试，覆盖 `max_workers <= 1` 或单 task 时仍在当前线程上下文中执行。
- [x] 2.4 运行 `uv run pytest tests/test_parallel.py tests/test_assembly_nodes.py tests/test_slide_processing_nodes.py`。

## 3. 静态检查与 OpenSpec 验证

- [x] 3.1 运行 `uv run ruff check src/study_content_opt/providers/parallel.py tests/test_parallel.py`。
- [x] 3.2 运行 `openspec validate propagate-langfuse-context-in-parallel --strict`。
- [x] 3.3 若本地可快速复现 Langfuse tracing，使用一次小样本运行确认并发节点内部 generation 可在 Langfuse trace 中出现；若不运行真实模型调用，在实现记录中说明未做手工 UI 验证。
