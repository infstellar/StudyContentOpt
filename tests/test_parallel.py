"""并发任务执行工具的回归测试。

作用：
    覆盖 `providers.parallel.run_parallel()` 的上下文传播、结果顺序和串行路径行为。

调用场景：
    作为 provider 层并发工具的轻量单元测试，防止后续改动破坏
    LangChain / Langfuse tracing 所依赖的上下文。
"""

from __future__ import annotations

import contextvars
import threading
import time

from study_content_opt.providers.parallel import run_parallel


def test_run_parallel_propagates_contextvars_to_worker_threads() -> None:
    """worker 线程应能读取主线程提交时的 contextvar 值。"""

    trace_id_var: contextvars.ContextVar[str] = contextvars.ContextVar(
        "trace_id_for_parallel_test",
        default="missing",
    )
    token = trace_id_var.set("parent-trace")
    try:
        results = run_parallel(
            tasks=[
                lambda: trace_id_var.get(),
                lambda: trace_id_var.get(),
            ],
            max_workers=2,
        )
    finally:
        trace_id_var.reset(token)

    assert results == ["parent-trace", "parent-trace"]


def test_run_parallel_preserves_input_order_when_tasks_finish_out_of_order() -> None:
    """任务完成顺序不同，也必须按输入顺序返回结果。"""

    results = run_parallel(
        tasks=[
            lambda: (time.sleep(0.05), "first")[1],
            lambda: "second",
        ],
        max_workers=2,
    )

    assert results == ["first", "second"]


def test_run_parallel_keeps_serial_path_on_current_thread_when_max_workers_is_one() -> None:
    """串行路径应直接在当前线程执行。"""

    main_thread_name = threading.current_thread().name

    results = run_parallel(
        tasks=[lambda: threading.current_thread().name],
        max_workers=1,
    )

    assert results == [main_thread_name]
