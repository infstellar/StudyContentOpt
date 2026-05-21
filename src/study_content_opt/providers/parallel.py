"""并行任务执行工具模块。

作用：
    在 providers 层提供轻量级线程池封装，供同步图节点以低侵入方式并行执行独立任务。

调用场景：
    slide understanding、period 级结构润色等同步节点需要保留现有调用签名，
    但希望把相互独立的模型调用并行化时使用。
"""

from __future__ import annotations

import contextvars
from collections.abc import Callable, Sequence
from concurrent.futures import ThreadPoolExecutor


def run_parallel[ResultT](
    *,
    tasks: Sequence[Callable[[], ResultT]],
    max_workers: int,
) -> list[ResultT]:
    """按输入顺序并行执行一组独立任务。

    作用：
        使用线程池执行无共享写入依赖的任务，并保证返回结果与输入任务顺序一致。
        提交任务时会传播当前线程的 `contextvars` 上下文，便于 LangChain / Langfuse tracing
        在 worker 线程中继续挂载子调用。

    关键输入输出：
        输入为零个或多个无参 callable 和最大并发数，输出为与任务列表一一对应的结果列表。

    调用场景：
        业务节点已经把单个任务拆成独立闭包后，通过这里统一完成串行/并行切换。
    """

    if not tasks:
        return []
    if max_workers <= 1 or len(tasks) <= 1:
        return [task() for task in tasks]

    worker_count = min(max_workers, len(tasks))
    with ThreadPoolExecutor(max_workers=worker_count) as executor:
        futures = [
            executor.submit(contextvars.copy_context().run, task)
            for task in tasks
        ]
        return [future.result() for future in futures]
