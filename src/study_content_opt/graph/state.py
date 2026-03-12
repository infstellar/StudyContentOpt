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
    return Path(state["output_dir"])

