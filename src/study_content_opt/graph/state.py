"""图状态定义模块。

作用：
    约束 LangGraph 节点之间共享的状态字段。

调用场景：
    构图时作为 `StateGraph` 的状态 schema，所有节点更新都基于这里的定义。
"""

from __future__ import annotations

from pathlib import Path
from typing import TypedDict

from study_content_opt.domain.models import (
    Alignment,
    BoundaryCandidate,
    Chunk,
    Period,
    SlideUnit,
    StructuredLecture,
    SubtitleUnit,
)


class GraphState(TypedDict, total=False):
    """LangGraph 运行时状态。

    作用：
        记录一轮 pipeline 中所有关键中间结果和产物路径。

    调用场景：
        每个图节点读取自己关心的字段，并返回新的部分状态更新。
    """

    # 这里约定的是图节点之间交换的最小共享状态，而不是完整领域模型。
    transcript_path: str
    slide_path: str | None
    output_dir: str
    raw_transcript_text: str
    subtitle_units: list[SubtitleUnit]
    boundary_candidates: list[BoundaryCandidate]
    periods: list[Period]
    chunks: list[Chunk]
    slide_units: list[SlideUnit]
    alignments: list[Alignment]
    structured_lecture: StructuredLecture
    validation_issues: list[str]
    artifact_paths: list[str]


def resolve_output_dir(state: GraphState) -> Path:
    """将图状态中的输出目录字段解析为 `Path`。

    作用：
        统一处理输出目录类型，避免各节点重复做字符串转路径。

    调用场景：
        产物落盘节点在写 JSON、Markdown 和日志文件时调用。
    """

    # 统一在一个地方解析输出目录，避免节点里重复处理路径字符串。
    return Path(state["output_dir"])
