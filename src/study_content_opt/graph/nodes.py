from __future__ import annotations

import json
import re
from pathlib import Path

from loguru import logger

from study_content_opt.config import AppSettings
from study_content_opt.domain.models import (
    Alignment,
    BoundaryCandidate,
    Chunk,
    LectureSection,
    Period,
    StructuredLecture,
)
from study_content_opt.graph.state import GraphState, resolve_output_dir
from study_content_opt.io.slides import extract_slides
from study_content_opt.io.transcript import parse_subtitles

BOUNDARY_HINT_RE = re.compile(
    r"\b(let's|another|finally|first|second|third|review|continue|turn to|method|case)\b",
    flags=re.IGNORECASE,
)


def load_transcript(state: GraphState, _: AppSettings) -> GraphState:
    transcript_path = Path(state["transcript_path"])
    logger.info("Loading transcript", transcript_path=str(transcript_path))
    return {
        "raw_transcript_text": transcript_path.read_text(encoding="utf-8"),
        "validation_issues": [],
    }


def normalize_subtitles(state: GraphState, _: AppSettings) -> GraphState:
    transcript_path = Path(state["transcript_path"])
    subtitle_units = parse_subtitles(transcript_path)
    logger.info("Parsed subtitle units", subtitle_count=len(subtitle_units))
    issues = list(state.get("validation_issues", []))
    if not subtitle_units:
        issues.append("No subtitle units were parsed from the transcript file.")
    return {
        "subtitle_units": subtitle_units,
        "validation_issues": issues,
    }


def propose_boundary_candidates(state: GraphState, _: AppSettings) -> GraphState:
    subtitle_units = state.get("subtitle_units", [])
    candidates: list[BoundaryCandidate] = []
    for previous, current in zip(subtitle_units, subtitle_units[1:], strict=False):
        gap = current.start_ts - previous.end_ts
        if gap >= 20:
            candidates.append(
                BoundaryCandidate(
                    subtitle_id=current.subtitle_id,
                    ts=current.start_ts,
                    reason="long_pause",
                    score=0.8,
                )
            )
        if BOUNDARY_HINT_RE.search(current.text):
            candidates.append(
                BoundaryCandidate(
                    subtitle_id=current.subtitle_id,
                    ts=current.start_ts,
                    reason="boundary_hint",
                    score=0.6,
                )
            )
    logger.info("Proposed boundary candidates", candidate_count=len(candidates))
    return {"boundary_candidates": candidates}


def _build_period(
    period_index: int,
    subtitle_slice: list,
    boundary_reason: str,
) -> Period:
    start_ts = subtitle_slice[0].start_ts
    end_ts = subtitle_slice[-1].end_ts
    title = subtitle_slice[0].text[:80] or f"Period {period_index}"
    return Period(
        period_id=f"period_{period_index:03d}",
        start_ts=start_ts,
        end_ts=end_ts,
        title=title,
        teaching_goal="Placeholder teaching goal.",
        boundary_reason=boundary_reason,
        confidence=0.4,
        subtitle_ids=[item.subtitle_id for item in subtitle_slice],
    )


def segment_periods(state: GraphState, settings: AppSettings) -> GraphState:
    subtitle_units = state.get("subtitle_units", [])
    if not subtitle_units:
        return {}
    candidate_ids = {candidate.subtitle_id for candidate in state.get("boundary_candidates", [])}
    periods: list[Period] = []
    start_index = 0
    for index in range(1, len(subtitle_units)):
        current_duration = subtitle_units[index].end_ts - subtitle_units[start_index].start_ts
        should_cut = False
        boundary_reason = "max_duration"
        if (
            current_duration >= settings.default_period_min_seconds
            and subtitle_units[index].subtitle_id in candidate_ids
        ):
            should_cut = True
            boundary_reason = "candidate_boundary"
        elif current_duration >= settings.default_period_target_seconds:
            should_cut = True
        elif current_duration >= settings.default_period_max_seconds:
            should_cut = True
        if should_cut:
            periods.append(
                _build_period(
                    period_index=len(periods) + 1,
                    subtitle_slice=subtitle_units[start_index:index],
                    boundary_reason=boundary_reason,
                )
            )
            start_index = index
    if start_index < len(subtitle_units):
        periods.append(
            _build_period(
                period_index=len(periods) + 1,
                subtitle_slice=subtitle_units[start_index:],
                boundary_reason="final_span",
            )
        )
    logger.info("Segmented periods", period_count=len(periods))
    return {"periods": periods}


def validate_periods(state: GraphState, settings: AppSettings) -> GraphState:
    issues = list(state.get("validation_issues", []))
    for period in state.get("periods", []):
        duration = period.end_ts - period.start_ts
        if duration < 120:
            issues.append(f"{period.period_id} is shorter than 120 seconds.")
        if duration > settings.default_period_max_seconds + 120:
            issues.append(f"{period.period_id} exceeds the maximum period budget.")
    logger.info("Validated periods", issue_count=len(issues))
    return {"validation_issues": issues}


def dispatch_periods(state: GraphState, _: AppSettings) -> GraphState:
    return {}


def _detect_chunk_type(text: str) -> str:
    lowered = text.lower()
    if "mistake" in lowered or "correct" in lowered or "sorry" in lowered:
        return "correction"
    if "example" in lowered:
        return "example"
    if "review" in lowered or "recall" in lowered:
        return "overview"
    if "define" in lowered or "definition" in lowered:
        return "definition"
    if "so" in lowered or "therefore" in lowered or "suppose" in lowered:
        return "derivation_step"
    if "let's turn to" in lowered or "continue" in lowered:
        return "transition"
    return "summary"


