"""系统 A 状态定义模块。

作用：
    约束系统 A 主流程及其子图之间共享的状态字段。

调用场景：
    构图时作为 `StateGraph` 的状态 schema，所有阶段节点更新都基于这里的定义。
"""

from __future__ import annotations

from pathlib import Path
from typing import TypedDict

from study_content_opt.domain.models import (
    BoundaryCandidate,
    Chunk,
    Period,
    SlideUnit,
    SubtitleUnit,
)
from study_content_opt.material_editing import LinePatchRecord
from study_content_opt.system_a.graphs.assembly.models import (
    AdaptivePeriodBlock,
    ComposedSection,
    ContentCore,
    CourseOverview,
    LearningMaterial,
    PeriodSectionEmphasisPlan,
    PeriodSectionPlan,
    RawMaterialExplanationLayer,
    SectionContribution,
    StrategyFragment,
    StrategyPlan,
)


class GraphState(TypedDict, total=False):
    """系统 A 的 LangGraph 运行时状态。

    作用：
        记录一轮系统 A pipeline 中的关键中间结果和最终产物路径。

    调用场景：
        每个阶段子图读取自己关心的字段，并返回新的部分状态更新。
    """

    transcript_path: str
    slide_path: str | None
    output_dir: str
    material_key: str
    course_cache_key: str
    raw_transcript_text: str
    subtitle_units: list[SubtitleUnit]
    boundary_candidates: list[BoundaryCandidate]
    periods: list[Period]
    chunks: list[Chunk]
    slide_units: list[SlideUnit]
    content_core: ContentCore
    course_overview: CourseOverview
    raw_material_explanation_layer: RawMaterialExplanationLayer
    period_section_plans: list[PeriodSectionPlan]
    period_section_emphasis_plans: list[PeriodSectionEmphasisPlan]
    strategy_plan: StrategyPlan
    strategy_fragments: list[StrategyFragment]
    section_contributions: list[SectionContribution]
    adaptive_period_blocks: list[AdaptivePeriodBlock]
    composed_sections: list[ComposedSection]
    line_patches: list[LinePatchRecord]
    composition_failed: bool
    learning_material: LearningMaterial
    generation_warnings: list[str]
    validation_issues: list[str]
    artifact_paths: list[str]


def resolve_output_dir(state: GraphState) -> Path:
    """将图状态中的输出目录字段解析为 `Path`。

    作用：
        统一处理输出目录类型，避免各节点重复做字符串转路径。

    调用场景：
        产物落盘节点在写 JSON、Markdown 和日志文件时调用。
    """

    return Path(state["output_dir"])
