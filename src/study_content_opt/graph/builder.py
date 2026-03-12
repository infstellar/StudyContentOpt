"""图构建模块。

作用：
    把所有节点按固定顺序连成一条可执行的 LangGraph 工作流。

调用场景：
    CLI 启动主流程时，会调用 `build_graph()` 获取编译后的图对象。
"""

from __future__ import annotations

from langgraph.graph import END, START, StateGraph

from study_content_opt.config import AppSettings
from study_content_opt.graph.nodes import (
    align_slides_to_periods_or_chunks,
    dispatch_periods,
    draft_structured_lecture,
    extract_slide_assets,
    load_transcript,
    normalize_subtitles,
    persist_artifacts,
    propose_boundary_candidates,
    segment_chunks_for_period,
    segment_periods,
    understand_slides,
    validate_chunks,
    validate_lecture,
    validate_periods,
)
from study_content_opt.graph.state import GraphState


def build_graph(settings: AppSettings):
    """构建并编译系统 A V1 的主流程图。

    作用：
        注册各个节点并声明它们之间的执行顺序。

    调用场景：
        CLI 在真正执行 pipeline 之前调用一次，然后复用返回的编译图。
    """

    graph = StateGraph(GraphState)
    graph.add_node("load_transcript", lambda state: load_transcript(state, settings))
    graph.add_node("normalize_subtitles", lambda state: normalize_subtitles(state, settings))
    graph.add_node(
        "propose_boundary_candidates",
        lambda state: propose_boundary_candidates(state, settings),
    )
    graph.add_node("segment_periods", lambda state: segment_periods(state, settings))
    graph.add_node("validate_periods", lambda state: validate_periods(state, settings))
    graph.add_node("dispatch_periods", lambda state: dispatch_periods(state, settings))
    graph.add_node(
        "segment_chunks_for_period",
        lambda state: segment_chunks_for_period(state, settings),
    )
    graph.add_node("validate_chunks", lambda state: validate_chunks(state, settings))
    graph.add_node("extract_slide_assets", lambda state: extract_slide_assets(state, settings))
    graph.add_node("understand_slides", lambda state: understand_slides(state, settings))
    graph.add_node(
        "align_slides_to_periods_or_chunks",
        lambda state: align_slides_to_periods_or_chunks(state, settings),
    )
    graph.add_node(
        "draft_structured_lecture",
        lambda state: draft_structured_lecture(state, settings),
    )
    graph.add_node("validate_lecture", lambda state: validate_lecture(state, settings))
    graph.add_node("persist_artifacts", lambda state: persist_artifacts(state, settings))

    graph.add_edge(START, "load_transcript")
    graph.add_edge("load_transcript", "normalize_subtitles")
    graph.add_edge("normalize_subtitles", "propose_boundary_candidates")
    graph.add_edge("propose_boundary_candidates", "segment_periods")
    graph.add_edge("segment_periods", "validate_periods")
    graph.add_edge("validate_periods", "dispatch_periods")
    graph.add_edge("dispatch_periods", "segment_chunks_for_period")
    graph.add_edge("segment_chunks_for_period", "validate_chunks")
    graph.add_edge("validate_chunks", "extract_slide_assets")
    graph.add_edge("extract_slide_assets", "understand_slides")
    graph.add_edge("understand_slides", "align_slides_to_periods_or_chunks")
    graph.add_edge("align_slides_to_periods_or_chunks", "draft_structured_lecture")
    graph.add_edge("draft_structured_lecture", "validate_lecture")
    graph.add_edge("validate_lecture", "persist_artifacts")
    graph.add_edge("persist_artifacts", END)

    return graph.compile()
