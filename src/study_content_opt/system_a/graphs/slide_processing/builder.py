"""课件处理子图构建模块。

作用：
    把课件处理阶段的节点按顺序组织成一个可复用的子图。

调用场景：
    系统 A 主图在 slide 阶段执行该子图。
"""

from __future__ import annotations

from langgraph.graph import END, START, StateGraph

from study_content_opt.config import AppSettings
from study_content_opt.system_a.graphs.slide_processing.nodes import (
    align_slides_to_periods_or_chunks,
    extract_slide_assets,
    understand_slides,
)
from study_content_opt.system_a.graphs.utils import bind_node
from study_content_opt.system_a.state import GraphState


def build_slide_processing_subgraph(settings: AppSettings):
    """构建课件处理子图。"""

    graph = StateGraph(GraphState)
    graph.add_sequence(
        [
            ("extract_slide_assets", bind_node(extract_slide_assets, settings)),
            ("understand_slides", bind_node(understand_slides, settings)),
            (
                "align_slides_to_periods_or_chunks",
                bind_node(align_slides_to_periods_or_chunks, settings),
            ),
        ]
    )
    graph.add_edge(START, "extract_slide_assets")
    graph.add_edge("align_slides_to_periods_or_chunks", END)
    return graph.compile()
