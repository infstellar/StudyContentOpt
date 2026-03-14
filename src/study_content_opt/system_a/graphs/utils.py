"""系统 A 子图辅助工具模块。

作用：
    放置各阶段 builder 共享的小工具函数。

调用场景：
    各阶段 builder 在注册节点时会调用这里的辅助函数。
"""

from __future__ import annotations

from collections.abc import Callable
from functools import update_wrapper

from study_content_opt.config import AppSettings
from study_content_opt.system_a.state import GraphState


def bind_node(
    node_fn: Callable[[GraphState, AppSettings], GraphState],
    settings: AppSettings,
) -> Callable[[GraphState], GraphState]:
    """把节点函数和全局配置绑定成 LangGraph 可注册的单参数函数。

    作用：
        避免在各个 builder 里重复书写 `lambda state: node(state, settings)`。

    调用场景：
        各阶段子图注册节点时统一调用。
    """

    # 用具名闭包替代 lambda，便于在 traceback 和调试输出里保留原节点名。
    def bound(state: GraphState) -> GraphState:
        """执行已绑定全局配置的图节点。"""

        return node_fn(state, settings)

    return update_wrapper(bound, node_fn)