def segment_chunks_for_period(state: GraphState, settings: AppSettings) -> GraphState:
    subtitle_units = {item.subtitle_id: item for item in state.get("subtitle_units", [])}
    boundary_ids = {candidate.subtitle_id for candidate in state.get("boundary_candidates", [])}
    chunks: list[Chunk] = []
    for period in state.get("periods", []):
        period_subtitles = [subtitle_units[item_id] for item_id in period.subtitle_ids]
        start_index = 0
        for index in range(1, len(period_subtitles)):
            current_duration = (
                period_subtitles[index].end_ts - period_subtitles[start_index].start_ts
            )
            current_subtitle = period_subtitles[index]
            if (
                current_duration >= settings.default_chunk_target_seconds
                and current_subtitle.subtitle_id in boundary_ids
            ) or current_duration >= settings.default_chunk_max_seconds:
                chunk_slice = period_subtitles[start_index:index]
                if chunk_slice:
                    seed_text = chunk_slice[0].text
                    chunks.append(
                        Chunk(
                            chunk_id=f"chunk_{len(chunks) + 1:04d}",
                            period_id=period.period_id,
                            start_ts=chunk_slice[0].start_ts,
                            end_ts=chunk_slice[-1].end_ts,
                            chunk_type=_detect_chunk_type(seed_text),
                            micro_topic=seed_text[:80],
                            speaker_intent="heuristic_placeholder",
                            summary=seed_text[:160],
                            subtitle_ids=[item.subtitle_id for item in chunk_slice],
                        )
                    )
                start_index = index
        tail_slice = period_subtitles[start_index:]
        if tail_slice:
            seed_text = tail_slice[0].text
            chunks.append(
                Chunk(
                    chunk_id=f"chunk_{len(chunks) + 1:04d}",
                    period_id=period.period_id,
                    start_ts=tail_slice[0].start_ts,
                    end_ts=tail_slice[-1].end_ts,
                    chunk_type=_detect_chunk_type(seed_text),
                    micro_topic=seed_text[:80],
                    speaker_intent="heuristic_placeholder",
                    summary=seed_text[:160],
                    subtitle_ids=[item.subtitle_id for item in tail_slice],
                    )
            )
    logger.info("Segmented chunks", chunk_count=len(chunks))
    return {"chunks": chunks}


def validate_chunks(state: GraphState, settings: AppSettings) -> GraphState:
    issues = list(state.get("validation_issues", []))
    for chunk in state.get("chunks", []):
        duration = chunk.end_ts - chunk.start_ts
        if duration > settings.default_chunk_max_seconds + 60:
            issues.append(f"{chunk.chunk_id} exceeds the chunk duration budget.")
    logger.info("Validated chunks", issue_count=len(issues))
    return {"validation_issues": issues}


def extract_slide_assets(state: GraphState, _: AppSettings) -> GraphState:
    slide_path = state.get("slide_path")
    if not slide_path:
        logger.info("No slide file provided, skipping slide extraction")
        return {"slide_units": []}
    slide_units = extract_slides(Path(slide_path))
    logger.info("Extracted slide assets", slide_count=len(slide_units), slide_path=slide_path)
    return {"slide_units": slide_units}


def understand_slides(state: GraphState, _: AppSettings) -> GraphState:
    updated_slides = []
    for slide in state.get("slide_units", []):
        text = slide.extracted_text.strip()
        if text:
            slide.slide_type = "timestamped_text_slide"
            slide.vlm_summary = text.splitlines()[0][:120]
            slide.confidence = 0.5
        else:
            slide.slide_type = "image_heavy_slide"
            slide.vlm_summary = "Vision placeholder required for image-heavy slide."
            slide.confidence = 0.1
        updated_slides.append(slide)
    logger.info("Understood slides", slide_count=len(updated_slides))
    return {"slide_units": updated_slides}


def align_slides_to_periods_or_chunks(state: GraphState, _: AppSettings) -> GraphState:
    periods = state.get("periods", [])
    slides = state.get("slide_units", [])
    if not periods or not slides:
        return {"alignments": []}
    alignments: list[Alignment] = []
    for slide in slides:
        target_period = None
        if slide.start_ts_optional is not None:
            for period in periods:
                if period.start_ts <= slide.start_ts_optional <= period.end_ts:
                    target_period = period
                    break
        if target_period is None:
            position = min(len(periods) - 1, (slide.page_index - 1) * len(periods) // len(slides))
            target_period = periods[position]
        alignments.append(
            Alignment(
                alignment_id=f"align_{len(alignments) + 1:04d}",
                slide_id=slide.slide_id,
                target_type="period",
                target_id=target_period.period_id,
                score=0.3 if slide.start_ts_optional is None else 0.7,
                evidence=(
                    "timestamp_overlap"
                    if slide.start_ts_optional is not None
                    else "ordinal_fallback"
                ),
            )
        )
    logger.info("Aligned slides", alignment_count=len(alignments))
    return {"alignments": alignments}


def draft_structured_lecture(state: GraphState, _: AppSettings) -> GraphState:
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
    issues = list(state.get("validation_issues", []))
    lecture = state.get("structured_lecture")
    if lecture and not lecture.sections:
        issues.append("Structured lecture contains no sections.")
    logger.info("Validated lecture", issue_count=len(issues))
    return {"validation_issues": issues}


def persist_artifacts(state: GraphState, _: AppSettings) -> GraphState:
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
