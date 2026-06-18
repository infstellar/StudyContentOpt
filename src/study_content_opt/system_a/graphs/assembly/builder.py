"""学习材料组装子图构建模块。

作用：
    把学习材料组装阶段的节点按顺序组织成一个可复用的子图。

调用场景：
    系统 A 主图在最终产物阶段执行该子图。
"""

from __future__ import annotations

from langgraph.graph import END, START, StateGraph

from study_content_opt.config import AppSettings
from study_content_opt.system_a.graphs.assembly.nodes import (
    build_content_core,
    build_course_overview_layer,
    build_period_section_plan,
    build_period_summary_layer,
    build_raw_material_explanation_layer,
    compose_fragments,
    execute_strategies,
    insert_ppt_line_patches,
    orchestrate_strategies,
    render_artifacts,
    review_period_section_emphasis,
)
from study_content_opt.system_a.graphs.utils import bind_node
from study_content_opt.system_a.state import GraphState


def build_assembly_subgraph(settings: AppSettings):
    """构建学习材料组装子图。"""

    graph = StateGraph(GraphState)
    graph.add_sequence(
        [
            (
                "build_content_core",
                bind_node(build_content_core, settings),
            ),
            (
                "build_period_summary_layer",
                bind_node(build_period_summary_layer, settings),
            ),
            (
                "build_course_overview_layer",
                bind_node(build_course_overview_layer, settings),
            ),
            (
                "build_raw_material_explanation_layer",
                bind_node(build_raw_material_explanation_layer, settings),
            ),
            ("build_period_section_plan", bind_node(build_period_section_plan, settings)),
            (
                "review_period_section_emphasis",
                bind_node(review_period_section_emphasis, settings),
            ),
            ("orchestrate_strategies", bind_node(orchestrate_strategies, settings)),
            ("execute_strategies", bind_node(execute_strategies, settings)),
            ("compose_fragments", bind_node(compose_fragments, settings)),
            ("insert_ppt_line_patches", bind_node(insert_ppt_line_patches, settings)),
            ("render_artifacts", bind_node(render_artifacts, settings)),
        ]
    )
    graph.add_edge(START, "build_content_core")
    graph.add_edge("render_artifacts", END)
    return graph.compile()
