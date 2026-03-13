"""字幕分段子图构建模块。

作用：
    把字幕分段阶段的节点按顺序组织成一个可复用的子图。

调用场景：
    系统 A 主图在文本骨架阶段执行该子图。
"""

from __future__ import annotations

from langgraph.graph import END, START, StateGraph

from study_content_opt.config import AppSettings
from study_content_opt.system_a.graphs.segmentation.nodes import (
    dispatch_periods,
    load_transcript,
    normalize_subtitles,
    propose_boundary_candidates,
    segment_chunks_for_period,
    segment_periods,
    validate_chunks,
    validate_periods,
)
from study_content_opt.system_a.graphs.utils import bind_node
from study_content_opt.system_a.state import GraphState


def build_segmentation_subgraph(settings: AppSettings):
    """构建字幕分段子图。

    作用：
        负责从字幕原文一路生成 period 和 chunk。

    调用场景：
        主图最先执行该子图，为后续 slide 处理和讲义组装提供文本骨架。
    """

    graph = StateGraph(GraphState)
    graph.add_sequence(
        [
            ("load_transcript", bind_node(load_transcript, settings)),
            ("normalize_subtitles", bind_node(normalize_subtitles, settings)),
            (
                "propose_boundary_candidates",
                bind_node(propose_boundary_candidates, settings),
            ),
            ("segment_periods", bind_node(segment_periods, settings)),
            ("validate_periods", bind_node(validate_periods, settings)),
            ("dispatch_periods", bind_node(dispatch_periods, settings)),
            (
                "segment_chunks_for_period",
                bind_node(segment_chunks_for_period, settings),
            ),
            ("validate_chunks", bind_node(validate_chunks, settings)),
        ]
    )
    graph.add_edge(START, "load_transcript")
    graph.add_edge("validate_chunks", END)
    return graph.compile()
