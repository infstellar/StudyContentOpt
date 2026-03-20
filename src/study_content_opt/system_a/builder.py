"""系统 A 主图构建模块。

作用：
    把系统 A 的三个阶段子图串联成一条完整的离线处理工作流。

调用场景：
    CLI 启动主流程时，会调用 `build_graph()` 获取编译后的系统 A 主图。
"""

from __future__ import annotations

from langgraph.graph import END, START, StateGraph
from loguru import logger

from study_content_opt.config import AppSettings
from study_content_opt.system_a.graphs.assembly.builder import build_assembly_subgraph
from study_content_opt.system_a.graphs.segmentation.builder import build_segmentation_subgraph
from study_content_opt.system_a.graphs.slide_processing.builder import (
    build_slide_processing_subgraph,
)
from study_content_opt.system_a.state import GraphState


def build_graph(settings: AppSettings):
    """构建并编译系统 A 的主流程图。

    作用：
        注册三个阶段子图，并声明阶段之间的执行顺序。

    调用场景：
        CLI 在真正执行系统 A pipeline 之前调用一次，然后复用返回的编译图。
    """

    logger.debug(
        "Building System A graph",
        llm_model=settings.llm_model,
        vlm_model=settings.vlm_model or settings.llm_model,
    )
    segmentation_subgraph = build_segmentation_subgraph(settings)
    slide_processing_subgraph = build_slide_processing_subgraph(settings)
    assembly_subgraph = build_assembly_subgraph(settings)

    graph = StateGraph(GraphState)
    graph.add_node("segmentation", segmentation_subgraph)
    graph.add_node("slide_processing", slide_processing_subgraph)
    graph.add_node("assembly", assembly_subgraph)

    graph.add_edge(START, "segmentation")
    graph.add_edge("segmentation", "slide_processing")
    graph.add_edge("slide_processing", "assembly")
    graph.add_edge("assembly", END)

    compiled_graph = graph.compile()
    logger.info(
        "Compiled System A graph",
        stage_count=3,
        stages=["segmentation", "slide_processing", "assembly"],
    )
    return compiled_graph
