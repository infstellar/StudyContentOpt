"""图节点实现模块。

作用：
    提供 LangGraph 工作流中的具体节点函数。

调用场景：
    `build_graph()` 在注册节点时会引用这里的函数。
    当前大多是启发式占位实现，后续会逐步替换成真实 LLM/VLM 节点。
"""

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
    """读取原始字幕文件。

    作用：
        把字幕原文放入图状态，作为后续标准化和调试的基础输入。

    调用场景：
        这是整条图的第一个节点。
    """

    transcript_path = Path(state["transcript_path"])
    logger.info("Loading transcript", transcript_path=str(transcript_path))
    return {
        "raw_transcript_text": transcript_path.read_text(encoding="utf-8"),
        "validation_issues": [],
    }


def normalize_subtitles(state: GraphState, _: AppSettings) -> GraphState:
    """把字幕文件标准化成 `SubtitleUnit` 列表。

    作用：
        将原始文本转换成内部统一 schema，并记录基本解析问题。

    调用场景：
        在 `load_transcript()` 之后立即调用，为后续切分做准备。
    """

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
    """生成候选切点。

    作用：
        基于暂停、提示词等启发式信号，先圈出可能的边界位置。

    调用场景：
        在真正切分 period/chunk 之前运行，作为后续节点的弱约束。
    """

    subtitle_units = state.get("subtitle_units", [])
    candidates: list[BoundaryCandidate] = []
    for previous, current in zip(subtitle_units, subtitle_units[1:], strict=False):
        gap = current.start_ts - previous.end_ts
        # 先用可解释的启发式生成候选切点，后续再交给 LLM 做全局判断。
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
    """根据一段字幕切片构造 `Period` 对象。

    作用：
        把切好的字幕区间封装成标准化教学主题段。

    调用场景：
        仅在 `segment_periods()` 内部使用。
    """

    # 当前阶段先用首条字幕文本做 period 标题，后续可替换为 LLM 摘要结果。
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
    """把完整字幕流切成 period。

    作用：
        结合时长预算和候选切点，产出教学主题级时间段。

    调用场景：
        在字幕标准化和候选切点生成之后执行。
    """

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
        # 当前骨架里 period 切分由时长预算和候选边界共同决定。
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
    """检查 period 切分结果。

    作用：
        检查是否有过短或过长的 period，并把问题写回状态。

    调用场景：
        `segment_periods()` 之后执行，作为后续流程的轻量质检。
    """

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
    """预留的 period 派发节点。

    作用：
        当前不做任何状态变更，只占住未来 fan-out 并行处理的位置。

    调用场景：
        在真正把每个 period 并行送入子图之前，可在这里演进实现。
    """

    # 这里先留空，后续如果做真正的 fan-out / map-reduce，可在此处展开。
    return {}


def _detect_chunk_type(text: str) -> str:
    """基于关键词推断 chunk 类型。

    作用：
        给 chunk 一个粗粒度类型标签，便于后续生成讲义时做不同处理。

    调用场景：
        仅在 `segment_chunks_for_period()` 内部作为启发式分类器使用。
    """

    # 这里只是占位分类器，用于先把讲义骨架串起来。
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
    """在每个 period 内继续切分 chunk。

    作用：
        把教学主题段拆成更细的讲义生成单元。

    调用场景：
        在 `segment_periods()` 完成后执行，是生成 section 前的关键步骤。
    """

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
            # chunk 比 period 更细，仍然沿用“时长预算 + 候选边界”的简化策略。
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
    """检查 chunk 切分结果。

    作用：
        发现异常过长的 chunk，给后续调试和回修提供问题列表。

    调用场景：
        `segment_chunks_for_period()` 之后执行。
    """

    issues = list(state.get("validation_issues", []))
    for chunk in state.get("chunks", []):
        duration = chunk.end_ts - chunk.start_ts
        if duration > settings.default_chunk_max_seconds + 60:
            issues.append(f"{chunk.chunk_id} exceeds the chunk duration budget.")
    logger.info("Validated chunks", issue_count=len(issues))
    return {"validation_issues": issues}


