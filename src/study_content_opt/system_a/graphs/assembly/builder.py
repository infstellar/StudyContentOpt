"""讲义组装子图构建模块。

作用：
    把讲义组装阶段的节点按顺序组织成一个可复用的子图。

调用场景：
    系统 A 主图在最终产物阶段执行该子图。
"""

from __future__ import annotations

from langgraph.graph import END, START, StateGraph

from study_content_opt.config import AppSettings
from study_content_opt.system_a.graphs.assembly.nodes import (
    draft_structured_lecture,
    persist_artifacts,
    validate_lecture,
)
from study_content_opt.system_a.graphs.utils import bind_node
from study_content_opt.system_a.state import GraphState


def build_assembly_subgraph(settings: AppSettings):
    """构建讲义组装子图。"""

    graph = StateGraph(GraphState)
    graph.add_sequence(
        [
            (
                "draft_structured_lecture",
                bind_node(draft_structured_lecture, settings),
            ),
            ("validate_lecture", bind_node(validate_lecture, settings)),
            ("persist_artifacts", bind_node(persist_artifacts, settings)),
        ]
    )
    graph.add_edge(START, "draft_structured_lecture")
    graph.add_edge("persist_artifacts", END)
    return graph.compile()
