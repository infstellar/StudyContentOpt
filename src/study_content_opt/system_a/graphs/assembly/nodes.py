"""讲义组装节点模块。

作用：
    提供讲义对象组装、质量校验和产物持久化相关节点函数。

调用场景：
    讲义组装子图在运行时会依次调用这里的节点。
"""

from __future__ import annotations

import json

from loguru import logger

from study_content_opt.config import AppSettings
from study_content_opt.domain.models import LectureSection, StructuredLecture
from study_content_opt.system_a.state import GraphState, resolve_output_dir


def draft_structured_lecture(state: GraphState, _: AppSettings) -> GraphState:
    """组装基础结构化讲义。"""

    periods = state.get("periods", [])
    chunks = state.get("chunks", [])
    sections: list[LectureSection] = []
    for period in periods:
        section_chunks = [chunk for chunk in chunks if chunk.period_id == period.period_id]
        summary = " ".join(chunk.summary for chunk in section_chunks[:3]).strip() or period.title
        sections.append(
            LectureSection(
                section_id=f"section_{len(sections) + 1:03d}",
                title=period.title,
                summary=summary,
                chunk_ids=[chunk.chunk_id for chunk in section_chunks],
                citations=period.subtitle_ids[:5],
            )
        )
    lecture = StructuredLecture(
        lecture_id="lecture_v1",
        title="Structured Lecture Draft",
        periods=periods,
        chunks=chunks,
        aligned_slides=state.get("alignments", []),
        sections=sections,
        source_coverage={
            "subtitle_count": len(state.get("subtitle_units", [])),
            "period_count": len(periods),
            "chunk_count": len(chunks),
            "slide_count": len(state.get("slide_units", [])),
        },
        generation_metadata={"mode": "skeleton_heuristic"},
    )
    logger.info(
        "Drafted structured lecture",
        section_count=len(sections),
        chunk_count=len(chunks),
    )
    return {"structured_lecture": lecture}


def validate_lecture(state: GraphState, _: AppSettings) -> GraphState:
    """检查讲义草稿是否基本可用。"""

    issues = list(state.get("validation_issues", []))
    lecture = state.get("structured_lecture")
    if lecture and not lecture.sections:
        issues.append("Structured lecture contains no sections.")
    logger.info("Validated lecture", issue_count=len(issues))
    return {"validation_issues": issues}


def persist_artifacts(state: GraphState, _: AppSettings) -> GraphState:
    """把最终产物写入磁盘。"""

    output_dir = resolve_output_dir(state)
    output_dir.mkdir(parents=True, exist_ok=True)

    lecture = state.get("structured_lecture")
    artifact_paths: list[str] = []
    if lecture:
        json_path = output_dir / "structured_lecture.json"
        json_path.write_text(
            json.dumps(lecture.model_dump(mode="json"), ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        artifact_paths.append(str(json_path))

        markdown_lines = [f"# {lecture.title}", ""]
        for section in lecture.sections:
            markdown_lines.extend(
                [
                    f"## {section.title}",
                    "",
                    section.summary,
                    "",
                    f"Chunks: {', '.join(section.chunk_ids)}",
                    "",
                ]
            )
        markdown_path = output_dir / "structured_lecture.md"
        markdown_path.write_text("\n".join(markdown_lines), encoding="utf-8")
        artifact_paths.append(str(markdown_path))

    issues = state.get("validation_issues", [])
    if issues:
        issues_path = output_dir / "validation_issues.json"
        issues_path.write_text(json.dumps(issues, ensure_ascii=False, indent=2), encoding="utf-8")
        artifact_paths.append(str(issues_path))

    logger.info(
        "Persisted artifacts",
        artifact_count=len(artifact_paths),
        output_dir=str(output_dir),
    )
    return {"artifact_paths": artifact_paths}