def extract_slide_assets(state: GraphState, _: AppSettings) -> GraphState:
    """提取课件页信息。

    作用：
        从 PPT/PDF 中抽取 `SlideUnit`，供视觉理解和对齐阶段使用。

    调用场景：
        在文本分段完成后执行，以便和 period/chunk 进行多模态融合。
    """

    slide_path = state.get("slide_path")
    if not slide_path:
        logger.info("No slide file provided, skipping slide extraction")
        return {"slide_units": []}
    slide_units = extract_slides(Path(slide_path))
    logger.info("Extracted slide assets", slide_count=len(slide_units), slide_path=slide_path)
    return {"slide_units": slide_units}


def understand_slides(state: GraphState, _: AppSettings) -> GraphState:
    """补充 slide 理解结果。

    作用：
        根据文本层是否可用，先给页面打上类型和一个简化摘要。

    调用场景：
        这是当前 V1 的视觉占位节点，后续会替换成真实 OCR/VLM 处理。
    """

    updated_slides = []
    for slide in state.get("slide_units", []):
        text = slide.extracted_text.strip()
        # 当前先区分“文本层可用”和“需要 VLM”的页面，后续再替换成真实视觉理解。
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
    """把 slide 对齐到 period。

    作用：
        先使用时间戳对齐，缺失时间信息时再用顺序位置兜底。

    调用场景：
        在 slide 理解完成后执行，为讲义组装提供跨模态引用关系。
    """

    periods = state.get("periods", [])
    slides = state.get("slide_units", [])
    if not periods or not slides:
        return {"alignments": []}
    alignments: list[Alignment] = []
    for slide in slides:
        target_period = None
        if slide.start_ts_optional is not None:
            # 有页级时间戳时，优先走最直接的时间重叠对齐。
            for period in periods:
                if period.start_ts <= slide.start_ts_optional <= period.end_ts:
                    target_period = period
                    break
        if target_period is None:
            # 没有时间戳时，先用顺序位置做兜底；后续应替换成语义对齐。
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
    """组装基础结构化讲义。

    作用：
        把 period、chunk 和对齐结果整理成统一的 `StructuredLecture`。

    调用场景：
        在所有主要中间结果都准备好之后执行，是最终产物生成前的汇总节点。
    """

    periods = state.get("periods", [])
    chunks = state.get("chunks", [])
    sections: list[LectureSection] = []
    for period in periods:
        section_chunks = [chunk for chunk in chunks if chunk.period_id == period.period_id]
        # section 摘要先拼接前几个 chunk 的摘要，保证骨架产物可读。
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
    """检查讲义草稿是否基本可用。

    作用：
        发现 section 缺失等明显问题，保证落盘前至少有最基本结构。

    调用场景：
        `draft_structured_lecture()` 之后、持久化之前执行。
    """

    issues = list(state.get("validation_issues", []))
    lecture = state.get("structured_lecture")
    if lecture and not lecture.sections:
        issues.append("Structured lecture contains no sections.")
    logger.info("Validated lecture", issue_count=len(issues))
    return {"validation_issues": issues}


def persist_artifacts(state: GraphState, _: AppSettings) -> GraphState:
    """把最终产物写入磁盘。

    作用：
        输出完整 JSON、中间问题列表和适合人工查看的 Markdown。

    调用场景：
        这是当前图的最后一个节点，执行完后主流程即可结束。
    """

    output_dir = resolve_output_dir(state)
    output_dir.mkdir(parents=True, exist_ok=True)

    lecture = state.get("structured_lecture")
    artifact_paths: list[str] = []
    if lecture:
        json_path = output_dir / "structured_lecture.json"
        # JSON 保留完整中间结果，供调试和后续节点复用。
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
        # Markdown 主要用于人工快速浏览当前生成质量。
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
